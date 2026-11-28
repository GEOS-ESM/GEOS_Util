"""Zonal cross sections of the comparison pages hdiag_<STAT_><CMP>_<EXPORT>.<GC>_z / _zlog<PTOP>.<SEASON>
(port of gencmpz.gs + genpltz.gs): top experiment, middle comparison, bottom difference, with the scaling rules of
GrADS (including the rc levels that replace the shading levels after the field was scaled)."""
import math
import os

import numpy as np

from .gencmp import PREFIX, safe_num
from .genplot import Input, grads_text
from .gradsfiles import PlotRC, floats, geosutil_plots, ints
from .levels import FIELD_CCOLS, DIFF_CCOLS, gnum, shades_diff, shades_field
from .page import BLUE, PANEL, RED, Page, rgb01
from .series import Season, yyyymm_label
from .template import _ylevs, seasonal_zonal

STAT_FN = {'': lambda x: x, 'BIAS': lambda x: x * x, 'STD': lambda x, v: v, 'RMS': lambda x, v: x * x + v}
_RC = {}


def _rc():
    if 'rc' not in _RC:
        _RC['rc'] = PlotRC(os.path.join(geosutil_plots(), 'grads_util', 'plot.rc'))
    return _RC['rc']


def _zonal(src, export, gc, stat, season_name, bd, ed):
    coll, alias, scale = src.locate(export, gc)
    ser = src.series(coll)
    se = Season(ser, season_name, bd or ser.first, ed or ser.last)
    ins = [Input(ser, alias, scale)]
    if stat in ('STD', 'RMS'):
        ins.append(Input(ser, 'Var_' + alias, '1'))
    z, lev, lat = seasonal_zonal(ins, STAT_FN[stat], se)
    if stat:
        z = np.sqrt(np.where(z < 0, 0, z))
    return z, lev, lat, se, alias


def _to_model_grid(z, lev, lat, lev_m, lat_m):
    """linear in latitude, linear in log pressure; NaN outside"""
    a = np.full((len(lev), len(lat_m)), np.nan)
    for k in range(len(lev)):
        ok = np.isfinite(z[k])
        if ok.sum() > 1:
            a[k] = np.interp(lat_m, lat[ok], z[k][ok], left=np.nan, right=np.nan)
    out = np.full((len(lev_m), len(lat_m)), np.nan)
    order = np.argsort(np.log(lev))
    ll = np.log(lev)[order]
    for j in range(len(lat_m)):
        col = a[order, j]
        ok = np.isfinite(col)
        if ok.sum() > 1:
            out[:, j] = np.interp(np.log(lev_m), ll[ok], col[ok], left=np.nan, right=np.nan)
    return out


def _scale_exp(q):
    n = math.log10(q) if q > 0 else 0
    if n < 0:
        n = n - 2
    n = int(n)
    if n > 0:
        n = 0 if n <= 2 else n + 2
    return n


def _lookup(prfx, rc_name, gc, attrs):
    rc = _rc()
    for a in attrs:
        v = rc.get('%s%s_%s_%s' % (prfx, rc_name, gc, a))
        if v is not None:
            return v
    return None


def zonal_page(exp, cmp_, export, gc, stat, season_name, ptop, zlog, outdir, rgb, begdate=None, enddate=None, cintdiff=True,
               levtype='DLEVS', alias_for_rc=None):
    prfx = PREFIX[stat]
    zm, lev_m, lat_m, se, alias = _zonal(exp, export, gc, stat, season_name, begdate, enddate)
    zo, lev_o, lat_o, sc, _ = _zonal(cmp_, export, gc, stat, season_name, begdate or se.beg, enddate or se.end)
    zo_on_m = _to_model_grid(zo, lev_o, lat_o, lev_m, lat_m)

    rc_name = export
    if alias and _lookup(prfx, export, gc, ['TITLE']) is None and _lookup(prfx, export, gc, ['FACTOR']) is None:
        rc_name = alias
    title = _lookup(prfx, rc_name, gc, ['TITLE']) or '%s: %s' % (alias, alias)
    fact = _lookup(prfx, rc_name, gc, ['FACTOR'])
    fact = safe_num(fact) if fact else 1.0
    ccols_s = _lookup(prfx, rc_name, gc, ['Z_CCOLS', 'CCOLS'])
    dcols_s = _lookup(prfx, rc_name, gc, ['Z_DCOLS', 'DCOLS'])
    dpct = _lookup(prfx, rc_name, gc, ['Z_DPCT', 'DPCT'])
    dpct = float(dpct) if dpct else 0.5
    if zlog == 'ON' and ptop < 10:
        clevs_s = _lookup(prfx, rc_name, gc, ['ZLOG_CLEVS', 'Z_CLEVS', 'CLEVS'])
    else:
        clevs_s = _lookup(prfx, rc_name, gc, ['Z_CLEVS', 'CLEVS'])
    dlevs_s = _lookup(prfx, rc_name, gc, ['Z_' + levtype, levtype])

    keep = (lev_m <= 1000.0 + 1e-6) & (lev_m >= ptop * (1 - 1e-6))
    lev = lev_m[keep]
    M = zm[keep] * fact
    O = zo_on_m[keep] * fact
    D = M - O
    qmin, qmax_ = np.nanmin(M), np.nanmax(M)
    qmax = max(abs(qmin), abs(qmax_))

    qn = 0
    if ccols_s is None:
        qn = _scale_exp(qmax)
        sc_ = 10.0 ** (-qn)
        Ms, Os = M * sc_, O * sc_
        levs, cols_idx, _ = shades_field(float(np.nanmin(Ms)), float(np.nanmax(Ms)))
        if clevs_s is not None:
            levs = floats(clevs_s)
            cols_idx = (cols_idx + [cols_idx[-1]] * (len(levs) + 1))[:len(levs) + 1]
    else:
        Ms, Os = M, O
        levs = floats(clevs_s)
        cols_idx = ints(ccols_s)
        cols_idx = (cols_idx + [cols_idx[-1]] * (len(levs) + 1))[:len(levs) + 1]
    levs_use, cols_use = list(levs), list(cols_idx)
    keep_l = [0]
    for i in range(1, len(levs_use)):
        if levs_use[i] > levs_use[keep_l[-1]]:
            keep_l.append(i)
    if len(keep_l) != len(levs_use):
        cols_use = [cols_use[0]] + [cols_use[i + 1] for i in keep_l]
        levs_use = [levs_use[i] for i in keep_l]
    top_cols = [rgb01(rgb, i) for i in cols_use]

    # difference panel
    dn, dqrel = 0, None
    if dcols_s is None or cintdiff:
        dq = max(abs(np.nanmin(D)), abs(np.nanmax(D)))
        dqrel = dq / qmax * 100 * 100 if qmax else 0.0
        dqrel = int(dqrel) / 100.0
        if dqrel < dpct:
            dqrel = dpct
        dqmax = dqrel * qmax / 100.0
        dn = _scale_exp(dqmax)
        dm = abs(dn)
        cint = 0.1 * dqmax / 10.0 ** dm if dn > 0 else 0.1 * dqmax * 10.0 ** dm
        Ds = D / 10.0 ** dm if dn > 0 else D * 10.0 ** dm
        dlevs, dcols_idx, _ = shades_diff(cint)
    else:
        dlevs = floats(dlevs_s)
        dcols_idx = ints(dcols_s)
        dcols_idx = (dcols_idx + [dcols_idx[-1]] * (len(dlevs) + 1))[:len(dlevs) + 1]
        Ds = D
        cint = None
    dcols = [rgb01(rgb, i) for i in dcols_idx]

    pg = Page()
    use_log = zlog == 'ON'
    ylev_ticks = _ylevs(ptop)

    def panel(key, F, levs_, cols_, lines=None):
        x0, y0, x1, y1 = PANEL[key]
        ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
        Fm = np.ma.masked_invalid(F)
        if np.isfinite(F).any() and all(b > a for a, b in zip(levs_, levs_[1:])):
            ax.contourf(lat_m, lev, Fm, levels=levs_, colors=cols_, extend='both')
            ax.contour(lat_m, lev, Fm, levels=lines if lines is not None else levs_, colors='k', linewidths=0.7)
        ax.set_xlim(-90, 90)
        if use_log:
            ax.set_yscale('log')
            ax.set_yticks(ylev_ticks)
            ax.set_yticklabels(['%g' % v for v in ylev_ticks], fontsize=6)
            ax.set_ylim(1000.0, ptop)
        else:
            ax.set_ylim(1000.0, ptop)
            ticks = [v for v in range(100, 1001, 100) if v >= ptop]
            ax.set_yticks(ticks)
            ax.set_yticklabels([str(v) for v in ticks], fontsize=6)
        ax.minorticks_off()
        ax.set_xticks(range(-90, 91, 30))
        ax.set_xticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=6)
        ax.tick_params(length=2.5, width=0.8, pad=2)
        for s in ax.spines.values():
            s.set_linewidth(0.9)
        return ax

    panel('top', Ms, levs_use, top_cols)
    panel('mid', Os, levs_use, top_cols)
    panel('bot', Ds, dlevs, dcols, lines=[-cint, cint] if cint is not None else dlevs)
    pg.vbar(levs_use, top_cols, ymid=5.7, scaley=1.0)
    pg.hbar(dlevs, dcols)
    for y in (9.1, 5.7, 2.3):
        pg.text(0.80, y, 'Pressure (mb)', size=12, ha='center')
        pg.ov.texts[-1].set_rotation(90)

    pg.text(0.05, 0.08, '( EXPID: %s  DESC: %s )' % (exp.expid, exp.expdsc), size=5.0)
    pg.text(4.25, 10.85, grads_text(title), size=10.5, ha='center', weight='bold')
    qtxt = '(x 10**%d)' % qn if qn != 0 else ''
    pg.text(4.25, 10.64, ('%s %s (%s)  (%s) %s' % (exp.expid, season_name, se.count_label(), se.climate, qtxt)).strip(), size=8.8, ha='center')
    pg.text(4.25, 7.24, '%s %s (%s) (%s)' % (cmp_.expid, season_name, sc.count_label(), sc.climate), size=8.8, ha='center')
    pg.text(4.25, 3.80, 'Difference (Top-Middle)' + (' (x 10**%d)' % dn if dn != 0 else ''), size=8.8, ha='center')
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
    if cintdiff and dqrel is not None:
        for y, s in ((1.35, 'Plot represents'), (1.20, 'values > %s %%' % gnum(dqrel)), (1.05, 'Relative Difference'), (0.90, '( DQ/QMax )')):
            pg.text(0.05, y, s, size=5.5)
    name = 'hdiag_%s%s_%s.%s_%s.%s' % (prfx, cmp_.expid, export, gc, 'z' if zlog == 'OFF' else 'zlog%g' % ptop, season_name)
    base = os.path.join(outdir, name[:-len('.' + season_name)])
    return pg.save(base + '.' + season_name), dict(qn=qn, dn=dn, dqrel=dqrel)
