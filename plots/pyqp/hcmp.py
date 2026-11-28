"""Prognostic horizontal comparisons  horiz_<TAG>_<pname>_<LEVEL>.<SEASON>  (port of hcmp/hcmp2 + hplt).

The plot configuration (titles, factors, contour values and intervals of every field and level) is read from hplt itself
with gsrun, so that it is the one of the GrADS script.  Fields: SLP U V T Q RH2 OMEGA W ZLE HE O3 QLTOT QITOT DIVG VORT EPV
(CHI and PSI need the velocity-potential / stream-function solver and are not made).
"""
import math
import os
import re

import numpy as np

from . import grid
from .gencmp import safe_num
from .genplot import Input, grads_text, seasonal
from .gradsfiles import PlotRC, floats, geosutil_plots, ints
from .gsrun import run_region
from .levels import diff_levels, gnum, shades_diff, shades_field
from .page import BLUE, RED, Page, rgb01
from .series import Season, yyyymm_label

PNAME = dict(SLP='slp', U='uwnd', V='vwnd', T='tmpu', Q='sphu', RH2='rh', OMEGA='omega', W='wwnd', DIVG='divg', EPV='epv',
             VORT='vort', ZLE='hght', HE='hghte', CHI='chi', PSI='psi', O3='o3', QLTOT='ql', QITOT='qi')
SHADED = ('OMEGA', 'W', 'EPV', 'DIVG', 'VORT')
LINES = ('SLP', 'U', 'V', 'HE', 'CHI', 'PSI')
SUPPORTED = [k for k in PNAME if k not in ('CHI', 'PSI')]


def registry():
    """[(export, gc, level token)] from the hcmp2 lines of portrait.script"""
    out = []
    exports = levs = gcs = None
    for line in open(os.path.join(geosutil_plots(), 'portrait.script')):
        m = re.match(r"\s*set EXPORTS\s*=\s*`echo ([^`]*)`", line)
        if m:
            exports = m.group(1).split()
        m = re.match(r"\s*set LEVS\s*=\s*'([^']*)'", line)
        if m:
            levs = m.group(1).split()
        m = re.match(r"\s*set GCS\s*=\s*`echo ([^`]*)`", line)
        if m:
            gcs = m.group(1).split()
        m = re.search(r'hcmp/hcmp2 (\S+) (\S+) (\S+)', line)
        if not m:
            continue
        a, b, c = m.groups()
        if a.startswith('$'):
            for k, ex in enumerate(exports or []):
                gc = (gcs[k] if gcs and a == '$EXPORT' and b == '$GC' else b)
                for lv in (levs or []):
                    out.append((ex, gc, lv))
        else:
            out.append((a, b, c))
    seen, res = set(), []
    for e in out:
        if e not in seen and not e[2].startswith('$'):
            seen.add(e)
            res.append(e)
    return res


def config(mname, level_token, difftype, rc):
    """the variables of the plot configuration of hplt"""
    path = os.path.join(geosutil_plots(), 'hcmp', 'hplt')
    return run_region(path, r"^if\( mname = 'SLP'", r"^'c'", dict(mname=mname, level=level_token, DIFFTYPE=difftype, std_dev='false', blak=0), rc)


def _num_or(v, default):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _getint(x):
    return int(x)               # truncation toward zero, as GrADS


def _lines_levels(lo, hi, cint):
    if not cint or not np.isfinite(lo) or not np.isfinite(hi):
        return []
    k0, k1 = math.ceil(lo / cint), math.floor(hi / cint)
    return [k * cint for k in range(k0, k1 + 1)]


GCMAP = {'SLP': 'DYN', 'U': 'DYN', 'V': 'DYN', 'T': 'DYN', 'ZLE': 'DYN', 'HE': 'DYN', 'OMEGA': 'DYN', 'W': 'DYN', 'DIVG': 'DYN',
         'VORT': 'DYN', 'EPV': 'DYN', 'Q': 'MOIST', 'RH2': 'MOIST', 'O3': 'CHEMISTRY', 'QLTOT': 'AGCM', 'QITOT': 'AGCM'}


def hcmp_page(exp, cmp_, kind, export, level_token, season_name, outdir, rgb, rc, begdate=None, enddate=None, cintdiff=True, tag=None):
    level = float(level_token)
    if export == 'SLP' and level != 1000:
        return None
    rgb = type(rgb)(rgb)                      # hplt makes the colours 84 and 85 light greys
    rgb[84], rgb[85] = (204, 204, 204), (137, 137, 137)
    gc = GCMAP[export]
    ex_name = 'ZLE' if export == 'HE' else export
    coll_e = exp.locate(ex_name, gc)
    coll_c = cmp_.locate(ex_name, gc)
    ser_e, ser_c = exp.series(coll_e[0]), cmp_.series(coll_c[0])
    bd, ed = begdate or ser_e.first, enddate or ser_e.last
    se, sc = Season(ser_e, season_name, bd, ed), Season(ser_c, season_name, bd, ed)

    difftype = 'D' if kind == 'A' else 'A'
    cfg = config(export, level_token, difftype, rc)
    fact_h = 1.0 if export != 'Q' or level >= 400 else 1000.0              # hcmp2: Q above 400 hPa in mg/kg ... applied to both
    fact_p = safe_num(cfg.get('fact')) if cfg.get('fact') not in (None, 'NULL') else 1.0

    def field(src, coll, sea):
        ins = [Input(src.series(coll[0]), coll[1], coll[2])]
        q, lon, lat = seasonal(ins, lambda a: a, sea, fact_h, level if export != 'SLP' else 0)
        if export == 'HE':
            q = q - np.nanmean(q, axis=1, keepdims=True)
        return q * fact_p, lon, lat

    qm, lon_e, lat_e = field(exp, coll_e, se)
    qo, lon_c, lat_c = field(cmp_, coll_c, sc)

    title = cfg.get('title')
    if title in (None, 'NULL'):
        title = export
    cint = cfg.get('cint')
    cint = None if cint in (None, 'NULL') else float(cint)
    cvals, ccols = cfg.get('cvals'), cfg.get('ccols')
    clab = str(cfg.get('clab', 'on')).lower() != 'off'
    dlevs_s, dcols_s = cfg.get('dlevs'), cfg.get('dcols')
    dpct = _num_or(cfg.get('dpct'), 0.1)
    cbscale = _num_or(cfg.get('cbscale'), 0.8)

    # plot grids: the experiment on the 0.25 degree grid, the comparison (and the difference) on the 0.625 x 0.5 grid
    LON, LAT = grid.LON025, grid.LAT025
    qm_p = grid.to_plot_grid(qm, lon_e, lat_e)
    maskm = grid.to_grid(np.where(np.isfinite(qm), 1.0, np.nan), lon_e, lat_e, grid.LON0625, grid.LAT05)
    qo_g = grid.to_grid(qo, lon_c, lat_c, grid.LON0625, grid.LAT05)
    qo_g = np.where(np.isfinite(maskm), qo_g, np.nan)
    qm_g = grid.to_grid(qm, lon_e, lat_e, grid.LON0625, grid.LAT05)
    obsg = np.where(np.isfinite(maskm), qo_g, np.nan)

    qmin = float(np.nanmin(qm))
    qmax = float(np.nanmax(qm))
    aq = max(abs(qmin), abs(qmax))
    omin, omax = float(np.nanmin(qo_g)), float(np.nanmax(qo_g))

    scale = 1.0
    count = 0
    pg = Page()
    from matplotlib.collections import LineCollection
    from .page import PANEL, coast_segments

    def draw(key, F, Fl, lon_, lat_, levs, cols, lines=None):
        if len(levs) > 1 and not all(b > a for a, b in zip(levs, levs[1:])):
            F = np.full_like(F, np.nan)              # a constant field has no contour levels
            levs = [0.0, 1.0]
            cols = cols[:3] if len(cols) >= 3 else cols + cols
        ax = pg.map_panel(key, lon_, lat_, F, levs, cols)
        if lines:
            cs = ax.contour(lon_, lat_, np.ma.masked_invalid(Fl), levels=lines, colors='k', linewidths=0.8)
            if clab:
                try:
                    ax.clabel(cs, fontsize=6, fmt='%g', inline=True)
                except Exception:
                    pass
        return ax

    vlevs = vcols = None
    if export in SHADED:
        mean_, std_ = grid.aave(qm_p)
        c = std_ / 3.0
        count = 0
        fct = 1
        while c < 1 and count < 10:
            count += 1
            fct *= 10
            c *= 10
        scale = 10.0 ** count
        cint_s = _getint(c + 0.5)
        vlevs, vidx, _ = shades_diff(cint_s)
        vcols = [rgb01(rgb, i) for i in vidx]
        F1, F2 = qm_p * scale, None
        draw('top', F1, F1, LON, LAT, vlevs, vcols)
        F2 = qo_g * scale
        draw('mid', F2, F2, grid.LON0625, grid.LAT05, vlevs, vcols)
    elif export in ('Q', 'ZLE'):
        if export == 'Q':
            c = (qmax - qmin) / 19.0
            c = _getint(c * 100) / 100.0
        else:
            mean_, std_ = grid.aave_native(qm, lat_e)
            c = std_ / 3.0
        count = 0
        while c < 1 and count < 10:
            count += 1
            c *= 10
        scale = 10.0 ** count
        cint_s = _getint(c + 0.5)
        vlevs, vidx, _ = shades_field(qmin * scale, qmax * scale, float(cint_s))
        vcols = [rgb01(rgb, i) for i in vidx]
        draw('top', qm_p * scale, qm_p * scale, LON, LAT, vlevs, vcols)
        draw('mid', qo_g * scale, qo_g * scale, grid.LON0625, grid.LAT05, vlevs, vcols)
    elif export == 'T':
        c = (qmax - qmin) / 19.0
        c = _getint(c * 100) / 100.0
        vlevs, vidx, _ = shades_field(qmin, qmax, c if c else None)
        vcols = [rgb01(rgb, i) for i in vidx]
        draw('top', qm_p, qm_p, LON, LAT, vlevs, vcols)
        draw('mid', qo_g, qo_g, grid.LON0625, grid.LAT05, vlevs, vcols)
    elif export in ('QLTOT', 'QITOT'):
        vlevs, vidx, _ = shades_field(0.0, qmax, cint)
        vcols = [rgb01(rgb, i) for i in vidx]
        draw('top', qm_p, qm_p, LON, LAT, vlevs, vcols)
        draw('mid', qo_g, qo_g, grid.LON0625, grid.LAT05, vlevs, vcols)
    else:
        if cvals in (None, 'NULL') or ccols in (None, 'NULL'):
            return None                      # the script has no contour values for this field and level
        levs = floats(cvals)
        cidx = ints(ccols)
        cidx = (cidx + [cidx[-1]] * (len(levs) + 1))[:len(levs) + 1]
        cols = [rgb01(rgb, i) for i in cidx]
        lines_t = _lines_levels(qmin, qmax, cint) if export in LINES else None
        lines_o = _lines_levels(omin, omax, cint) if export in LINES else None
        draw('top', qm_p, qm_p, LON, LAT, levs, cols, lines_t)
        draw('mid', qo_g, qo_g, grid.LON0625, grid.LAT05, levs, cols, lines_o)
        if export not in LINES:
            vlevs, vcols = levs, cols

    # difference
    delg = (qm_g - obsg) * scale
    ok = np.isfinite(obsg)
    dmin, dmax = grid.minmax(np.where(ok, delg, np.nan))
    wlat = np.cos(np.deg2rad(grid.LAT05))[:, None] * np.ones((1, len(grid.LON0625)))

    def aave_g(a):
        m = np.isfinite(a)
        if not m.any():
            return float('nan'), float('nan')
        w = wlat[m]
        mean = (a[m] * w).sum() / w.sum()
        return float(mean), float(np.sqrt(max((a[m] ** 2 * w).sum() / w.sum() - mean * mean, 0.0)))

    avgmod, stdmod = aave_g(np.where(ok, qm_g, np.nan))
    avgobs, stdobs = aave_g(np.where(ok, obsg, np.nan))
    nfact = 0
    dqrel = None
    avgdif0, stddif0 = aave_g(np.where(ok, delg, np.nan))
    use_cint = cintdiff or export in ('O3', 'W', 'EPV', 'DIVG', 'VORT') or export in ('QLTOT', 'QITOT')
    if not use_cint:
        dlevs = floats(dlevs_s)
        dcols_idx = ints(dcols_s)
        dcols_idx = (dcols_idx + [dcols_idx[-1]] * (len(dlevs) + 1))[:len(dlevs) + 1]
        Dp = delg
    else:
        aqmodmax = aq
        dqmax = stddif0 / 3.0
        dqrel = dqmax / aqmodmax * 100 if aqmodmax else 0.0
        dqrel = _getint(dqrel * 100) / 100.0
        if dqrel < dpct:
            dqrel = dpct
        dqmax = dqrel * aqmodmax / 100.0
        n = math.log10(dqmax) if dqmax > 0 else 0
        if n < 0:
            n = n - 2
        n = _getint(n)
        if n > 0:
            n = 0 if n <= 2 else n + 2
        cint_d = dqmax / 10.0 ** n
        Dp = delg / 10.0 ** n
        if dmin * dmax < 0:
            dlevs, dcols_idx, _ = shades_diff(cint_d)
        else:
            dlevs, dcols_idx, _ = shades_field(float(np.nanmin(Dp)), float(np.nanmax(Dp)), cint_d)
        nfact = n
        cbscale = 0.55
    avgdif, stddif = aave_g(np.where(ok, Dp, np.nan))
    dcols = [rgb01(rgb, i) for i in dcols_idx]
    pg.map_panel('bot', grid.LON0625, grid.LAT05, Dp, dlevs, dcols)
    pg.hbar(dlevs, dcols, snum=cbscale)
    if vlevs is not None:
        pg.vbar(vlevs, vcols, ymid=5.7, scaley=0.9, snum=0.8)

    pg.text(0.05, 0.08, '( EXPID: %s  DESC: %s )' % (exp.expid, exp.expdsc), size=5.0)
    pg.text(4.25, 10.85, grads_text('%s-mb %s' % (level_token, title)), size=11, ha='center', weight='bold')
    pg.text(4.25, 10.62, '%s  %s ( %s , %s )' % (exp.expid, season_name, se.climate, se.count_label()), size=8.5, ha='center')
    pg.text(4.25, 7.22, '%s  %s ( %s , %s )' % (cmp_.expid, season_name, sc.climate, sc.count_label()), size=8.5, ha='center')
    pg.text(4.25, 3.80, '%s-mb  Difference (Top-Middle)%s' % (level_token, ' (x 10**%d)' % nfact if nfact else ''), size=8.8, ha='center')
    small = 6.8
    pg.text(0.05, 10.30, 'EXP Dates:', size=small, color=BLUE, weight='bold')
    pg.text(0.05, 10.17, 'Beg: ' + yyyymm_label(se.beg), size=small)
    pg.text(0.05, 10.04, 'End: ' + yyyymm_label(se.end), size=small)
    for y, s in ((9.70, 'Max: ' + gnum(qmax)), (9.55, 'Min: ' + gnum(qmin)), (9.25, 'Mean: ' + gnum(avgmod)), (9.10, 'Std: ' + gnum(stdmod))):
        pg.text(0.05, y, s, size=small)
    pg.text(0.05, 6.98, 'CMP Dates:', size=small, color=BLUE, weight='bold')
    pg.text(0.05, 6.85, 'Beg: ' + yyyymm_label(sc.beg), size=small)
    pg.text(0.05, 6.70, 'End: ' + yyyymm_label(sc.end), size=small)
    for y, s in ((6.45, 'Max: ' + gnum(omax)), (6.30, 'Min: ' + gnum(omin)), (6.00, 'Mean: ' + gnum(avgobs)), (5.85, 'Std: ' + gnum(stdobs))):
        pg.text(0.05, y, s, size=small)
    if se.climate != 'Actual' or sc.climate != 'Actual':
        pg.text(0.05, 3.50, 'WARNING:', size=small, color=RED, weight='bold')
        pg.text(0.05, 3.35, 'Actual Dates', size=small)
        pg.text(0.05, 3.20, 'NOT Used!', size=small)
    else:
        pg.text(0.05, 3.50, 'Comparison using:', size=small, color=BLUE, weight='bold')
        pg.text(0.05, 3.35, 'Actual Dates', size=small)
    for y, s in ((2.90, 'Max: ' + gnum(dmax)), (2.75, 'Min: ' + gnum(dmin)), (2.45, 'Mean: ' + gnum(avgdif)), (2.30, 'Std: ' + gnum(stddif))):
        pg.text(0.05, y, s, size=small)
    if use_cint and dqrel is not None:
        for y, s in ((1.77, 'Plot represents'), (1.62, 'values > %s %%' % gnum(dqrel)), (1.47, 'Relative Difference'), (1.32, '( DQ/QMax )')):
            pg.text(0.05, y, s, size=5.5)
    base = os.path.join(outdir, 'horiz_%s_%s_%s.%s' % (tag or cmp_.expid, PNAME[export], level_token, season_name))
    return pg.save(base[:-len('.' + season_name)] + '.' + season_name), dict(mean=avgmod, std=stdmod, max=qmax, min=qmin)
