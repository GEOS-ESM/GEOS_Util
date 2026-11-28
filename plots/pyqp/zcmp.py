"""Prognostic zonal-mean comparisons  horiz_<TAG>_<pname>_z<PTOP> / _zlog<PTOP>.<SEASON>  (port of zcmp/progz + zplt).

The pressure tops and the unit factors of every field are read from progz, the contour levels and colours (and the
difference levels) from the configuration block of zplt, which is run by gsrun.
"""
import math
import os
import re

import numpy as np

from .gencmp import safe_num
from .genplot import Input, grads_text
from .gradsfiles import floats, geosutil_plots, ints
from .gsrun import run_region
from .hcmp import GCMAP, PNAME
from .iauz import _to_model_grid
from .levels import gnum, shades_diff
from .page import BLUE, PANEL, RED, Page, rgb01
from .series import Season, yyyymm_label
from .template import _ylevs, seasonal_zonal

SUPPORTED = ('U', 'V', 'T', 'Q', 'RH2', 'ZLE', 'OMEGA', 'W', 'DIVG', 'EPV', 'VORT', 'O3', 'QLTOT', 'QITOT')


def progz_table():
    """{export: (facm, [(ptop, log)])} from the 'if( EXPORT = ...' lines of progz"""
    out = {}
    for line in open(os.path.join(geosutil_plots(), 'zcmp', 'progz')):
        m = re.match(r'\s*if\(\s*EXPORT\s*=\s*"(\w+)"\s*\)\s*;\s*facm\s*=\s*([0-9.e+-]+)\s*;\s*nplots\s*=\s*\d+\s*;\s*ptops\s*=\s*"([^"]*)"', line)
        if m and m.group(1) not in out:
            tops = []
            for t in m.group(3).split():
                tops.append((t[:-2], True) if t.endswith(':L') else (t, False))
            out[m.group(1)] = (float(m.group(2)), tops)
    return out


def config(export, ptop_s, log, levtype, rc):
    scale = 'LOG' if (log and float(ptop_s) < 10) else ''
    path = os.path.join(geosutil_plots(), 'zcmp', 'zplt')
    return run_region(path, r'^if\( EXPORT = "U"', r"^'set vpage off'", dict(EXPORT=export, scale=scale, LEVTYPE=levtype, dpct='NULL'), rc)


def _stats(a, lat):
    """GrADS 'stats' of a (lev, lat) field: cos-weighted mean over latitudes 2..ny-1 of every level, then the mean over levels"""
    w = np.cos(np.deg2rad(lat))[1:-1]
    avgs, vs = [], []
    a = a[:, 1:-1]
    for k in range(a.shape[0]):
        ok = np.isfinite(a[k])
        if not ok.any():
            continue
        avgs.append((a[k][ok] * w[ok]).sum() / w[ok].sum())
    avg = float(np.mean(avgs))
    for k in range(a.shape[0]):
        ok = np.isfinite(a[k])
        if ok.any():
            vs.append(((a[k][ok] ** 2 - avg * avg) * w[ok]).sum() / w[ok].sum())
    return avg, float(np.sqrt(max(np.mean(vs), 0.0)))


def getcint(qz, lat, qmax, dpct, cintdiff_dynamic=False):
    avg, std = _stats(qz, lat)
    dqmax = std / 3.0
    dqrel = 100 * dqmax / qmax if qmax else 0.0
    dqrel = int(dqrel * 1000) / 1000.0
    cint = dqmax
    if dqrel < dpct:
        dqrel = dpct
        dqmax = dqrel * qmax / 100
        cint = dqmax
    count = 0
    fact = 1.0
    lg = math.log10(cint) if cint > 0 else 0
    if lg < 0:
        lg -= 0.5
        count = int(abs(lg))
        fact = 10.0 ** count
    cint *= fact
    while cint < 1 and count < 20:
        count += 1
        fact *= 10
        cint = fact * dqmax
        cint = int(cint)
    cint = int(cint * 10) / 10.0
    return count, cint, dqmax, dqrel


def zcmp_page(exp, cmp_, kind, export, ptop_s, log, season_name, outdir, rgb, rc, begdate=None, enddate=None, cintdiff=True,
              tag=None, facm=1.0):
    gc = GCMAP[export]
    coll_e, coll_c = exp.locate(export, gc), cmp_.locate(export, gc)
    ser_e, ser_c = exp.series(coll_e[0]), cmp_.series(coll_c[0])
    bd, ed = begdate or ser_e.first, enddate or ser_e.last
    se, sc = Season(ser_e, season_name, bd, ed), Season(ser_c, season_name, bd, ed)
    levtype = 'D' if kind == 'A' else 'A'
    cfg = config(export, ptop_s, log, levtype, rc)
    ptop = float(ptop_s)

    zm, lev_m, lat_m = seasonal_zonal([Input(ser_e, coll_e[1], coll_e[2])], lambda a: a, se)
    zo, lev_o, lat_o = seasonal_zonal([Input(ser_c, coll_c[1], coll_c[2])], lambda a: a, sc)
    zo_m = _to_model_grid(zo, lev_o, lat_o, lev_m, lat_m)
    keep = (lev_m <= 1000.0 + 1e-6) & (lev_m >= ptop * (1 - 1e-6))
    lev = lev_m[keep]
    M, O = zm[keep] * facm, zo_m[keep] * facm
    D = M - O
    qmax = max(abs(np.nanmin(M)), abs(np.nanmax(M)))

    clevs, ccols = floats(cfg['clevs']), ints(cfg['ccols'])
    ccols = (ccols + [ccols[-1]] * (len(clevs) + 1))[:len(clevs) + 1]
    keep_l = [0]
    for i in range(1, len(clevs)):
        if clevs[i] > clevs[keep_l[-1]]:
            keep_l.append(i)
    if len(keep_l) != len(clevs):
        ccols = [ccols[0]] + [ccols[i + 1] for i in keep_l]
        clevs = [clevs[i] for i in keep_l]
    top_cols = [rgb01(rgb, i) for i in ccols]

    dpct = float(cfg['dpct']) if cfg.get('dpct') not in (None, 'NULL') else 0.5
    n, dqrel = 0, None
    dlevs_s, dcols_s = cfg.get('dlevs'), cfg.get('dcols')
    if not cintdiff and dlevs_s not in (None, 'NULL') and dcols_s not in (None, 'NULL'):
        dlevs = floats(dlevs_s)
        di = ints(dcols_s)
        di = (di + [di[-1]] * (len(dlevs) + 1))[:len(dlevs) + 1]
        Dp, cint, hb = D, None, 0.65
    else:
        cnt, cint, dqmax, dqrel = getcint(D, lat_m, qmax, dpct)
        n = -cnt
        fp, fc = cfg.get('fixpltfact'), cfg.get('fixpltcint')
        if fp not in (None, 'NULL'):
            n = int(float(safe_num(fp)))
        if fc not in (None, 'NULL'):
            cint = float(safe_num(fc))
        dlevs, di, _ = shades_diff(cint)
        Dp = D / 10.0 ** n
        hb = 0.55
    dcols = [rgb01(rgb, i) for i in di]

    pg = Page()
    ylev_ticks = _ylevs(ptop)

    def panel(key, F, levs_, cols_, lines):
        x0, y0, x1, y1 = PANEL[key]
        ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
        Fm = np.ma.masked_invalid(F)
        if np.isfinite(F).any() and all(b > a for a, b in zip(levs_, levs_[1:])):
            ax.contourf(lat_m, lev, Fm, levels=levs_, colors=cols_, extend='both')
            ax.contour(lat_m, lev, Fm, levels=lines, colors='k', linewidths=0.8)
        ax.set_xlim(-90, 90)
        if log:
            ax.set_yscale('log')
            ax.set_yticks(ylev_ticks)
            ax.set_yticklabels(['%g' % v for v in ylev_ticks], fontsize=6.5)
            ax.set_ylim(1000.0, ptop)
        else:
            ax.set_ylim(1000.0, ptop)
            ticks = [v for v in (1000, 700, 500, 300, 200, 100, 70, 50, 30, 20, 10) if v >= ptop] if ptop < 100 else list(range(100, 1001, 100))
            ax.set_yticks(ticks)
            ax.set_yticklabels([str(v) for v in ticks], fontsize=6.5)
        ax.minorticks_off()
        ax.set_xticks(range(-90, 91, 30))
        ax.set_xticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=6.5)
        ax.tick_params(length=2.5, width=0.8, pad=2)
        for s in ax.spines.values():
            s.set_linewidth(0.9)

    panel('top', M, clevs, top_cols, clevs)
    panel('mid', O, clevs, top_cols, clevs)
    panel('bot', Dp, dlevs, dcols, [-cint, cint] if cint is not None else dlevs)
    pg.vbar(clevs, top_cols, xmid=7.75, ymid=5.5, scaley=1.0, snum=0.8)
    pg.hbar(dlevs, dcols, snum=hb)
    for y in (9.1, 5.7, 2.3):
        pg.text(0.80, y, 'Pressure (hPa)', size=12, ha='center')
        pg.ov.texts[-1].set_rotation(90)
    title = cfg.get('title') if cfg.get('title') not in (None, 'NULL') else export
    pg.text(0.05, 0.08, '( EXPID: %s  DESC: %s )' % (exp.expid, exp.expdsc), size=5.0)
    pg.text(4.25, 10.85, grads_text(title), size=10.5, ha='center', weight='bold')
    pg.text(4.25, 10.635, '%s %s (%s)  (%s)' % (exp.expid, season_name, se.count_label(), se.climate), size=8.8, ha='center')
    pg.text(4.25, 7.235, '%s %s (%s)  (%s)' % (cmp_.expid, season_name, sc.count_label(), sc.climate), size=8.8, ha='center')
    pg.text(4.25, 3.85, 'Difference (Top-Middle)' + (' (x 10**%d)' % n if n else ''), size=8.8, ha='center')
    small = 6.4
    pg.text(0.10, 10.50, 'EXP Dates:', size=small, color=BLUE, weight='bold')
    pg.text(0.10, 10.37, 'Beg: ' + yyyymm_label(se.beg), size=small)
    pg.text(0.10, 10.24, 'End: ' + yyyymm_label(se.end), size=small)
    pg.text(0.10, 7.10, 'CMP Dates:', size=small, color=BLUE, weight='bold')
    pg.text(0.10, 6.97, 'Beg: ' + yyyymm_label(sc.beg), size=small)
    pg.text(0.10, 6.84, 'End: ' + yyyymm_label(sc.end), size=small)
    if se.climate != 'Actual' or sc.climate != 'Actual':
        pg.text(0.05, 3.75, 'WARNING:', size=small, color=RED, weight='bold')
        pg.text(0.05, 3.60, 'Actual Dates', size=small)
        pg.text(0.05, 3.45, 'NOT Used!', size=small)
    else:
        pg.text(0.05, 3.75, 'Comparison using:', size=small, color=BLUE, weight='bold')
        pg.text(0.05, 3.60, 'Actual Dates', size=small)
    if dqrel is not None and cintdiff:
        for y, s in ((1.35, 'Plot represents'), (1.20, 'values > %s %%' % gnum(dqrel)), (1.05, 'Relative Difference'), (0.90, '( DQ/QMax )')):
            pg.text(0.05, y, s, size=5.5)
    suffix = ('log%s' % ptop_s) if log else ptop_s
    base = os.path.join(outdir, 'horiz_%s_%s_z%s' % (tag or cmp_.expid, PNAME[export], suffix))
    return pg.save(base + '.' + season_name), dict(n=n, dqrel=dqrel)
