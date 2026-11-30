"""QBO page  QBO_<TAG>.gif (port of zcmp1/qbo and qbo.plt): time-height section of the zonal-mean zonal wind averaged between
10S and 10N, the experiment above and a comparison dataset below (the whole record of each).  A year-level plot, written
to <out> (flat) or <out>/<year>.
"""
import os

import netCDF4
import numpy as np

from .gencmp import Source
from .gradsfiles import read_rgb
from .obs import verification_dir
from .page import Page, rgb01
from .series import find_var
from .gencmp import safe_num

CLEVS = [-36, -32, -28, -24, -20, -16, -12, -8, -4, 4, 8, 12, 16, 20, 24, 28, 32, 36]
CCOLS = [55, 49, 47, 45, 44, 36, 34, 33, 32, 0, 21, 22, 23, 24, 25, 26, 27, 28, 69]
YT = [1000, 700, 500, 300, 200, 100, 70, 50, 30, 20, 10, 7, 5, 3, 2, 1, 0.4, 0.2, 0.1]


def _month_value(path, name):
    ds = netCDF4.Dataset(path)
    ds.set_auto_maskandscale(False)
    try:
        v = find_var(ds, name)
        lat = np.asarray(ds['lat'][:], dtype=np.float64)
        lev = np.asarray(ds['lev'][:], dtype=np.float64)
        sel = np.where((lat >= -10 - 1e-6) & (lat <= 10 + 1e-6))[0]
        a = np.asarray(v[0, :, sel[0]:sel[-1] + 1, :], dtype=np.float64)
        fills = [float(getattr(v, k)) for k in ('_FillValue', 'missing_value') if hasattr(v, k)]
    finally:
        ds.close()
    a[np.abs(a) > 1e14] = np.nan
    for f in fills:
        a[a == f] = np.nan
    with np.errstate(all='ignore'):
        z = np.nanmean(a, axis=2)                                   # zonal mean (lev, lat)
        w = np.cos(np.deg2rad(lat[sel]))[None, :] * np.isfinite(z)
        out = np.nansum(np.where(np.isfinite(z), z, 0.0) * w, axis=1) / np.where(w.sum(axis=1) > 0, w.sum(axis=1), np.nan)
    return lev, out


def record(src):
    coll, alias, scale = src.locate('U', 'DYN')
    ser = src.series(coll)
    sc = safe_num(scale)
    keys = [k for k in ser.keys]
    cols, lev = [], None
    if len(keys) > 8:
        import multiprocessing as mp
        with mp.get_context('fork').Pool(min(16, len(os.sched_getaffinity(0)))) as pool:
            res = pool.starmap(_month_value, [(ser.files[k], alias) for k in keys], chunksize=4)
        for lev, v in res:
            cols.append(v * sc)
    else:
        for k in keys:
            lev, v = _month_value(ser.files[k], alias)
            cols.append(v * sc)
    t = np.array([k // 100 + ((k % 100) - 1) / 12.0 for k in keys])
    return t, lev, np.array(cols).T                               # (lev, time)


def _panel(pg, box, t, lev, z, tlim, rgb):
    x0, y0, x1, y1 = box
    ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
    cols = [rgb01(rgb, i) for i in CCOLS]
    keep = (lev <= 1000.0 + 1e-6) & (lev >= 0.1 * (1 - 1e-6))
    if len(t) > 1 and np.isfinite(z[keep]).any():
        Z = np.ma.masked_invalid(z[keep])
        ax.contourf(t, lev[keep], Z, levels=CLEVS, colors=cols, extend='both')
        ax.contour(t, lev[keep], Z, levels=[-4, 4], colors='k', linewidths=0.6)
    elif len(t) == 1:
        ax.plot([t[0]] * 2, [1000, 0.1], color='k', lw=0.5)
    ax.set_yscale('log')
    ax.set_ylim(1000.0, 0.1)
    ax.set_xlim(*tlim)
    ax.set_yticks(YT)
    ax.set_yticklabels(['%g' % v for v in YT], fontsize=7)
    ax.minorticks_off()
    ticks = list(range(int(np.ceil(tlim[0] / 5.0) * 5), int(tlim[1]) + 1, 5))
    ax.set_xticks(ticks)
    ax.set_xticklabels([str(v) for v in ticks], fontsize=8)
    ax.tick_params(length=3, width=0.8, pad=2)
    for s in ax.spines.values():
        s.set_linewidth(1.0)
    return cols


def page(exp, cmp_, outdir, rgb):
    tm, lm, zm = record(exp)
    to, lo, zo = record(cmp_)
    tlim = (min(tm[0], to[0]), max(tm[-1], to[-1]) + 1.0 / 12)
    pg = Page(landscape=True)
    cols = _panel(pg, (1.47, 5.02, 10.50, 7.51), tm, lm, zm, tlim, rgb)
    _panel(pg, (1.47, 1.06, 10.50, 3.51), to, lo, zo, tlim, rgb)
    pg.hbar(CLEVS, cols, xmid=6.0, ymid=4.30, snum=0.8, xwid=0.463, height=0.2)
    pg.text(6.0, 8.1, '(Zonal U-Wind, Lat: -10,10 Average)', size=11, ha='center')
    pg.text(6.0, 7.7, exp.expdsc, size=10, ha='center')
    pg.text(6.0, 3.7, cmp_.expdsc, size=10, ha='center')
    return pg.save(os.path.join(outdir, 'QBO_%s' % cmp_.expid))


def run_all(exp, outdir, cmpexps=(), log=print):
    rgb = read_rgb()
    made = []
    for path in ['MERRA2_MEANS'] + list(cmpexps):
        p = path if os.path.isabs(path) else os.path.join(verification_dir(), path)
        try:
            made.append(os.path.basename(page(exp, Source(p), outdir, rgb)))
        except Exception as e:
            log('   qbo %s: %r' % (path, e))
    return made
