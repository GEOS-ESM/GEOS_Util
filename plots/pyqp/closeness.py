"""Closeness pages  <NAME>_<CMP>_closeness_<REF>.<SEASON>  (port of closeness.gs):
top: experiment minus reference, middle: comparison experiment minus reference, bottom: |top| - |middle|
(negative where the experiment is closer to the reference than the comparison experiment)."""
import math
import os

import numpy as np

from . import grid
from .gencmp import safe_num
from .genplot import RCValues, apply_mask, formula, grads_text, seasonal
from .levels import gnum, shades_diff
from .page import BLUE, RED, Page, rgb01
from .series import Season, yyyymm_label


def _scale_exp(q):
    n = math.log10(q) if q > 0 else 0
    if n < 0:
        n = n - 2
    n = int(n)
    if n > 0:
        n = 0 if n <= 2 else n + 2
    return n


def _stats(a):
    return grid.aave(a)


def closeness_page(pdef, exp_in, exp, cmpc, ref, season_name, outdir, rgb, begdate=None, enddate=None, levtype='DLEVS', long_name=None):
    """cmpc: the comparison experiment (Comparison), ref: the reference (MERRA-2, ERA5 or an observation)"""
    name, gc = pdef.name, pdef.exports[0][1]
    fn_m = formula(name, 'mod') if len(exp_in) > 1 else (lambda a: a)
    ser = exp_in[0].series
    bd, ed = begdate or ser.first, enddate or ser.last
    se = Season(ser, season_name, bd, ed)
    sc = Season(cmpc.inputs[0].series, season_name, bd, ed)
    so = Season(ref.inputs[0].series, season_name, bd, ed)

    qm, lon_e, lat_e = seasonal(exp_in, fn_m, se, pdef.scale)
    cm, lon_c, lat_c = seasonal(cmpc.inputs, cmpc.fn, sc, cmpc.scale)
    qo, lon_o, lat_o = seasonal(ref.inputs, ref.fn, so, ref.scale)

    rcv = RCValues(name, pdef.prefix, gc)
    fact = rcv.get('FACTOR')
    fact = safe_num(fact) if fact else 1.0
    title = rcv.get('TITLE') or '%s:%s  %s' % (name, gc, long_name or name)
    dpct = rcv.get('DPCT')
    dpct = float(dpct) if dpct else 0.1
    fixfact, fixcint = rcv.get('FIXED_PLOT_FACTOR'), rcv.get('FIXED_PLOT_CINT')
    clsfact, clscint = rcv.get('CLOSE_PLOT_FACTOR'), rcv.get('CLOSE_PLOT_CINT')

    modg = apply_mask(grid.to_plot_grid(qm, lon_e, lat_e), pdef) * fact
    codg = apply_mask(grid.to_plot_grid(cm, lon_c, lat_c), pdef) * fact
    obsg = apply_mask(grid.to_plot_grid(qo, lon_o, lat_o), pdef) * fact
    if pdef.math == 'LOG':
        modg, codg, obsg = (np.log10(np.where(a > 0, a, np.nan)) for a in (modg, codg, obsg))
    ok = np.isfinite(obsg)
    difg = np.where(ok, modg - obsg, np.nan)
    cifg = np.where(ok, codg - obsg, np.nan)

    mn, mx = grid.minmax(modg)
    aqmodmax = max(abs(mn), abs(mx))
    avg0, std0 = _stats(difg)
    dqmax = std0 / 3.0
    dqrel = dqmax / aqmodmax * 100 if aqmodmax else 0.0
    dqrel = int(dqrel * 100) / 100.0
    if dqrel < dpct:
        dqrel = dpct
    dqmax = dqrel * aqmodmax / 100.0
    ntop = _scale_exp(dqmax)
    if fixfact:
        ntop = int(safe_num(fixfact))
    if fixcint:
        cint = float(safe_num(fixcint))
    else:
        cint = dqmax * 10.0 ** (-ntop) if ntop < 0 else dqmax / 10.0 ** ntop
    sc_top = 10.0 ** (-ntop) if ntop >= 0 else 10.0 ** (-ntop)
    difg_s = difg / 10.0 ** ntop if ntop >= 0 else difg * 10.0 ** (-ntop)
    cifg_s = cifg / 10.0 ** ntop if ntop >= 0 else cifg * 10.0 ** (-ntop)
    nmid = ntop
    dlevs, dcols_idx, _ = shades_diff(cint)
    dcols = [rgb01(rgb, i) for i in dcols_idx]

    mdifmin, mdifmax = grid.minmax(difg_s)
    amdifmax = max(abs(mdifmin), abs(mdifmax))
    qobsmin, qobsmax = grid.minmax(cifg_s)
    closeness = np.abs(difg_s) - np.abs(cifg_s)
    closmin, closmax = grid.minmax(closeness)
    avgc, stdc = _stats(closeness)
    dq2 = stdc / 3.0
    dqrel2 = dq2 / amdifmax * 100 if amdifmax else 0.0
    dqrel2 = int(dqrel2 * 100) / 100.0
    if dqrel2 < dpct:
        dqrel2 = dpct
    dq2 = dqrel2 * amdifmax / 100.0
    n = _scale_exp(dq2)
    if clsfact:
        n = int(safe_num(clsfact))
    if clscint:
        cint2 = float(safe_num(clscint))
    else:
        cint2 = dq2 * 10.0 ** (-n) if n < 0 else dq2 / 10.0 ** n
    closeness_s = closeness / 10.0 ** n if n >= 0 else closeness * 10.0 ** (-n)
    clevs, ccols_idx, _ = shades_diff(cint2)
    ccols = [rgb01(rgb, i) for i in ccols_idx]
    avgmod, stdmod = _stats(difg_s)
    avgobs, stdobs = _stats(cifg_s)
    avgdif, stddif = _stats(closeness_s)

    lon, lat = grid.LON025, grid.LAT025
    pg = Page()
    pg.map_panel('top', lon, lat, difg_s, dlevs, dcols)
    pg.map_panel('mid', lon, lat, cifg_s, dlevs, dcols)
    pg.map_panel('bot', lon, lat, closeness_s, clevs, ccols)
    pg.vbar(dlevs, dcols, xmid=7.75, ymid=5.5, scaley=1.0)
    pg.hbar(clevs, ccols)

    mathl = pdef.math if pdef.math and pdef.math != 'NULL' else ''
    pg.text(4.25, 10.85, grads_text('%s %s   %s' % (mathl, title, season_name)).strip(), size=10.5, ha='center', weight='bold')

    def xt(k):
        return ('  (x 10** -%d)' % k if k > 0 else '  (x 10**%d)' % k) if k != 0 else ''
    pg.text(4.25, 10.62, '%s (%s,%s) - %s (%s,%s)%s' % (exp.expid, se.climate, se.count_label(), ref.tag, so.climate, so.count_label(), xt(ntop)),
            size=8.8, ha='center')
    pg.text(4.25, 7.22, '%s (%s,%s) - %s (%s,%s)%s' % (cmpc.tag, sc.climate, sc.count_label(), ref.tag, so.climate, so.count_label(), xt(nmid)),
            size=8.8, ha='center')
    pg.text(4.25, 3.80, 'Closeness to %s:  ABS(Top)-ABS(Middle)%s' % (ref.tag, xt(n)), size=8.8, ha='center')
    small = 6.8
    pg.text(0.05, 10.50, 'Target Dates:', size=small, color=BLUE, weight='bold')
    pg.text(0.05, 10.37, 'Beg: ' + yyyymm_label(se.beg), size=small)
    pg.text(0.05, 10.24, 'End: ' + yyyymm_label(se.end), size=small)

    def warn(y, bad):
        if bad:
            pg.text(0.05, y, 'WARNING:', size=small, color=RED, weight='bold')
            pg.text(0.05, y - 0.15, 'Actual Dates', size=small)
            pg.text(0.05, y - 0.30, 'NOT Used!', size=small)
        else:
            pg.text(0.05, y, 'Comparison using:', size=small, color=BLUE, weight='bold')
            pg.text(0.05, y - 0.15, 'Actual Dates', size=small)
    warn(9.90, se.climate != 'Actual' or so.climate != 'Actual')
    for y, s in ((9.40, 'Max: ' + gnum(mdifmax)), (9.25, 'Min: ' + gnum(mdifmin)), (8.95, 'Mean: ' + gnum(avgmod)), (8.80, 'Std: ' + gnum(stdmod))):
        pg.text(0.05, y, s, size=small)
    warn(6.50, sc.climate != 'Actual' or so.climate != 'Actual')
    for y, s in ((5.85, 'Max: ' + gnum(qobsmax)), (5.70, 'Min: ' + gnum(qobsmin)), (5.40, 'Mean: ' + gnum(avgobs)), (5.25, 'Std: ' + gnum(stdobs))):
        pg.text(0.05, y, s, size=small)
    warn(3.50, se.climate != 'Actual' or sc.climate != 'Actual' or so.climate != 'Actual')
    for y, s in ((2.90, 'Max: ' + gnum(closmax)), (2.75, 'Min: ' + gnum(closmin)), (2.45, 'Mean: ' + gnum(avgdif)), (2.30, 'Std: ' + gnum(stddif))):
        pg.text(0.05, y, s, size=small)
    for y, s in ((1.77, 'Plot represents'), (1.62, 'values > %s %%' % gnum(dqrel2)), (1.47, 'Relative Difference'), (1.32, '( DQ/QMax )')):
        pg.text(0.05, y, s, size=5.5)
    pg.text(0.05, 0.08, '( EXPID: %s  DESC: %s )' % (exp.expid, exp.expdsc), size=5.0)

    mth = '_' + pdef.math if pdef.math and pdef.math != 'NULL' else ''
    pfx = (pdef.prefix + '_') if pdef.prefix else ''
    base = os.path.join(outdir, '%s%s_%s_closeness_%s%s.%s' % (name, mth, cmpc.tag, pfx, ref.tag, season_name))
    return pg.save(base), dict(ntop=ntop, n=n, dqrel=dqrel2)
