#!/usr/bin/env python3
"""
time_ave.py -- parallel replacement for time_ave.x

Same command line, same output files, same variable names and attributes as
time_ave.x (post/time_ave.F), but the work is split over (level, variable-group)
tasks that are read in parallel by independent worker processes, instead of one
rank reading every field of every file.  Output variables are written with
lossless compression (deflate 1 + shuffle) unless -nocompress is given.

Semantics that are kept from time_ave.F:
  * strict month test (first time must start the month, no gaps, last time + dt
    must fall in the next month), -strict .false. to switch it off
  * a point is undefined when |x-undef| <= 0.1*|undef|; it needs at least NTCRIT
    defined samples (10 days worth by default, -ntmin) or the mean is undef
  * Var_<x> / Cov_<x>_<y> = E[xy]-E[x]E[y] (population (co)variance of the samples,
    from the QUADRATICS table of the -rc file plus the self pair of every variable)
  * <name> from a 3-name row of the table = mean of the product of zonal-mean
    deviations (the 'star' pairs: USVS, VSTS, ...)
  * diurnal bins (-d, -dv, -md, -mdv): bin k is the k-th sample of the day in file order

Usage (same as time_ave.x):
  time_ave.py -hdf f1.nc4 f2.nc4 ... -rc time_ave.rc -tag EXPID.coll.monthly \\
              -d EXPID.coll.diurnal -expid EXPID [-ntmin N] [-strict F] [-noquad] \\
              [-NO_TEM] [-ignore_nan] [-begdate/-begtime/-enddate/-endtime N] [-ntod N] [-ndt SEC]
New options:
  -nproc N        worker processes (default: half of the allocated cores, at most 64)
  -complevel N    deflate level of the output (default 1; 0 = no compression)
  -nocompress     same as -complevel 0
  -memlimit GB    cap on the memory used by the workers (default: 70% of the node)
"""
import os
import sys
import time
import datetime as dt
import multiprocessing as mp
import zlib

import numpy as np
import netCDF4
import h5py

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tem

UNDEF_DEFAULT = 1.0e15
G = {}          # state shared with the forked workers


# ----------------------------------------------------------------------------
# small helpers (time arithmetic in the NYMD / NHMS integer convention)
# ----------------------------------------------------------------------------
def nsecf(nhms):
    return nhms // 10000 * 3600 + (nhms % 10000) // 100 * 60 + nhms % 100


def nhmsf(nsec):
    return nsec // 3600 * 10000 + (nsec % 3600) // 60 * 100 + nsec % 60


def to_dt(nymd, nhms):
    return dt.datetime(nymd // 10000, (nymd % 10000) // 100, nymd % 100) + dt.timedelta(seconds=nsecf(nhms))


def from_dt(d):
    return d.year * 10000 + d.month * 100 + d.day, d.hour * 10000 + d.minute * 100 + d.second


def tick(nymd, nhms, ndt):
    return from_dt(to_dt(nymd, nhms) + dt.timedelta(seconds=ndt))


def fbool(s):
    s = s.strip().lower().strip('.')
    return s in ('t', 'true', '1', 'yes')


def log(*a):
    print(*a, flush=True)


# ----------------------------------------------------------------------------
# command line (mirrors the Fortran parser)
# ----------------------------------------------------------------------------
def parse_args(argv):
    o = dict(files=[], output='monthly_ave', rcfile='NULL', template='NULL', doutput='NULL',
             begdate=-999, begtime=-999, enddate=-999, endtime=-999, ntmin=-999, ntod=-999, ndt=-999,
             expid='NULL', strict=True, lquad=True, ldquad=False, diurnal=False, mdiurnal=False,
             ignore_nan=False, no_tem=False, nproc=0, complevel=1, memlimit=0.0)
    n = 0
    na = len(argv)

    def val(i):
        return argv[i + 1] if i + 1 < na else None

    while n < na:
        a = argv[n]
        v = val(n)
        if a == '-template': o['template'] = v
        elif a == '-tag': o['output'] = v
        elif a == '-rc': o['rcfile'] = v
        elif a in ('-begdate', '-begtime', '-enddate', '-endtime', '-ntmin', '-ntod', '-ndt'):
            o[a[1:]] = int(v)
        elif a == '-expid': o['expid'] = v
        elif a == '-strict': o['strict'] = fbool(v)
        elif a == '-noquad': o['lquad'] = False
        elif a == '-NO_TEM': o['no_tem'] = True
        elif a == '-ignore_nan': o['ignore_nan'] = True
        elif a == '-nproc': o['nproc'] = int(v)
        elif a == '-complevel': o['complevel'] = int(v)
        elif a == '-nocompress': o['complevel'] = 0
        elif a == '-memlimit': o['memlimit'] = float(v)
        elif a in ('-d', '-dv', '-md', '-mdv'):
            if a in ('-dv', '-mdv'):
                o['ldquad'] = True
            if a in ('-d', '-dv'):
                o['diurnal'] = True
            else:
                o['mdiurnal'] = True
            if v is not None and not v.startswith('-'):
                o['doutput'] = v
        elif a in ('-hdf', '-eta'):
            m = n + 1
            while m < na and not argv[m].startswith('-'):
                o['files'].append(argv[m])
                m += 1
            n = m - 1
        n += 1
    if (o['diurnal'] or o['mdiurnal']) and o['doutput'] == 'NULL':
        o['doutput'] = o['output'] + '_diurnal'
        if o['mdiurnal']:
            o['diurnal'] = False
    return o


def read_rc(path):
    """QUADRATICS: and ALIASES: tables of an ESMF-style rc file."""
    quads, aliases = [], []
    if path == 'NULL':
        return quads, aliases
    table = None
    for line in open(path):
        s = line.split('#')[0].strip()
        if not s:
            continue
        if s.startswith('::'):
            table = None
            continue
        for label, name in (('QUADRATICS:', 'q'), ('ALIASES:', 'a')):
            if s.startswith(label):
                table = name
                s = s[len(label):].strip()
                break
        if table is None or not s:
            continue
        tok = [t.strip().strip("'\"") for t in s.replace(',', ' ').split()]
        tok = [t for t in tok if t]
        if table == 'q' and len(tok) >= 2:
            quads.append((tok[0], tok[1], tok[2] if len(tok) > 2 else 'XXX'))
        elif table == 'a' and len(tok) >= 2:
            aliases.append((tok[0], tok[1]))
    return quads, aliases


def check_quad(q1, q2, vnames, aliases):
    """1-based locations of the two quadratic members (0 = not found); same rules as check_quad in time_ave.F."""
    loc = [0, 0]
    for n, v in enumerate(vnames, 1):
        if v == q1: loc[0] = n
        if v == q2: loc[1] = n
    for a1, a2 in aliases:
        for i, q in ((0, q1), (1, q2)):
            if q == a1:
                for n, v in enumerate(vnames, 1):
                    if v == q or v == a2:
                        loc[i] = n
                        break
    return loc


# ----------------------------------------------------------------------------
# input files
# ----------------------------------------------------------------------------
def parse_time_units(units):
    unit, _, ref = units.partition(' since ')
    ref = ref.strip().replace('T', ' ')
    fmt = '%Y-%m-%d %H:%M:%S' if ref.count(':') == 2 else '%Y-%m-%d %H:%M'
    return unit.strip(), dt.datetime.strptime(ref.split('.')[0], fmt)


def read_times(path):
    ds = netCDF4.Dataset(path)
    t = ds['time']
    unit, ref = parse_time_units(t.units)
    scale = dict(seconds=1, minutes=60, hours=3600, days=86400)[unit if unit in ('seconds', 'minutes', 'hours', 'days') else 'minutes']
    out = [from_dt(ref + dt.timedelta(seconds=int(round(float(x) * scale)))) for x in t[:]]
    ds.close()
    return out


def read_meta(path):
    ds = netCDF4.Dataset(path)
    ds.set_auto_maskandscale(False)
    m = dict(lon=ds['lon'][:], lat=ds['lat'][:], lev=ds['lev'][:] if 'lev' in ds.variables else np.zeros(0))
    m['levunits'] = getattr(ds['lev'], 'units', 'hPa') if 'lev' in ds.variables else 'hPa'
    t = ds['time']
    m['timinc'] = int(getattr(t, 'time_increment', 0))
    m['vars'] = []
    undef = None
    for name, v in ds.variables.items():
        d = v.dimensions
        if len(d) == 4 and d[0] == 'time' and d[2] == 'lat' and d[3] == 'lon':
            km = v.shape[1]
        elif len(d) == 3 and d[0] == 'time' and d[1] == 'lat' and d[2] == 'lon':
            km = 0
        else:
            continue
        attrs = {a: v.getncattr(a) for a in v.ncattrs()}
        if undef is None:
            for key in ('missing_value', 'fmissing_value', '_FillValue'):
                if key in attrs:
                    undef = float(np.asarray(attrs[key]).ravel()[0])
                    break
        m['vars'].append(dict(name=name, km=km, long_name=attrs.get('long_name', name), units=attrs.get('units', ''),
                              vmin=float(attrs.get('vmin', -UNDEF_DEFAULT)), vmax=float(attrs.get('vmax', UNDEF_DEFAULT))))
    m['undef'] = UNDEF_DEFAULT if undef is None else undef
    ds.close()
    return m


# ----------------------------------------------------------------------------
# the sample list (strict test, date window, diurnal bin of every sample)
# ----------------------------------------------------------------------------
def build_samples(file_times, ndt, ntods, o):
    samples = []
    k = 0
    first = True
    nymdp = nhmsp = 0
    year = month = 0
    yearp = monthp = 0
    nymd0 = nhms0 = 0
    for f, times in enumerate(file_times):
        for m, (nymd, nhms) in enumerate(times):
            if nhms < 0:
                nhms = nhmsf(nsecf(nhms) + 86400)
                nymd, nhms = tick(nymd, nhms, -86400)
            if (o['begdate'] != -999 and o['begtime'] != -999) and (o['begdate'] > nymd or (o['begdate'] == nymd and o['begtime'] > nhms)):
                continue
            if (o['enddate'] != -999 and o['endtime'] != -999) and (o['enddate'] < nymd or (o['enddate'] == nymd and o['endtime'] < nhms)):
                continue
            k += 1
            if k > ntods:
                k = 1
            if o['ntod'] == -999 or o['ntod'] == nhms:
                year, month = nymd // 10000, (nymd % 10000) // 100
                if o['strict'] and first:
                    pm = tick(nymd, nhms, -ndt)[0]
                    if year == pm // 10000 and month == (pm % 10000) // 100:
                        raise SystemExit('Date: %d Time: %d is NOT correct First Time Period!' % (nymd, nhms))
                if o['strict'] and not first:
                    if nymd != nymdp or nhms != nhmsp:
                        raise SystemExit('Date: %d Time: %d not found!' % (nymdp, nhmsp))
                nymdp, nhmsp = nymd, nhms
                samples.append((f, m, k if ntods else 0))
                if first:
                    nymd0, nhms0 = nymd, nhms
                    first = False
                nymdp, nhmsp = tick(nymdp, nhmsp, ndt)
                yearp, monthp = nymdp // 10000, (nymdp % 10000) // 100
    if not samples:
        raise SystemExit('No time periods selected')
    if o['strict'] and year == yearp and month == monthp:
        raise SystemExit('Date: %d Time: %d is NOT correct Last Time Period!' % (nymdp, nhmsp))
    return samples, nymd0, nhms0


# ----------------------------------------------------------------------------
# the quadratic table
# ----------------------------------------------------------------------------
def build_quads(vnames, quads, aliases, lquad):
    q = list(quads)
    if lquad:
        q += [(v, v, 'XXX') for v in vnames]
    out = []        # dict(i1,i2,name,long_name,star)
    for q1, q2, q3 in q:
        l1, l2 = check_quad(q1, q2, vnames, aliases)
        if l1 * l2 == 0:
            continue
        v1, v2 = vnames[l1 - 1], vnames[l2 - 1]
        if q1 == q2:
            name, title = 'Var_' + v1, 'Variance_of_' + v1
        else:
            name, title = 'Cov_%s_%s' % (v1, v2), 'Covariance_of_%s_and_%s' % (v1, v2)
        if q3 != 'XXX':
            name = q3
        star = 'star' in q1
        if star:
            title = 'Product_of_Zonal_Mean_Deviations_of_%s_and_%s' % (v1, v2)
        out.append(dict(i1=l1 - 1, i2=l2 - 1, name=name, long_name=title, star=star))
    return out


def make_tasks(meta, quads, nlev, nproc, vmax):
    """tasks = (level or 0, tuple of variable indices, tuple of quadratic indices) ; variables that appear
    together in a cross product stay in one task."""
    nv = len(meta['vars'])
    parent = list(range(nv))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for q in quads:
        if q['i1'] != q['i2']:
            if meta['vars'][q['i1']]['km'] == meta['vars'][q['i2']]['km']:
                parent[find(q['i1'])] = find(q['i2'])
    comps = {}
    for i in range(nv):
        comps.setdefault(find(i), []).append(i)
    comps = sorted(comps.values(), key=len, reverse=True)
    out = []
    for km_class in (True, False):          # 3-D then 2-D
        cl = [c for c in comps if (meta['vars'][c[0]]['km'] > 0) == km_class]
        if not cl:
            continue
        nlevels = nlev if km_class else 1
        vm = vmax
        while True:
            groups = []
            for c in cl:
                for g in groups:
                    if len(g) + len(c) <= vm:
                        g.extend(c)
                        break
                else:
                    groups.append(list(c))
            if len(groups) * nlevels >= 2 * nproc or vm <= 1:
                break
            vm = max(1, vm // 2)
        for g in groups:
            gs = set(g)
            qi = [i for i, q in enumerate(quads) if q['i1'] in gs and q['i2'] in gs
                  and meta['vars'][q['i1']]['km'] == meta['vars'][q['i2']]['km']]
            for L in (range(1, nlev + 1) if km_class else [0]):
                out.append((L, tuple(sorted(g)), tuple(qi)))
    return out


# ----------------------------------------------------------------------------
# workers
# ----------------------------------------------------------------------------
def defined(x, undef, thr):
    return np.abs(x - undef) > thr


def zstar(x, undef, thr):
    """Deviation from the zonal mean.  The mean is a sequential float32 sum over longitude divided by the
    float32 count, exactly as zmean in mpi_util.F, so the results are the same as those of time_ave.x
    (a float64 sum differs by up to 1e-3 in the products of the small deviations)."""
    ok = x != undef
    qsum = np.add.accumulate(np.where(ok, x, np.float32(0)), axis=1, dtype=np.float32)[:, -1]
    isum = ok.sum(axis=1).astype(np.float32)
    qz = np.where(isum != 0, qsum / np.where(isum != 0, isum, np.float32(1)), undef).astype(np.float32)
    dev = np.where(defined(x, undef, thr) & (qz != undef)[:, None], x - qz[:, None], undef).astype(np.float32)
    return dev


def run_task(task):
    L, vidx, qidx = task
    S = G
    meta, quads, files, samples = S['meta'], S['quads'], S['files'], S['samples']
    undef = np.float32(S['undef'])
    thr = np.float32(0.1) * np.float32(abs(S['undef']))
    ntods, ntcrit = S['ntods'], S['ntcrit']
    ldquad, ignore_nan = S['ldquad'], S['ignore_nan']
    ny, nx = len(meta['lat']), len(meta['lon'])
    nb = ntods + 1 if ntods else 1
    cdt = np.uint16 if len(samples) < 65000 else np.int32
    vars_ = meta['vars']
    sums, cnts = {}, {}
    for i in vidx:
        sums[('v', i)] = np.zeros((nb, ny, nx))
        cnts[('v', i)] = np.zeros((nb, ny, nx), cdt)
    for qi in qidx:
        sums[('q', qi)] = np.zeros((nb if ldquad else 1, ny, nx))
        cnts[('q', qi)] = np.zeros((nb if ldquad else 1, ny, nx), cdt)
    problems = []
    t0 = time.time()
    cur = None
    ds = None
    for f, m, k in samples:
        if f != cur:
            if ds is not None:
                ds.close()
            ds = netCDF4.Dataset(files[f])
            ds.set_auto_maskandscale(False)
            cur = f
        dum = {}
        for i in vidx:
            v = ds[vars_[i]['name']]
            x = np.asarray(v[m, L - 1] if vars_[i]['km'] else v[m])
            bad = ~np.isfinite(x)
            if bad.any():
                problems.append('Nan or Infinity in %s level %d (file %s)' % (vars_[i]['name'], L, os.path.basename(files[f])))
                if ignore_nan:
                    x = np.where(bad, undef, x).astype(np.float32)
                else:
                    ds.close()
                    return dict(error=problems[-1])
            dum[i] = x
            ok = defined(x, undef, thr)
            xm = np.where(ok, x, 0)
            s, c = sums[('v', i)], cnts[('v', i)]
            s[0] += xm
            c[0] += ok
            if ntods:
                s[k] += xm
                c[k] += ok
        for qi in qidx:
            q = quads[qi]
            x1, x2 = dum[q['i1']], dum[q['i2']]
            if q['star']:
                x1, x2 = zstar(x1, undef, thr), zstar(x2, undef, thr)
            ok = defined(x1, undef, thr) & defined(x2, undef, thr)
            pr = np.where(ok, x1 * x2, 0)
            s, c = sums[('q', qi)], cnts[('q', qi)]
            s[0] += pr
            c[0] += ok
            if ntods and ldquad:
                s[k] += pr
                c[k] += ok
    if ds is not None:
        ds.close()

    # means (UNDEF where too few samples)
    nc = np.full(nb, ntcrit, dtype=np.int64)
    if ntods:
        nc[1:] = max(1, ntcrit // ntods)
    mean, valid = {}, {}
    for key, s in sums.items():
        c = cnts[key]
        need = nc[:s.shape[0], None, None]
        v = c >= need
        with np.errstate(invalid='ignore', divide='ignore'):
            mean[key] = np.where(v, s / np.maximum(c, 1), float(undef))
        valid[key] = v
    res = {}
    level = S['complevel']
    for i in vidx:
        res[vars_[i]['name']] = pack(mean[('v', i)].astype(np.float32), level)
    for qi in qidx:
        q = quads[qi]
        mq, vq = mean[('q', qi)], valid[('q', qi)]
        if not q['star']:
            m1, m2 = mean[('v', q['i1'])], mean[('v', q['i2'])]
            nbq = mq.shape[0]
            out = np.where(vq, mq - m1[:nbq] * m2[:nbq], float(undef))
            if nbq > 1:
                out = np.where(valid[('v', q['i1'])][:nbq] & valid[('v', q['i2'])][:nbq], out, float(undef))
        else:
            out = mq
        res[q['name']] = pack(out.astype(np.float32), level)
    return dict(L=L, res=res, secs=time.time() - t0, problems=problems)


def pack(a, level):
    """One compressed HDF5 chunk (shuffle + deflate, as netCDF4 'zlib+shuffle') per bin of a (nbin, ny, nx) float32 array."""
    out = []
    for b in range(a.shape[0]):
        raw = np.ascontiguousarray(a[b]).view(np.uint8)
        if level > 0:
            raw = raw.reshape(-1, 4).T
            out.append(zlib.compress(raw.tobytes(), level))
        else:
            out.append(raw.tobytes())
    return out


# ----------------------------------------------------------------------------
# output
# ----------------------------------------------------------------------------
def create_output(path, meta, names, titles, units, kms, vmins, vmaxs, nymd0, nhms0, nt, tinc_min, tinc_attr, complevel, undef):
    ds = netCDF4.Dataset(path, 'w', format='NETCDF4_CLASSIC')
    nx, ny, nz = len(meta['lon']), len(meta['lat']), len(meta['lev'])
    ds.createDimension('lon', nx)
    ds.createDimension('lat', ny)
    if nz > 0:                      # collections with only 2-D fields have no vertical dimension
        ds.createDimension('lev', nz)
    ds.createDimension('time', None)
    v = ds.createVariable('lon', 'f8', ('lon',)); v.long_name = 'longitude'; v.units = 'degrees_east'; v[:] = meta['lon']
    v = ds.createVariable('lat', 'f8', ('lat',)); v.long_name = 'latitude'; v.units = 'degrees_north'; v[:] = meta['lat']
    if nz > 0:
        v = ds.createVariable('lev', 'f8', ('lev',)); v.long_name = 'vertical level'; v.units = meta['levunits']; v.positive = 'down'; v[:] = meta['lev']
    v = ds.createVariable('time', 'i4', ('time',))
    v.long_name = 'time'
    d0 = to_dt(nymd0, nhms0)
    v.units = 'minutes since %s' % d0.strftime('%Y-%m-%d %H:%M:%S')
    v.time_increment = np.int32(tinc_attr)
    v.begin_date = np.int32(nymd0)
    v.begin_time = np.int32(nhms0)
    v[:] = np.arange(nt, dtype=np.int32) * tinc_min
    fv = np.float32(undef)
    for name, title, un, km, vmin, vmax in zip(names, titles, units, kms, vmins, vmaxs):
        dims = ('time', 'lev', 'lat', 'lon') if km else ('time', 'lat', 'lon')
        chunks = (1, 1, ny, nx) if km else (1, ny, nx)
        kw = dict(fill_value=fv, chunksizes=chunks)
        if complevel > 0:
            kw.update(zlib=True, complevel=complevel, shuffle=True)
        v = ds.createVariable(name, 'f4', dims, **kw)
        v.long_name = title
        v.units = un
        v.missing_value = fv
        v.fmissing_value = fv
        v.vmin = np.float32(vmin)
        v.vmax = np.float32(vmax)
    ds.Conventions = 'COARDS'
    ds.Source = 'Unknown'
    ds.Title = 'Unknown'
    ds.Contact = 'Unknown'
    ds.History = 'File written by time_ave.py (GFIO v1.0.8 compatible)'
    return ds


def available_memory_gb():
    try:
        v = os.environ.get('SLURM_MEM_PER_NODE')
        if v:
            return float(v) / 1024.0
        for line in open('/proc/meminfo'):
            if line.startswith('MemTotal'):
                return float(line.split()[1]) / 1048576.0
    except Exception:
        pass
    return 64.0


# ----------------------------------------------------------------------------
def main(argv):
    t_start = time.time()
    o = parse_args(argv)
    if not o['files']:
        print(__doc__)
        return 1
    files = o['files']
    quads_rc, aliases = read_rc(o['rcfile'])
    name = o['template'] if o['template'] != 'NULL' else files[0]
    ext = name.rsplit('.', 1)[-1]
    meta = read_meta(name)
    undef = meta['undef']
    # Half of the cores, at most 64 workers: with every core busy the file-system client is starved of CPU
    # and file opens go from 0.015 s to 0.4 s (measured on a Milan node with GPFS).
    ncpu = len(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else os.cpu_count()
    nproc = o['nproc'] or min(64, max(1, ncpu // 2))
    nproc = max(1, nproc)

    # time step bookkeeping
    timinc = meta['timinc']
    ndt = o['ndt']
    if o['ntod'] != -999:
        ndt = 86400
    if ndt == -999:
        ndt = nsecf(timinc)
    if timinc == 0:
        log('Warning, time_increment is 0: reset to 060000 (use -ndt SEC to override)')
        timinc = 60000
        ndt = nsecf(timinc)
    ntods = 0
    if o['diurnal'] or o['mdiurnal']:
        if ndt < 86400:
            ntods = 86400 // ndt
    if o['ntmin'] == -999:
        ntcrit = int(10 * (86400.0 / float(nsecf(timinc)))) if o['ntod'] == -999 else 10
    else:
        ntcrit = o['ntmin']

    log('time_ave.py: %d files, %d worker processes' % (len(files), nproc))
    t0 = time.time()
    ctx = mp.get_context('fork')
    nread = min(nproc, len(files))
    with ctx.Pool(nread) as p:
        file_times = p.map(read_times, files, chunksize=max(1, len(files) // (nread * 4)))
    samples, nymd0, nhms0 = build_samples(file_times, ndt, ntods, o)
    log('  %d time periods selected (first %08d %06d), ntcrit = %d, ntods = %d   [%.1fs]'
        % (len(samples), nymd0, nhms0, ntcrit, ntods, time.time() - t0))

    vars_ = meta['vars']
    vnames = [v['name'] for v in vars_]
    quads = build_quads(vnames, quads_rc, aliases, o['lquad'])
    nlev = len(meta['lev'])
    ny, nx = len(meta['lat']), len(meta['lon'])

    # memory estimate for one task -> number of concurrent workers
    plane = ny * nx * 8
    nb = ntods + 1 if ntods else 1
    vmax = 8
    tasks = make_tasks(meta, quads, nlev, nproc, vmax)
    est = max(len(t[1]) * nb * (plane + plane // 4) + len(t[2]) * (nb if o['ldquad'] else 1) * (plane + plane // 4) for t in tasks)
    est += 12 * ny * nx * 4 * 8
    memlim = (o['memlimit'] or 0.7 * available_memory_gb()) * 1024 ** 3
    nwork = int(max(1, min(nproc, len(tasks), memlim // max(est, 1))))
    log('  %d tasks, about %.2f GB per task, %d workers' % (len(tasks), est / 1024 ** 3, nwork))

    G.update(meta=meta, quads=quads, files=files, samples=samples, undef=undef, ntods=ntods, ntcrit=ntcrit,
             ldquad=o['ldquad'], ignore_nan=o['ignore_nan'], complevel=o['complevel'])

    # output layout
    prim = [(v['name'], v['long_name'], v['units'], v['km'], v['vmin'], v['vmax']) for v in vars_]
    qout = []
    for q in quads:
        v1, v2 = vars_[q['i1']], vars_[q['i2']]
        qout.append((q['name'], q['long_name'], v1['units'] + ' ' + v2['units'], v1['km'], undef, undef))
    date0 = '%06d' % (nymd0 // 100)
    hdfile = '%s.%s.%s' % (o['output'], date0, ext)
    tmp = hdfile + '.tmp%d' % os.getpid()

    def cols(lst):
        return [list(c) for c in zip(*lst)]
    pc, qc = cols(prim), cols(qout)
    allc = [a + b for a, b in zip(pc, qc)]
    mon = create_output(tmp, meta, *allc, nymd0, nhms0, 1, 360, 60000, o['complevel'], undef)
    dur = None
    dfile = dtmp = None
    ndv = len(prim) + (len(qout) if o['ldquad'] else 0)
    if ntods and (o['diurnal'] or o['mdiurnal']):
        dsel = [list(c[:ndv]) for c in allc]
        tinc = 86400 // ntods // 60
        if o['diurnal']:
            dfile = '%s.%s.%s' % (o['doutput'], date0, ext)
            dtmp = dfile + '.tmp%d' % os.getpid()
            dur = create_output(dtmp, meta, *dsel, nymd0, nhms0, ntods, tinc, nhmsf(86400 // ntods), o['complevel'], undef)
        else:
            dur = 'md'
            dsel_cols = dsel
    # The netCDF layout (dimensions, attributes, chunking, filters) is created above; the data chunks are
    # compressed by the workers and stored here as ready-made HDF5 chunks, so this process does no compression.
    mon.close()
    if dur is not None and dur != 'md':
        dur.close()
    hmon = h5py.File(tmp, 'r+')
    hdur = h5py.File(dtmp, 'r+') if (dur is not None and dur != 'md') else None
    # netCDF4 extends the unlimited time dimension lazily; do it here so the chunks have somewhere to go
    for hf, nt in ((hmon, 1), (hdur, ntods)):
        if hf is None:
            continue
        for nm in hf:
            d = hf[nm]
            if d.ndim >= 3 and d.shape[0] < nt:
                d.resize(nt, axis=0)
    nfin = 0
    errors = []
    t0 = time.time()
    pool = ctx.Pool(nwork)
    try:
        for r in pool.imap_unordered(run_task, tasks, chunksize=1):
            if 'error' in r:
                errors.append(r['error'])
                break
            L = r['L']
            for nm, chunks in r['res'].items():
                ds = hmon[nm]
                off = (0, L - 1, 0, 0) if ds.ndim == 4 else (0, 0, 0)
                ds.id.write_direct_chunk(off, chunks[0])
                if hdur is not None and nm in hdur and len(chunks) > 1:
                    dd = hdur[nm]
                    for k in range(ntods):
                        off = (k, L - 1, 0, 0) if dd.ndim == 4 else (k, 0, 0)
                        dd.id.write_direct_chunk(off, chunks[k + 1])
            nfin += 1
            if nfin % max(1, len(tasks) // 10) == 0:
                log('  %d/%d tasks done  (%.0fs)' % (nfin, len(tasks), time.time() - t0))
    except BaseException:
        errors.append('exception while writing: %r' % (sys.exc_info()[1],))
        raise
    finally:
        pool.terminate()
        pool.join()
        hmon.close()
        if hdur is not None:
            hdur.close()
        if errors:
            for t in (tmp, dtmp):
                if t and os.path.exists(t):
                    os.remove(t)
    if errors:
        for t in (tmp, dtmp):
            if t and os.path.exists(t):
                os.remove(t)
        log('Error: ' + errors[0])
        return 1
    os.replace(tmp, hdfile)
    log('Created: %s' % hdfile)
    if dfile:
        os.replace(dtmp, dfile)
        log('Created: %s' % dfile)
    if o['mdiurnal']:
        log('Warning: -md/-mdv (one file per time of day) is not implemented yet in time_ave.py')

    have = set(vnames) | {q['name'] for q in quads}
    if not o['no_tem'] and all(n in have for n in tem.TEM_INPUTS):
        expid = o['expid'] if o['expid'] != 'NULL' else os.path.basename(files[0]).split('.')[0]
        tem.write_tem_file(hdfile, expid, outdir=os.getcwd())      # as time_ave.x: written in the current directory
    log('time_ave.py done in %.1fs' % (time.time() - t_start))
    return 0


if __name__ == '__main__':
    for v in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS'):
        os.environ.setdefault(v, '1')
    sys.exit(main(sys.argv[1:]))
