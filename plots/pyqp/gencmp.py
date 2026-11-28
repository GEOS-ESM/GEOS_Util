"""Map comparison pages hdiag_<STAT_><CMP>_<EXPORT>.<GC>_<LEVEL>.<SEASON>  (port of gencmp.gs + genplt.gs)

top: experiment, middle: comparison, bottom: difference (Top-Middle); STAT is '' (the mean), STD_, RMS_ or BIAS_.
"""
import os
import re

import numpy as np

from . import grid
from .gradsfiles import HistoryRC, floats, ints
from .levels import diff_levels, field_scale_exponent, gnum, shades_diff, shades_field
from .series import MonthlySeries, Season, seasonal_mean, yyyymm_label
from .page import BLUE, RED, Page, rgb01

PREFIX = {'': '', 'STD': 'STD_', 'RMS': 'RMS_', 'BIAS': 'BIAS_'}
DESCR = {'': '', 'STD': 'Standard_Deviation Error', 'RMS': 'Root_Mean_Square Error', 'BIAS': 'Root_Bias Error'}


def safe_num(text):
    """a number or a simple product/quotient such as 9.80665*864 or 1/100"""
    t = str(text).replace(' ', '')
    if not re.fullmatch(r'[0-9eE+\-*/().]+', t):
        raise ValueError('not a number: %r' % text)
    return float(eval(t, {'__builtins__': {}}, {}))


class Source:
    """an experiment directory (or a verification set such as MERRA2_MEANS) with a HISTORY.rc"""

    def __init__(self, path):
        self.dir = path.rstrip('/')
        homdir = self.dir
        if os.path.exists(os.path.join(self.dir, '.HOMDIR')):
            homdir = open(os.path.join(self.dir, '.HOMDIR')).read().strip()
        self.hist = HistoryRC(os.path.join(homdir, 'HISTORY.rc'))
        self.expid = self.hist.expid
        self.expdsc = self.hist.expdsc
        self._series = {}

    def locate(self, export, gc, suffix=''):
        """(collection, alias, scale); when several collections hold the export, the first one that has monthly files"""
        first = None
        for r in self.hist.find_all(export, gc, suffix):
            first = first or r
            try:
                self.series(r[0])
                return r
            except Exception:
                continue
        if first is None:
            raise KeyError('%s:%s is not in %s' % (export, gc, self.hist.path))
        return first

    def series(self, coll):
        if coll not in self._series:
            ddf = self.hist.collection_key(coll, 'grads_ddf') or self.hist.collection_key(coll, 'grads_ctl')
            if ddf and os.path.isfile(ddf):
                self._series[coll] = MonthlySeries.from_ddf(ddf)
            else:
                self._series[coll] = MonthlySeries.from_collection_dir(os.path.join(self.dir, coll))
        return self._series[coll]


def stat_function(stat):
    """per-month function of (x, var) and the transform applied to the seasonal mean"""
    if stat == '':
        return (lambda x, v: x), (lambda a: a), False
    if stat == 'BIAS':
        return (lambda x, v: x * x), np.sqrt, False
    if stat == 'RMS':
        return (lambda x, v: x * x + v), np.sqrt, True
    if stat == 'STD':
        return (lambda x, v: v), np.sqrt, True
    raise ValueError(stat)


class RCLookup:
    """the plot.rc lookups of genplt.gs for PRFX + EXPORT_GC (+ _LEVEL)"""

    def __init__(self, rc, prfx, export, gc, alias, level):
        self.rc = rc
        base = '%s%s_%s' % (prfx, export, gc)
        name = export
        if alias and rc.get(base + '_TITLE') is None and rc.get(base + '_FACTOR') is None:
            name = alias
        self.base = '%s%s_%s' % (prfx, name, gc)
        self.level = level

    def get(self, attr, with_level=True):
        keys = (['%s_%s_%s' % (self.base, self.level, attr)] if with_level else []) + ['%s_%s' % (self.base, attr)]
        return self.rc.get(*keys)


def map_page(exp, cmp_, export, gc, level, season, stat, outdir, rc, rgb, begdate=None, enddate=None, cintdiff=True,
             level_name=None):
    """draw one page; returns the path of the PNG"""
    prfx = PREFIX[stat]
    level_name = level_name or ('%g' % level)
    coll_e, alias_e, scale_e = exp.locate(export, gc)
    coll_c, alias_c, scale_c = cmp_.locate(export, gc)
    ser_e, ser_c = exp.series(coll_e), cmp_.series(coll_c)

    bd = begdate or ser_e.first
    ed = enddate or ser_e.last
    se, sc = Season(ser_e, season, bd, ed), Season(ser_c, season, bd, ed)

    fn, post, need_var = stat_function(stat)
    names_e = [alias_e] + (['Var_' + alias_e] if need_var else [])
    names_c = [alias_c] + (['Var_' + alias_c] if need_var else [])

    def month_fn(scale):
        s_ = safe_num(scale)
        if need_var:
            return lambda x, v: fn(x * s_, v)
        return lambda x: fn(x * s_, None)

    qm, lon_e, lat_e = seasonal_mean(ser_e, se, month_fn(scale_e), names_e, level)
    qo, lon_c, lat_c = seasonal_mean(ser_c, sc, month_fn(scale_c), names_c, level)
    qm, qo = post(qm), post(qo)

    look = RCLookup(rc, prfx, export, gc, alias_e, level_name)
    fact = look.get('FACTOR')
    fact = safe_num(fact) if fact else 1.0
    title = look.get('TITLE')
    if title is None:
        title = alias_e
    title = '%s:%s  %s' % (export, gc, title)
    ccols_s, clevs_s = look.get('CCOLS'), look.get('CLEVS') or rc.get('%s_CLEVS' % look.base)
    dpct = float(look.get('DPCT') or 0.1)
    fixfact, fixcint = look.get('FIXED_PLOT_FACTOR', False), look.get('FIXED_PLOT_CINT', False)

    # to the plot grid; the comparison is masked where the experiment is undefined
    qm = grid.to_plot_grid(qm * fact, lon_e, lat_e)
    qo = grid.to_plot_grid(qo * fact, lon_c, lat_c)
    qo = np.where(np.isfinite(qm), qo, np.nan)

    qmin, qmax_ = grid.minmax(qm)
    qmax = max(abs(qmin), abs(qmax_))

    m = 0
    if ccols_s is None:
        m = field_scale_exponent(qmax)
        sc_ = 10.0 ** (-m)
        qm, qo = qm * sc_, qo * sc_

    lon, lat = grid.LON025, grid.LAT025
    mmin, mmax = grid.minmax(qm)
    omin, omax = grid.minmax(qo)
    if ccols_s is not None:
        levs = floats(clevs_s)
        cols_idx = ints(ccols_s)
        cols_idx = (cols_idx + [cols_idx[-1]] * (len(levs) + 1))[:len(levs) + 1]
    else:
        levs, cols_idx, _ = shades_field(mmin, mmax)
        if clevs_s is not None:
            levs = floats(clevs_s)
    top_cols = [rgb01(rgb, i) for i in cols_idx]

    # statistics of the experiment and comparison (where the comparison is defined) and of the difference
    ok = np.isfinite(qo) & (np.abs(qo) > 0)
    mean_m, std_m = grid.aave(np.where(ok, qm, np.nan))
    mean_o, std_o = grid.aave(np.where(ok, qo, np.nan))
    d0 = qm - qo
    mean_d0, std_d0 = grid.aave(np.where(ok, d0, np.nan))

    qmax_s = qmax * (10.0 ** (-m))
    cint, n, dqrel = diff_levels(std_d0, qmax_s, dpct, fixfact, fixcint)
    dlevs, dcols_idx, _ = shades_diff(cint)
    qd = d0 / 10.0 ** n
    dmin, dmax = grid.minmax(qd)
    mean_d, std_d = grid.aave(np.where(ok, qd, np.nan))
    dcols = [rgb01(rgb, i) for i in dcols_idx]
    k = m + n

    # ------------------------------------------------------------------ the page
    pg = Page()
    pg.map_panel('top', lon, lat, qm, levs, top_cols)
    pg.map_panel('mid', lon, lat, qo, levs, top_cols)
    pg.map_panel('bot', lon, lat, qd, dlevs, dcols)
    pg.vbar(levs, top_cols)
    pg.hbar(dlevs, dcols)

    pg.text(4.25, 10.85, title, size=11, ha='center', weight='bold')
    mtxt = ' (x 10**%d)' % m if m != 0 else ''
    ktxt = ' (x 10**%d)' % k if k != 0 else ''
    lev_txt = '' if level == 0 else '%s-mb  ' % level_name
    pg.text(4.25, 10.62, '%s  %s%s (%s)  (%s)%s' % (exp.expid, lev_txt, season, se.count_label(), se.climate, mtxt),
            size=8.5, ha='center')
    pg.text(4.25, 7.22, '%s  %s (%s)  (%s)' % (cmp_.expid, season, sc.count_label(), sc.climate), size=8.5, ha='center')
    pg.text(4.25, 3.80, '%sDifference (Top-Middle)%s' % (lev_txt, ktxt), size=8.5, ha='center')

    small = 6.8
    pg.text(0.05, 10.30, 'EXP Dates:', size=small, color=BLUE, weight='bold')
    pg.text(0.05, 10.17, 'Beg: ' + yyyymm_label(se.beg), size=small)
    pg.text(0.05, 10.04, 'End: ' + yyyymm_label(se.end), size=small)
    for y, s in ((9.70, 'Max: ' + gnum(mmax)), (9.55, 'Min: ' + gnum(mmin)), (9.25, 'Mean: ' + gnum(mean_m)), (9.10, 'Std: ' + gnum(std_m))):
        pg.text(0.05, y, s, size=small)
    pg.text(0.05, 6.98, 'CMP Dates:', size=small, color=BLUE, weight='bold')
    pg.text(0.05, 6.85, 'Beg: ' + yyyymm_label(sc.beg), size=small)
    pg.text(0.05, 6.70, 'End: ' + yyyymm_label(sc.end), size=small)
    for y, s in ((6.45, 'Max: ' + gnum(omax)), (6.30, 'Min: ' + gnum(omin)), (6.00, 'Mean: ' + gnum(mean_o)), (5.85, 'Std: ' + gnum(std_o))):
        pg.text(0.05, y, s, size=small)
    if se.climate != 'Actual' or sc.climate != 'Actual':
        pg.text(0.05, 3.50, 'WARNING:', size=small, color=RED, weight='bold')
        pg.text(0.05, 3.35, 'Actual Dates', size=small)
        pg.text(0.05, 3.20, 'NOT Used!', size=small)
    else:
        pg.text(0.05, 3.50, 'Comparison using:', size=small, color=BLUE, weight='bold')
        pg.text(0.05, 3.35, 'Actual Dates', size=small)
    for y, s in ((2.90, 'Max: ' + gnum(dmax)), (2.75, 'Min: ' + gnum(dmin)), (2.45, 'Mean: ' + gnum(mean_d)), (2.30, 'Std: ' + gnum(std_d))):
        pg.text(0.05, y, s, size=small)
    if cintdiff:
        for y, s in ((1.77, 'Plot represents'), (1.62, 'values > %s %%' % gnum(dqrel)), (1.47, 'Relative Difference'), (1.32, '( DQ/QMax )')):
            pg.text(0.05, y, s, size=5.5)
    pg.text(0.05, 0.08, '( EXPID: %s  DESC: %s )' % (exp.expid, exp.expdsc), size=5.0)

    base = os.path.join(outdir, 'hdiag_%s%s_%s.%s_%s.%s' % (prfx, cmp_.expid, export, gc, level_name, season))
    info = dict(top=(mmax, mmin, mean_m, std_m), mid=(omax, omin, mean_o, std_o), dif=(dmax, dmin, mean_d, std_d),
                dqrel=dqrel, cint=cint, m=m, n=n, nmod=se.count_label(), nobs=sc.count_label(), levs=levs, dlevs=dlevs)
    return pg.save(base), info
