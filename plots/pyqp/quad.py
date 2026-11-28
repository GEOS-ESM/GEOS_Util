"""Variances and covariances of the prognostic fields against a comparison dataset (port of quad/hquad, zquad, hplot,
zplot and lplot).

horiz_<TAG>_<Var_X|Cov_X_Y><p|s>_<LEVEL>.<SEASON>   map at 850, 500, 200 and 20 hPa: experiment, comparison, difference
zonal_<TAG>_<Var_X|Cov_X_Y>_<PTOP>.<SEASON>         zonal-mean cross sections: transient (top row) and stationary (bottom row)
zonal_<TAG>_<Var_X|Cov_X_Y>_vint.<SEASON>           mass-weighted vertical mean against latitude

p (transient) is the seasonal mean of the within-month variance or covariance of the monthly files (Var_X, Cov_X_Y; the
variances are plotted as square roots), s (stationary) the seasonal mean of the product of the departures of the monthly
mean fields from their zonal mean.  KE = 0.5 (Var_U + Var_V).  The configuration is the Var_* and Cov_* part of plot.rc.
"""
import math
import os
import re

import numpy as np

from . import grid
from .gencmp import safe_num
from .genplot import Input, grads_text, seasonal
from .gradsfiles import PlotRC, floats, geosutil_plots, ints
from .iauz import _to_model_grid
from .levels import gnum
from .page import BLUE, RED, Page, rgb01
from .series import Season, yyyymm_label
from .template import _ylevs, seasonal_zonal

DCOLS = [55, 49, 47, 45, 44, 36, 34, 33, 32, 0, 21, 22, 23, 24, 25, 26, 27, 28, 69]
YLEVS = [1000, 700, 500, 300, 200, 100, 70, 50, 30, 20, 10, 7, 5, 3, 2, 1, 0.4, 0.2, 0.1, 0.04, 0.02, 0.01, 0.004, 0.002, 0.001]
LON1 = np.arange(0.0, 360.0, 1.0)
LAT1 = np.arange(-90.0, 90.0001, 1.0)


def _gc(export):
    return 'MOIST' if export == 'Q' else 'DYN'


def registry():
    """(horizontal [(export1, export2, level)], zonal [(export1, export2)]) from the hquad / zquad lines of the scripts"""
    horiz, zonal = [], []
    vars_ = levs = None
    for line in open(os.path.join(geosutil_plots(), 'portrait.script')):
        m = re.match(r"\s*set VARS\s*=\s*`echo ([^`]*)`", line)
        if m:
            vars_ = m.group(1).split()
        m = re.match(r"\s*set LEVS\s*=\s*'([^']*)'", line)
        if m:
            levs = m.group(1).split()
        if 'quad/hquad' in line and vars_ and levs:
            for v in vars_:
                a, _, b = v.partition('_')
                for lev in levs:
                    t = (a, b, float(lev))
                    if t not in horiz:
                        horiz.append(t)
    for line in open(os.path.join(geosutil_plots(), 'landscape.script')):
        m = re.search(r'quad/zquad .*?-EXPORT1\s+(\w+):\w+\s+-EXPORT2\s+(\w+):\w+', line)
        if m and (m.group(1), m.group(2)) not in zonal:
            zonal.append((m.group(1), m.group(2)))
    return horiz, zonal


class Quad:
    """one quantity (Var_X, Var_KE or Cov_X_Y) in one dataset"""

    def __init__(self, src, e1, e2):
        self.src, self.e1, self.e2 = src, e1, e2
        self.ke = e1 == 'KE' and e2 == 'KE'
        if self.ke:
            parts = [('U', 'DYN'), ('V', 'DYN')]
        else:
            parts = [(e1, _gc(e1)), (e2, _gc(e2))]
        self.loc = []
        for ex, gc in parts:
            coll, alias, scale = src.locate(ex, gc)
            self.loc.append((src.series(coll), alias, safe_num(scale)))
        self.same = (not self.ke) and e1 == e2
        if self.ke:
            self.export = 'Var_KE'
        elif self.same:
            self.export = 'Var_' + self.loc[0][1].upper()
        else:
            self.export = 'Cov_%s_%s' % (self.loc[0][1].upper(), self.loc[1][1].upper())
        self.series = self.loc[0][0]
        try:
            coll, alias, scale = src.locate('PS', 'DYN')
            self.ps = Input(src.series(coll), alias, scale)
        except Exception:
            self.ps = None

    # ---- the fields that are averaged over the season
    def inputs_p(self):
        if self.ke:
            return [[Input(s, 'Var_' + a.upper(), sc * sc)] for s, a, sc in self.loc]
        if self.same:
            s, a, sc = self.loc[0]
            return [[Input(s, 'Var_' + a.upper(), sc * sc)]]
        (s1, a1, c1), (s2, a2, c2) = self.loc
        return [[Input(s1, 'Cov_%s_%s' % (a1.upper(), a2.upper()), c1 * c2)]]

    def inputs_s(self):
        if self.ke:
            return [[Input(s, a, sc), Input(s, a, sc)] for s, a, sc in self.loc]
        (s1, a1, c1), (s2, a2, c2) = self.loc
        return [[Input(s1, a1, c1), Input(s2, a2, c2)]]


def _dev_h(a, b):
    return (a - np.nanmean(a, axis=1, keepdims=True)) * (b - np.nanmean(b, axis=1, keepdims=True))


def _dev_z(a, b):
    return (a - np.nanmean(a, axis=2, keepdims=True)) * (b - np.nanmean(b, axis=2, keepdims=True))


def _sqrt(a):
    return np.sqrt(np.where(a >= 0, a, np.nan))


def field_h(q, kind, season, level):
    """seasonal mean map of the quantity at a level: (field, lon, lat)"""
    sets = q.inputs_p() if kind == 'p' else q.inputs_s()
    fn = (lambda a: a) if kind == 'p' else _dev_h
    outs = []
    for ins in sets:
        f, lon, lat = seasonal(ins, fn, season, 1.0, level)
        outs.append(f)
    f = 0.5 * (outs[0] + outs[1]) if q.ke else outs[0]
    if q.same:
        f = _sqrt(f)
    return f, lon, lat


def field_z(q, kind, season):
    """seasonal mean of the zonal mean: (field[lev, lat], lev, lat)"""
    sets = q.inputs_p() if kind == 'p' else q.inputs_s()
    fn = (lambda a: a) if kind == 'p' else _dev_z
    outs = []
    for ins in sets:
        f, lev, lat = seasonal_zonal(ins, fn, season)
        outs.append(f)
    f = 0.5 * (outs[0] + outs[1]) if q.ke else outs[0]
    if q.same:
        f = _sqrt(f)
    return f, lev, lat


def zonal_ps(q, season):
    """zonal mean surface pressure (hPa) of the season, per latitude"""
    if q.ps is None:
        return None
    z, _, lat = seasonal_zonal([q.ps], lambda a: a, season)
    return z[0] / 100.0, lat


def _rc_get(rc, export, what, kind, level=None):
    k = '%s_%s_%s' % (export, what, kind.upper())
    if level is not None:
        v = rc.d.get('%s%d' % (k, level))
        if v is not None:
            return v
    return rc.d.get(k)


def _label_boxes(texts, keep=2):
    """white boxes behind the contour labels; at most `keep` labels per contour value (matplotlib labels every long line)"""
    seen = {}
    for t in texts:
        n = seen.get(t.get_text(), 0)
        if n >= keep:
            t.remove()
            continue
        seen[t.get_text()] = n + 1
        t.set_bbox(dict(fc='white', ec='none', pad=0.4))


def horiz_page(exp, cmp_, tag, odesc, spec, level, kind, season_name, outdir, rgb, rc, begdate=None, enddate=None):
    e1, e2 = spec
    qm, qo = Quad(exp, e1, e2), Quad(cmp_, e1, e2)
    lv = int(level)
    ser_e, ser_c = qm.series, qo.series
    bd, ed = begdate or ser_e.first, enddate or ser_e.last
    se, so = Season(ser_e, season_name, bd, ed), Season(ser_c, season_name, bd, ed)
    exm = qm.export
    T = kind.upper()
    name = _rc_get(rc, exm, 'TITLE', T, lv) or exm
    fact = _rc_get(rc, exm, 'FACT', T, lv)
    fact = safe_num(fact) if fact else 1.0
    ccols = ints(rc.d.get('%s_CCOLS_H' % exm)) or [0, 84, 85]
    clevs = floats(_rc_get(rc, exm, 'CLEVS', T, lv)) or [4, 8]
    dlevs = floats(_rc_get(rc, exm, 'DLEVS', T, lv))
    cint = _rc_get(rc, exm, 'CINT', T, lv)
    cint = float(cint.split()[0]) if cint and cint != 'NULL' else None
    black = rc.d.get('%s_BLACK' % exm) not in (None, 'NULL')
    rgb = type(rgb)(rgb)
    rgb[84], rgb[85] = (204, 204, 204), (137, 137, 137)

    fm, lon_m, lat_m = field_h(qm, kind, se, level)
    fo, lon_o, lat_o = field_h(qo, kind, so, level)
    fm, fo = fm * fact, fo * fact
    LON, LAT = grid.LON025, grid.LAT025
    mod_p = grid.to_plot_grid(fm, lon_m, lat_m)
    valid = grid.to_plot_grid(np.where(np.isfinite(fm), 1.0, np.nan), lon_m, lat_m)
    obs_p = np.where(np.isfinite(valid), grid.to_plot_grid(fo, lon_o, lat_o), np.nan)

    cols = [rgb01(rgb, i) for i in (ccols + [ccols[-1]] * (len(clevs) + 1))[:len(clevs) + 1]]
    pg = Page()

    def draw(key, F):
        ax = pg.map_panel(key, LON, LAT, F, clevs, cols)
        if cint:
            ok = np.isfinite(F)
            if ok.any():
                lo, hi = float(np.nanmin(F)), float(np.nanmax(F))
                lines = [k * cint for k in range(-10, 11) if lo <= k * cint <= hi and (k != 0 or not black)]
                try:
                    cs = ax.contour(LON, LAT, np.ma.masked_invalid(F), levels=lines, colors='k', linewidths=0.8) if len(lines) > 1 else None
                    if cs is None:
                        return
                    _label_boxes(ax.clabel(cs, fontsize=6, fmt='%g', inline=False))
                except Exception:
                    pass
    draw('top', mod_p)
    draw('mid', obs_p)

    # difference on the 1 x 1 degree grid
    mg = grid.to_grid(fm, lon_m, lat_m, LON1, LAT1)
    og = grid.to_grid(fo, lon_o, lat_o, LON1, LAT1)
    mk = grid.to_grid(np.where(np.isfinite(fm), 1.0, np.nan), lon_m, lat_m, LON1, LAT1)
    og = np.where(np.isfinite(mk), og, np.nan)
    okk = np.isfinite(og) & np.isfinite(mg)
    mg, og = np.where(okk, mg, np.nan), np.where(okk, og, np.nan)
    dg = mg - og
    if dlevs is None:
        raise KeyError('no difference levels for %s %s %d' % (exm, T, lv))
    dcols = [rgb01(rgb, i) for i in (DCOLS + [DCOLS[-1]] * (len(dlevs) + 1))[:len(dlevs) + 1]]
    pg.map_panel('bot', LON1, LAT1, dg, dlevs, dcols)
    pg.hbar(dlevs, dcols, snum=0.70)
    avgm, stdm = grid.aave_native(mg, LAT1)
    avgo, stdo = grid.aave_native(og, LAT1)
    avgd, stdd = grid.aave_native(dg, LAT1)

    climate = 'Actual' if (se.beg, se.end) == (so.beg, so.end) else 'Climatology'
    pg.text(4.25, 10.90, exp.expdsc, size=8.2, ha='center')
    pg.text(4.25, 10.60, grads_text('%s  %d-mb %s  %s (%s)' % (exp.expid, lv, name, season_name, se.count_label())), size=8.2, ha='center')
    pg.text(4.25, 7.20, '%s  %s (%s)  (%s)' % (odesc, season_name, so.count_label(), climate), size=8.2, ha='center')
    pg.text(4.25, 3.80, '%d-mb  Difference (Top-Middle)' % lv, size=8.2, ha='center')
    small = 6.2
    for y, s in ((10.0, 'Mean: ' + gnum(avgm)), (9.8, 'Std: ' + gnum(stdm)), (6.6, 'Mean: ' + gnum(avgo)), (6.4, 'Std: ' + gnum(stdo)),
                 (3.2, 'Mean: ' + gnum(avgd)), (3.0, 'Std: ' + gnum(stdd))):
        pg.text(0.52, y, s, size=small, ha='center')
    for y, s in ((10.0, 'Beg: ' + yyyymm_label(se.beg)), (9.8, 'End: ' + yyyymm_label(se.end)), (6.6, 'Beg: ' + yyyymm_label(so.beg)),
                 (6.4, 'End: ' + yyyymm_label(so.end))):
        pg.text(7.10, y, s, size=small)
    base = os.path.join(outdir, 'horiz_%s_%s%s_%d.%s' % (tag, exm, kind, lv, season_name))
    return pg.save(base), dict(mean=avgm, std=stdm)


def _contour_z(ax, lat, lev, F, clevs, cols, cint, labels):
    Fm = np.ma.masked_invalid(F)
    if np.isfinite(F).any() and all(b > a for a, b in zip(clevs, clevs[1:])):
        ax.contourf(lat, lev, Fm, levels=clevs, colors=cols, extend='both')
    if cint and np.isfinite(F).any():
        lo, hi = float(np.nanmin(F)), float(np.nanmax(F))
        k0, k1 = math.ceil(lo / cint), math.floor(hi / cint)
        lines = [k * cint for k in range(k0, k1 + 1) if k != 0]              # 'black cint' keeps the zero line out
        if len(lines) > 1:
            cs = ax.contour(lat, lev, Fm, levels=lines, colors='k', linewidths=0.7)
            if labels:
                try:
                    _label_boxes(ax.clabel(cs, fontsize=6, fmt='%g', inline=False))
                except Exception:
                    pass


def _zpanel(pg, box, lat, lev, F, clevs, cols, cint, ptop, zlog, labels):
    x0, y0, x1, y1 = box
    ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
    keep = (lev <= 1000.0 + 1e-6) & (lev >= ptop * (1 - 1e-6))
    _contour_z(ax, lat, lev[keep], F[keep], clevs, cols, cint, labels)
    ax.set_xlim(-90, 90)
    ax.set_ylim(1000.0, ptop)
    if zlog:
        ax.set_yscale('log')
        ticks = [v for v in YLEVS if ptop <= v <= 1000]
        ax.set_yticks(ticks)
        ax.set_yticklabels(['%g' % v for v in ticks], fontsize=6.5)
        ax.set_ylim(1000.0, ptop)
    else:
        ticks = list(range(int(math.ceil(ptop / 100.0) * 100), 1001, 100))
        ax.set_yticks(ticks)
        ax.set_yticklabels([str(v) for v in ticks], fontsize=6.5)
    ax.minorticks_off()
    ax.set_xticks(range(-90, 91, 30))
    ax.set_xticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=6.5)
    ax.set_ylabel('Pressure (mb)', fontsize=6.5, labelpad=2)
    ax.tick_params(length=2.5, width=0.8, pad=2)
    for s in ax.spines.values():
        s.set_linewidth(0.9)
    return ax


BOXES = {('t', 0): (0.66, 4.45, 3.44, 7.59), ('t', 1): (4.33, 4.45, 7.09, 7.59), ('t', 2): (7.99, 4.45, 10.77, 7.59),
         ('b', 0): (0.66, 0.555, 3.44, 3.68), ('b', 1): (4.33, 0.555, 7.09, 3.68), ('b', 2): (7.99, 0.555, 10.77, 3.68)}


def zonal_page(exp, cmp_, tag, odesc, spec, ptop_arg, season_name, outdir, rgb, rc, begdate=None, enddate=None):
    e1, e2 = spec
    qm, qo = Quad(exp, e1, e2), Quad(cmp_, e1, e2)
    ser_e, ser_c = qm.series, qo.series
    bd, ed = begdate or ser_e.first, enddate or ser_e.last
    se, so = Season(ser_e, season_name, bd, ed), Season(ser_c, season_name, bd, ed)
    exm = qm.export
    g = lambda what, k: rc.d.get('%s_%s_%s' % (exm, what, k))              # noqa: E731
    rgb = type(rgb)(rgb)
    rgb[84], rgb[85] = (204, 204, 204), (137, 137, 137)
    ptop = float(ptop_arg)
    ptopz = rc.d.get('%s_PTOP' % exm)
    ptopz = float(ptopz) if ptopz and ptopz != 'NULL' else ptop
    zlog = ptop != 100
    zl = rc.d.get('%s_ZLOG' % exm)
    if zl and zl != 'NULL':
        zlog = zl.strip().lower() == 'on'
    fact = rc.d.get('%s_FACT_Z' % exm)
    fact = safe_num(fact) if fact else 1.0
    ccols = ints(rc.d.get('%s_CCOLS_Z' % exm)) or [0, 84, 85]
    cbscale = float(rc.d.get('%s_CBSCALE' % exm) or 1.0)
    nolab = exm in ('Cov_OMEGA_T', 'Cov_OMEGA_QV')

    pg = Page(landscape=True)
    rows = {}
    for row, kind in (('t', 'p'), ('b', 's')):
        T = kind.upper()
        fm, lev_m, lat_m = field_z(qm, kind, se)
        fo, lev_o, lat_o = field_z(qo, kind, so)
        fo_m = _to_model_grid(fo, lev_o, lat_o, lev_m, lat_m)
        fm, fo = fm * fact, fo * fact
        fo_m = fo_m * fact
        clevs = floats(g('CLEVS', T))
        dlevs = floats(g('DLEVS', T))
        cint, dint = g('CINT', T), g('DINT', T)
        cint = float(cint.split()[0]) if cint and cint != 'NULL' else None
        dint = float(dint.split()[0]) if dint and dint != 'NULL' else None
        cols = [rgb01(rgb, i) for i in (ccols + [ccols[-1]] * (len(clevs) + 1))[:len(clevs) + 1]]
        dcols = [rgb01(rgb, i) for i in (DCOLS + [DCOLS[-1]] * (len(dlevs) + 1))[:len(dlevs) + 1]]
        _zpanel(pg, BOXES[(row, 0)], lat_m, lev_m, fm, clevs, cols, cint, ptopz, zlog, not nolab)
        _zpanel(pg, BOXES[(row, 1)], lat_m, lev_m, fo_m, clevs, cols, cint, ptopz, zlog, not nolab)
        _zpanel(pg, BOXES[(row, 2)], lat_m, lev_m, fm - fo_m, dlevs, dcols, dint, ptopz, zlog, False)
        pg.hbar(dlevs, dcols, xmid=9.33, ymid=4.11 if row == 't' else 0.17, snum=0.5, xwid=0.165, height=0.11)
        rows[row] = kind
    names = rc.d.get('%s_TITLE_S' % exm) or exm
    namep = rc.d.get('%s_TITLE_P' % exm) or exm
    climate = 'Actual' if (se.beg, se.end) == (so.beg, so.end) else 'Climatology'
    pg.text(5.4, 8.30, '%s %s (%s)' % (exp.expdsc, season_name, se.count_label()), size=11, ha='center', weight="bold")
    pg.text(5.4, 8.05, 'vs. %s %s (%s) %s' % (odesc, season_name, so.count_label(), climate), size=8.5, ha='center', weight="bold")
    for y, nm in ((7.70, namep), (3.80, names)):
        pg.text(1.95, y, grads_text('%s %s' % (exp.expid, nm)), size=8.5, ha='center')
        pg.text(5.75, y, odesc, size=8.5, ha='center')
        pg.text(9.25, y, 'Difference (Left-Middle)', size=8.5, ha='center')
    pg.text(0.85, 8.25, 'Mod Beg: ' + yyyymm_label(se.beg), size=6.4)
    pg.text(0.85, 8.10, 'Mod End: ' + yyyymm_label(se.end), size=6.4)
    pg.text(10.15, 8.25, 'Obs Beg: ' + yyyymm_label(so.beg), size=6.4, ha='right')
    pg.text(10.15, 8.10, 'Obs End: ' + yyyymm_label(so.end), size=6.4, ha='right')
    base = os.path.join(outdir, 'zonal_%s_%s_%s.%s' % (tag, exm, ptop_arg, season_name))
    return pg.save(base), {}


def vint(lev, ps, q):
    """mass-weighted mean of q(lev) between the surface pressure ps and 0.1 hPa (GrADS vint(ps, q, 0.1) / vint(ps, 1, 0.1))"""
    order = np.argsort(-lev)
    p, v = lev[order], q[order]
    ok = np.isfinite(v) & (p < ps) & (p >= 0.1)
    if ok.sum() < 2 or not np.isfinite(ps):
        return np.nan
    p, v = p[ok], v[ok]
    pp = np.concatenate([[ps], p, [0.1]])
    vv = np.concatenate([[v[0]], v, [v[-1]]])
    num = np.sum(0.5 * (vv[:-1] + vv[1:]) * (pp[:-1] - pp[1:]))
    return float(num / (ps - 0.1))


def vint_page(exp, cmp_, tag, odesc, spec, season_name, outdir, rgb, rc, begdate=None, enddate=None):
    e1, e2 = spec
    qm, qo = Quad(exp, e1, e2), Quad(cmp_, e1, e2)
    ser_e, ser_c = qm.series, qo.series
    bd, ed = begdate or ser_e.first, enddate or ser_e.last
    se, so = Season(ser_e, season_name, bd, ed), Season(ser_c, season_name, bd, ed)
    exm = qm.export
    g = lambda what, k: rc.d.get('%s_%s_%s' % (exm, what, k))              # noqa: E731
    fact = rc.d.get('%s_FACT_Z' % exm)
    fact = safe_num(fact) if fact else 1.0
    yfmt = rc.d.get('%s_YFMT' % exm)
    pg = Page(landscape=True)
    boxes = [(1.40, 2.03, 5.64, 6.98), (6.40, 2.03, 10.64, 6.98)]
    for box, kind in zip(boxes, ('p', 's')):
        T = kind.upper()
        lo, hi = (float(x) for x in g('CMIN', T).split()[:1] + g('CMAX', T).split()[:1])
        curves = {}
        for key, q, sea in (('mod', qm, se), ('obs', qo, so)):
            f, lev, lat = field_z(q, kind, sea)
            psz = zonal_ps(q, sea)
            if psz is None:
                ps = np.full(len(lat), 1000.0)
            else:
                ps = np.interp(lat, psz[1], psz[0])
            curves[key] = (lat, np.array([vint(lev, ps[j], f[:, j] * fact) for j in range(len(lat))]))
        x0, y0, x1, y1 = box
        ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
        if lo * hi < 0:
            ax.axhline(0.0, color='red', lw=0.6)
        ax.plot(*curves['obs'], color='k', lw=2.4)
        ax.plot(*curves['mod'], color='k', lw=0.9)
        ax.set_xlim(-90, 90)
        ax.set_ylim(lo, hi)
        ax.set_xticks(range(-90, 91, 30))
        ax.set_xticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=9)
        ax.tick_params(length=3, width=0.8, labelsize=9)
        if yfmt and yfmt != 'NULL':
            from matplotlib.ticker import FormatStrFormatter
            ax.yaxis.set_major_formatter(FormatStrFormatter(yfmt))
        for s in ax.spines.values():
            s.set_linewidth(0.9)
    names = rc.d.get('%s_TITLE_S' % exm) or exm
    namep = rc.d.get('%s_TITLE_P' % exm) or exm
    pg.text(6.0, 8.0, 'Experiment:  ' + exp.expid, size=10.5, ha='center')
    pg.text(6.0, 7.7, exp.expdsc, size=10.5, ha='center')
    pg.text(3.55, 7.2, grads_text('%s  %s' % (namep, season_name)), size=10.5, ha='center')
    pg.text(8.55, 7.2, grads_text('%s  %s' % (names, season_name)), size=10.5, ha='center')
    pg.text(1.85, 1.25, 'Mod Beg: ' + yyyymm_label(se.beg), size=6.4)
    pg.text(1.85, 1.10, 'Mod End: ' + yyyymm_label(se.end), size=6.4)
    pg.text(10.15, 1.25, 'Obs Beg: ' + yyyymm_label(so.beg), size=6.4, ha='right')
    pg.text(10.15, 1.10, 'Obs End: ' + yyyymm_label(so.end), size=6.4, ha='right')
    pg.ov.add_patch(__import__('matplotlib').patches.Rectangle((5.0, 0.61), 2.0, 0.80, fc='none', ec='k', lw=0.8))
    pg.ov.plot([5.2, 5.75], [1.15, 1.15], color='k', lw=2.4)
    pg.ov.plot([5.2, 5.75], [0.88, 0.88], color='k', lw=0.9)
    pg.text(5.9, 1.15, '%s (%s)' % (tag, so.count_label()), size=5)
    pg.text(5.9, 0.88, '%s (%s)' % (exp.expid, se.count_label()), size=5)
    base = os.path.join(outdir, 'zonal_%s_%s_vint.%s' % (tag, exm, season_name))
    return pg.save(base), {}
