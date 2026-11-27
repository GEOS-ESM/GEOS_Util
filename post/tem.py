#!/usr/bin/env python3
"""
tem.py -- Transformed Eulerian Mean (TEM) diagnostics; port of post/TEM.F90

Reads the zonal-mean inputs from a monthly file made by time_ave (U, V, T, OMEGA and the
zonal-deviation products USVS, USWS, VSTS) and writes
    <EXPID>.TEM_Diag.monthly.<YYYYMM>.nc4
with the same 26 variables, names, long names and attributes as the Fortran program.

The arithmetic follows TEM.F90 (single precision, same order of operations, same level
conventions: top->bottom inside the routines, bottom->top in the files).  Results agree with
the Fortran output to single-precision rounding; exact bit-for-bit equality is not possible
because the Fortran trigonometric functions come from a different math library.

Usage:
    tem.py MONTHLY_FILE [-expid EXPID] [-outdir DIR]
and, from time_ave.py, tem.write_tem_file(monthly_file, expid, outdir).
"""
import os
import sys

import numpy as np
import netCDF4

f32 = np.float32

# MAPL constants (single precision, as in PhysicalConstants.F90)
RADIUS = f32(6371.0e3)
GRAV = f32(9.80665)
AIRMW = f32(28.965)
RUNIV = f32(8314.47)
RGAS = f32(RUNIV / AIRMW)
OMEGA_E = f32(f32(2.0) * f32(np.pi) / f32(86164.0))
PI = f32(4.0) * np.arctan(f32(1.0))
H_SCALE = f32(7000.0)

TEM_INPUTS = ('U', 'V', 'T', 'OMEGA', 'USVS', 'USWS', 'VSTS')

OUT_VARS = [
    ('str', 'Streamfunction'), ('res', 'Residual Circulation'), ('vstar', 'vstar'), ('wstar', 'wstar'),
    ('wmean', 'wmean'), ('weddy', 'weddy'), ('psi1', 'Res1 Streamfunction'), ('psi2', 'Res2 Streamfunction'),
    ('psim', 'Mass Streamfunction'), ('epfy', 'Eliassen-Palm flux y'), ('epfz', 'Eliassen-Palm flux z'),
    ('epfdiv', 'Eliassen-Palm flux Divergence'), ('upvp', 'Uprime Vprime'), ('upwp', 'Uprime Omegaprime'),
    ('dudp', 'DuDp'), ('dudphi', 'DuDphi'), ('psie', 'Eddy Streamfunction'), ('dfdphi', 'DfDphi'),
    ('dfdp', 'DfDp'), ('plz', 'Pressure'), ('delp', 'Pressure Thickness'),
    ('vstar2', 'Alternate vstar Calculation'), ('veddy2', 'Alternate veddy Calculation'),
    ('wstar2', 'Alternate wstar Calculation'), ('wmean2', 'Alternate wmean Calculation'),
    ('weddy2', 'Alternate weddy Calculation')]


# ----------------------------------------------------------------------------------------
# helpers.  Arrays are (jm, lm) as in the Fortran code (latitude first, level second).
# ----------------------------------------------------------------------------------------
def defined(q, undef):
    return np.abs(q - undef) > f32(0.1) * np.abs(undef)


def far(q, undef):
    """abs(q-undef) > 0.1 (the test written that way in TEM.F90)"""
    return np.abs(q - undef) > f32(0.1)


def zonal(q, undef):
    """zonal mean of q(lm, jm, im) over the defined points; real*8 sum in longitude order, result real*4"""
    ok = defined(q, undef)
    s = np.add.accumulate(np.where(ok, q, f32(0)).astype(np.float64), axis=-1)[..., -1]
    n = ok.sum(axis=-1)
    z = np.where(n != 0, s / np.maximum(n, 1), float(undef)).astype(f32)
    return np.ascontiguousarray(z.T)


def latitudes(jm):
    dphi = PI / f32(jm - 1)
    phi = (-PI / f32(2.0)) + np.arange(jm, dtype=f32) * dphi
    return phi.astype(f32), dphi


def edges(p):
    """pressure edges (jm, lm+1), thickness and mid-points of the edges, for p (jm, lm) ordered top->bottom"""
    jm, lm = p.shape
    ple = np.empty((jm, lm + 1), f32)
    ple[:, 0] = np.maximum(f32(0.0), p[:, 0] - f32(0.5) * (p[:, 1] - p[:, 0]))
    ple[:, 1:lm] = (p[:, 1:] + p[:, :-1]) * f32(0.5)
    ple[:, lm] = p[:, lm - 1] + f32(0.5) * (p[:, lm - 1] - p[:, lm - 2])
    delp = ple[:, 1:] - ple[:, :-1]
    pm = (ple[:, 1:] + ple[:, :-1]) * f32(0.5)
    return ple, delp, pm


def d_dp(qe, dp, undef):
    ok = defined(qe[:, :-1], undef) & defined(qe[:, 1:], undef)
    with np.errstate(all='ignore'):
        out = (qe[:, 1:] - qe[:, :-1]) / dp
    return np.where(ok, out, undef).astype(f32)


def d_dphi(q, undef):
    jm, lm = q.shape
    phi, dphi = latitudes(jm)
    cosp = np.cos(phi).astype(f32)[:, None]
    stuff = np.where(defined(q, undef), q * cosp, undef).astype(f32)
    out = np.full((jm, lm), undef, f32)
    ok = defined(stuff[2:], undef) & defined(stuff[:-2], undef)
    with np.errstate(all='ignore'):
        den = RADIUS * cosp[1:-1] * f32(2.0) * dphi
        val = (stuff[2:] - stuff[:-2]) / den
    out[1:-1] = np.where(ok, val, undef)
    return out


def gat(a, idx):
    """a[j, idx-1] with 1-based idx (jm, kn); indices are clipped so every case can be evaluated"""
    return np.take_along_axis(a, np.clip(idx, 1, a.shape[1]) - 1, axis=1)


def map1_cubic(pe1, q1, pe2, undef):
    """vertical interpolation, linear in P with cubic weights where there are four defined neighbours
    (Method 0 of map1_cubic in TEM.F90).  pe1, q1: (jm, km);  pe2: (jm, kn)"""
    jm, km = q1.shape
    l1, l2 = pe1, pe2
    dl = l1[:, 1:] - l1[:, :-1]
    cnt = (l1[:, :, None] < l2[:, None, :]).sum(axis=1)
    LP0 = cnt + 1
    LM1 = np.maximum(LP0 - 1, 1)
    LP0 = np.minimum(LP0, km)

    qx = q1
    d = lambda a: defined(a, undef)
    t = l2
    with np.errstate(all='ignore'):
        # A: above the first level
        q1a, q2a = qx[:, 0:1], qx[:, 1:2]
        la1, la2 = l1[:, 0:1], l1[:, 1:2]
        A = np.where(d(q2a), q2a, q1a)
        A = np.where(d(q1a) & d(q2a), q1a + (q2a - q1a) * (t - la1) / (la2 - la1), A)
        # B: below the last level
        qkm, qkm1 = qx[:, km - 1:km], qx[:, km - 2:km - 1]
        lkm, lkm1 = l1[:, km - 1:km], l1[:, km - 2:km - 1]
        B = np.where(d(qkm1), qkm1, qkm)
        B = np.where(d(qkm1) & d(qkm), qkm + (qkm - qkm1) * (t - lkm) / (lkm - lkm1), B)
        # C / D: between levels
        qp0, qm1 = gat(qx, LP0), gat(qx, LM1)
        lp0, lm1 = gat(l1, LP0), gat(l1, LM1)
        C = np.where(d(qm1), qm1, qp0)
        lin = qp0 + (qm1 - qp0) * (t - lp0) / (lm1 - lp0)
        C = np.where(d(qp0) & d(qm1), lin, C)

        LP1 = LP0 + 1
        LM2 = LM1 - 1
        qp1, qm2 = gat(qx, LP1), gat(qx, LM2)
        plp1, plm2 = gat(l1, LP1), gat(l1, LM2)
        dlp0, dlm1, dlm2 = gat(dl, LP0), gat(dl, LM1), gat(dl, LM2)
        ap1 = (t - lp0) * (t - lm1) * (t - plm2) / (dlp0 * (dlp0 + dlm1) * (dlp0 + dlm1 + dlm2))
        ap0 = (plp1 - t) * (t - lm1) * (t - plm2) / (dlp0 * dlm1 * (dlm1 + dlm2))
        am1 = (plp1 - t) * (lp0 - t) * (t - plm2) / (dlm1 * dlm2 * (dlp0 + dlm1))
        am2 = (plp1 - t) * (lp0 - t) * (lm1 - t) / (dlm2 * (dlm1 + dlm2) * (dlp0 + dlm1 + dlm2))
        cub = ap1 * qp1 + ap0 * qp0 + am1 * qm1 + am2 * qm2
        D = np.where(d(qp1) & d(qp0) & d(qm1) & d(qm2), cub, np.where(d(qp0) & d(qm1), lin, undef))

    isA = (LM1 == 1) & (LP0 == 1)
    isB = (LM1 == km) & (LP0 == km)
    isC = ~isA & ~isB & ((LM1 == 1) | (LP0 == km))
    out = np.where(isA, A, np.where(isB, B, np.where(isC, C, D)))
    return out.astype(f32)


def stream(v0, p0, undef):
    jm, lm = v0.shape
    p, v = p0[:, ::-1], v0[:, ::-1]
    ple, delp, pm = edges(p)
    phi, dphi = latitudes(jm)
    cosp = np.cos(phi).astype(f32)[:, None]
    const = f32(f32(2.0) * PI * RADIUS / GRAV) * f32(1.0e-8)
    term = np.where(far(v, undef), v * cosp * delp, f32(0)).astype(f32)
    s = np.cumsum(term, axis=1, dtype=f32) * const
    if not np.any(s != 0):
        s[:] = undef
    return np.ascontiguousarray(s[:, ::-1])


def flipz(q, scale, undef):
    z = q[:, ::-1]
    return np.where(defined(z, undef), z * f32(scale), undef).astype(f32)


def make_psi(u0, v0, th0, w0, upvp0, upwp0, vpthp0, p0, undef):
    jm, lm = u0.shape
    phi, dphi = latitudes(jm)
    cosp = np.cos(phi).astype(f32)[:, None]
    sinp = np.sin(phi).astype(f32)
    coef = (((f32(2.0) * PI) * RADIUS) * np.cos(phi).astype(f32) / GRAV).astype(f32)[:, None]

    u, v, w, p, th, upvp, upwp, vpthp = [a[:, ::-1].copy() for a in (u0, v0, w0, p0, th0, upvp0, upwp0, vpthp0)]
    pk0 = f32(np.power(f32(1000.0), f32(2.0) / f32(7.0)))
    p = np.where(far(p, undef), p * f32(100.0), p).astype(f32)
    th = np.where(far(th, undef), th * pk0, th).astype(f32)
    vpthp = np.where(far(vpthp, undef), vpthp * pk0, vpthp).astype(f32)

    ple, delp, pm = edges(p)

    # mass streamfunction
    dum = np.cumsum(np.where(far(v, undef), v * delp, f32(0)), axis=1, dtype=f32)
    psim = (coef * dum).astype(f32)
    if not np.any(psim != 0):
        psim[:] = undef

    # eddy streamfunction psie = vpthp / dthdp
    the = map1_cubic(p, th, ple, undef)
    stuff = d_dp(the, delp, undef)
    dthdp = map1_cubic(pm, stuff, p, undef)
    ok = defined(dthdp, undef) & defined(vpthp, undef)
    dthdp = np.where(ok, np.minimum(f32(-0.003) * pk0 / f32(100.0), dthdp), dthdp).astype(f32)
    with np.errstate(all='ignore'):
        psie = np.where(ok, vpthp / dthdp, undef).astype(f32)

    # veddy = d(psie)/dp ; vstar = v - veddy
    dume = map1_cubic(p, psie, ple, undef)
    stuff = d_dp(dume, delp, undef)
    veddy = map1_cubic(pm, stuff, p, undef)
    vstar = np.where(defined(veddy, undef) & defined(v, undef), v - veddy, undef).astype(f32)

    # weddy, wstar, wmean
    stuff = np.where(defined(psie, undef), psie, undef).astype(f32)
    weddy = d_dphi(stuff, undef)
    wstar = np.where(defined(weddy, undef) & defined(w, undef), w + weddy, undef).astype(f32)
    with np.errstate(all='ignore'):
        wstar = np.where(defined(wstar, undef), -H_SCALE * wstar / p, wstar).astype(f32)
        wmean = np.where(defined(w, undef), -H_SCALE * w / p, undef).astype(f32)
        weddy = np.where(defined(weddy, undef), -H_SCALE * weddy / p, weddy).astype(f32)

    # residual streamfunction, method 1 (from vstar)
    dum = np.cumsum(np.where(far(vstar, undef), vstar * delp, f32(0)), axis=1, dtype=f32)
    psi1 = (coef * dum).astype(f32)
    if not np.any(psi1 != 0):
        psi1[:] = undef

    # method 2
    psi2 = np.where(defined(psie, undef), coef * psie, undef).astype(f32)
    psi2 = np.where(far(psim, undef) & far(psi2, undef), psim - psi2, undef).astype(f32)

    # Eliassen-Palm flux
    f = (f32(2.0) * OMEGA_E * sinp)[:, None].astype(f32)
    ue = map1_cubic(p, u, ple, undef)
    stuff = d_dp(ue, delp, undef)
    dudp = map1_cubic(pm, stuff, p, undef)
    dudphi = d_dphi(u, undef)

    a_cos = (RADIUS * cosp).astype(f32)
    ok = defined(dudp, undef) & defined(psie, undef) & defined(upvp, undef)
    epfy = np.where(ok, a_cos * (dudp * psie - upvp), undef).astype(f32)
    ok = defined(dudphi, undef) & defined(psie, undef) & defined(upwp, undef)
    epfz = np.where(ok, a_cos * ((f - dudphi) * psie - upwp), undef).astype(f32)

    dfdphi = d_dphi(epfy, undef)
    epfze = map1_cubic(p, epfz, ple, undef)
    stuff = d_dp(epfze, delp, undef)
    dfdp = map1_cubic(pm, stuff, p, undef)
    epfdiv = np.where(defined(dfdp, undef) & defined(dfdphi, undef), dfdphi + dfdp, undef).astype(f32)

    s12 = f32(1.0e-10) * f32(2.4892)
    return dict(
        psim=flipz(psim, 1.0e-10, undef), psi1=flipz(psi1, s12, undef), psi2=flipz(psi2, s12, undef),
        epfy=flipz(epfy, 1.0, undef), epfz=flipz(epfz, 1.0, undef), epfdiv=flipz(epfdiv, 1.0, undef),
        upvp=flipz(upvp, 1.0, undef), upwp=flipz(upwp, 1.0, undef), dudp=flipz(dudp, 1.0, undef),
        dudphi=flipz(dudphi, 1.0, undef), psie=flipz(psie, 1.0, undef), dfdphi=flipz(dfdphi, 1.0, undef),
        dfdp=flipz(dfdp, 1.0, undef), plz=flipz(p, 1.0, undef), delp=flipz(delp, 1.0, undef),
        vstar2=flipz(vstar, 1.0, undef), veddy=flipz(veddy, 1.0, undef), wstar2=flipz(wstar, 1.0, undef),
        wmean2=flipz(wmean, 1.0, undef), weddy2=flipz(weddy, 1.0, undef))


def residual(v0, vpthp0, th0, w0, p0, undef):
    jm, lm = v0.shape
    phi, dp_ = latitudes(jm)
    cosp = np.cos(phi).astype(f32)[:, None]
    w, v, p, th, vpthp = [a[:, ::-1].copy() for a in (w0, v0, p0, th0, vpthp0)]
    ps, ts = f32(1000.0), f32(240.0)
    rhos = f32(ps / (RGAS * ts))
    with np.errstate(all='ignore'):
        z = -H_SCALE * np.log(p / ps)
        rho0 = (rhos * np.exp(-z / H_SCALE)).astype(f32)

    ple, delp, pm = edges(p)
    the = map1_cubic(p, th, ple, undef)
    stuff = d_dp(the, delp, undef)
    dthdp = map1_cubic(pm, stuff, p, undef)
    ok = defined(the[:, 1:], undef) & defined(the[:, :-1], undef)
    dthdp = np.where(ok, np.minimum(f32(-0.003), dthdp), undef).astype(f32)

    with np.errstate(all='ignore'):
        ok = defined(dthdp, undef) & defined(vpthp, undef) & (dthdp != 0)
        stuff = np.where(ok, rho0 * vpthp / (p * dthdp), undef).astype(f32)
    stuffe = map1_cubic(p, stuff, ple, undef)
    stuff = d_dp(stuffe, delp, undef)
    vtlda = map1_cubic(pm, stuff, p, undef)
    with np.errstate(all='ignore'):
        vtlda = np.where(defined(vtlda, undef), p / rho0 * vtlda, vtlda).astype(f32)
    vstar = np.where(defined(vtlda, undef) & defined(v, undef), v - vtlda, undef).astype(f32)

    with np.errstate(all='ignore'):
        term = np.where(defined(vstar, undef), vstar * delp * cosp * rho0 * H_SCALE / p, f32(0)).astype(f32)
    res = np.cumsum(term, axis=1, dtype=f32)
    if not np.any(res != 0):
        res[:] = undef
    res = np.ascontiguousarray(res[:, ::-1])
    vstar = np.ascontiguousarray(vstar[:, ::-1])

    with np.errstate(all='ignore'):
        ok = defined(vpthp, undef) & defined(dthdp, undef) & (dthdp != 0)
        stuff = np.where(ok, -H_SCALE * vpthp / (p * dthdp), undef).astype(f32)
    ddcosp = d_dphi(stuff, undef)
    ok = defined(ddcosp, undef)
    wmean = np.where(ok, w, undef).astype(f32)[:, ::-1]
    weddy = np.where(ok, ddcosp, undef).astype(f32)[:, ::-1]
    wstar = np.where(ok, w + ddcosp, undef).astype(f32)[:, ::-1]
    return res, vstar, np.ascontiguousarray(wstar), np.ascontiguousarray(wmean), np.ascontiguousarray(weddy)


def compute(fields, lev, undef=1.0e15):
    """fields: dict of the seven inputs, each (lm, jm, im) float32 (level 0 = lowest = 1000 hPa).
    Returns dict name -> (jm, lm) float32 arrays (level index 0 = lowest)."""
    undef = f32(undef)
    u, v, t, om, upvp, upwp, vptp = [np.asarray(fields[n], dtype=f32) for n in TEM_INPUTS]
    lm, jm, im = u.shape
    lev32 = np.asarray(lev).astype(f32)
    pl = np.ascontiguousarray(np.broadcast_to(lev32[None, :], (jm, lm)))
    pk = np.power(pl, f32(2.0) / f32(7.0)).astype(f32)

    uz, vz, tz, omg = zonal(u, undef), zonal(v, undef), zonal(t, undef), zonal(om, undef)
    upvpz, upwpz, vptpz = zonal(upvp, undef), zonal(upwp, undef), zonal(vptp, undef)

    thz = np.where(far(tz, undef), tz / pk, undef).astype(f32)
    vpthpz = np.where(far(vptpz, undef), vptpz / pk, undef).astype(f32)

    out = {'str': stream(vz, pl, undef)}
    psi = make_psi(uz, vz, thz, omg, upvpz, upwpz, vpthpz, pl, undef)
    res, vstar, wstar, wmean, weddy = residual(vz, vpthpz, thz, psi['wmean2'], pl, undef)
    out.update(res=res, vstar=vstar, wstar=wstar, wmean=wmean, weddy=weddy, psi1=psi['psi1'], psi2=psi['psi2'],
               psim=psi['psim'], epfy=psi['epfy'], epfz=psi['epfz'], epfdiv=psi['epfdiv'], upvp=psi['upvp'],
               upwp=psi['upwp'], dudp=psi['dudp'], dudphi=psi['dudphi'], psie=psi['psie'], dfdphi=psi['dfdphi'],
               dfdp=psi['dfdp'], plz=psi['plz'], delp=psi['delp'], vstar2=psi['vstar2'], veddy2=psi['veddy'],
               wstar2=psi['wstar2'], wmean2=psi['wmean2'], weddy2=psi['weddy2'])
    return out


# ----------------------------------------------------------------------------------------
def write_tem_file(monthly, expid=None, outdir='.', complevel=1, verbose=True):
    ds = netCDF4.Dataset(monthly)
    ds.set_auto_maskandscale(False)
    for n in TEM_INPUTS:
        if n not in ds.variables:
            ds.close()
            return None
    t = ds['time']
    units, bdate, btime = t.units, int(t.begin_date), int(t.begin_time)
    tinc = int(getattr(t, 'time_increment', 60000))
    lon, lat, lev = ds['lon'][:], ds['lat'][:], ds['lev'][:]
    levunits = getattr(ds['lev'], 'units', 'hPa')
    undef = float(getattr(ds['U'], 'missing_value', 1.0e15))
    fields = {n: ds[n][0] for n in TEM_INPUTS}
    ds.close()
    if expid in (None, 'NULL'):
        expid = os.path.basename(monthly).split('.')[0]
    date = '%06d' % (bdate // 100)
    out = os.path.join(outdir, '%s.TEM_Diag.monthly.%s.nc4' % (expid, date))
    if verbose:
        print('Creating TEM_Diag Data for EXPID: %s  (IM %d JM %d LM %d, NYMD %d NHMS %d)'
              % (expid, fields['U'].shape[2], fields['U'].shape[1], fields['U'].shape[0], bdate, btime), flush=True)
    res = compute(fields, lev, undef)
    jm, lm = len(lat), len(lev)

    tmp = out + '.tmp%d' % os.getpid()
    o = netCDF4.Dataset(tmp, 'w', format='NETCDF4_CLASSIC')
    o.createDimension('lon', 1)
    o.createDimension('lat', jm)
    o.createDimension('lev', lm)
    o.createDimension('time', None)
    v = o.createVariable('lon', 'f8', ('lon',)); v.long_name = 'longitude'; v.units = 'degrees_east'; v[:] = lon[:1]
    v = o.createVariable('lat', 'f8', ('lat',)); v.long_name = 'latitude'; v.units = 'degrees_north'; v[:] = lat
    v = o.createVariable('lev', 'f8', ('lev',)); v.long_name = 'vertical level'; v.units = levunits; v.positive = 'down'; v[:] = lev
    v = o.createVariable('time', 'i4', ('time',))
    v.long_name = 'time'; v.units = units; v.time_increment = np.int32(tinc)
    v.begin_date = np.int32(bdate); v.begin_time = np.int32(btime); v[:] = np.array([0], dtype=np.int32)
    fv = f32(undef)
    for name, title in OUT_VARS:
        kw = dict(fill_value=fv, chunksizes=(1, 1, jm, 1))
        if complevel > 0:
            kw.update(zlib=True, complevel=complevel, shuffle=True)
        v = o.createVariable(name, 'f4', ('time', 'lev', 'lat', 'lon'), **kw)
        v.long_name = title; v.units = 'unknown'
        v.missing_value = fv; v.fmissing_value = fv; v.vmin = fv; v.vmax = fv
        v[0, :, :, 0] = res[name].T
    o.Conventions = 'COARDS'
    o.Source = 'Goddard Modeling and Assimilation Office, NASA/GSFC'
    o.Title = 'Transformed Eulerian Mean (TEM) Diagnostics'
    o.Contact = 'data@gmao.gsfc.nasa.gov'
    o.History = 'File written by tem.py (GFIO v1.0.8 compatible)'
    o.close()
    os.replace(tmp, out)
    if verbose:
        print('Created: %s' % out, flush=True)
    return out


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 1
    monthly, expid, outdir = argv[0], None, '.'
    i = 1
    while i < len(argv):
        if argv[i] == '-expid':
            expid = argv[i + 1]; i += 1
        elif argv[i] == '-outdir':
            outdir = argv[i + 1]; i += 1
        i += 1
    r = write_tem_file(monthly, expid, outdir)
    if r is None:
        print('The monthly file does not contain %s' % ', '.join(TEM_INPUTS))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
