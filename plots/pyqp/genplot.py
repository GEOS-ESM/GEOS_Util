"""Experiment versus comparison pages  <NAME>_<TAG>.<SEASON>  (port of genplot.gs + makplot.gs)

top: experiment, middle: comparison (MERRA-2, ERA5, another experiment or an observation of a VERIFICATION rc),
bottom: difference (Top-Middle).  The plots are defined by the 'run genplot' lines of portrait.script.
"""
import os
import re

import numpy as np

from . import grid
from .gencmp import Source, safe_num
from .gradsfiles import PlotRC, floats, geosutil_plots, ints
from .levels import diff_levels, field_scale_exponent, gnum, shades_diff, shades_field
from .obs import GradsData, VerificationRC, open_series, rcs_for, verification_dir
from .page import BLUE, RED, Page, hatch_of, rgb01
from .series import Season, yyyymm_label


# ------------------------------------------------------------------------------------------ plot definitions

class PlotDef:
    def __init__(self, name):
        self.name = name
        self.exports = []        # [(export, gc)]
        self.alt = []            # the same in the other naming (-ALT_EXPORT: GOCART or GOCART-2G)
        self.obs = []            # [(export, gc)] (the exports when empty)
        self.scale = 1.0
        self.prefix = None
        self.land = self.ocean = False
        self.math = None
        self.level = None

    @property
    def key(self):
        return '%s_%s' % (self.prefix, self.name) if self.prefix else self.name

    def __repr__(self):
        return 'PlotDef(%s, %s, obs=%s, scale=%g, prefix=%s%s%s)' % (self.name, self.exports, self.obs, self.scale, self.prefix,
                                                                   ' land' if self.land else '', ' ocean' if self.ocean else '')


def _pairs(words):
    out = []
    for w in words:
        e, _, g = w.partition(':')
        g, _, suf = g.partition(':')
        out.append((e, g, suf))
    return out


def load_registry(script=None):
    """[PlotDef] of the 'run genplot' lines of portrait.script"""
    script = script or os.path.join(geosutil_plots(), 'portrait.script')
    env = {}
    defs = []
    for line in open(script):
        m = re.match(r'\s*set\s+(EXPORTS|OBS)\s*=\s*"([^"]*)"', line)
        if m:
            env[m.group(1)] = m.group(2)
            continue
        m = re.search(r'run genplot(?:_2G)?\s+(.*?)(?:-SEASON|\$INFO|")', line)
        if not m:
            continue
        args = m.group(1).replace('$EXPORTS', env.get('EXPORTS', '')).replace('$OBS', env.get('OBS', '')).split()
        d = PlotDef(None)
        opt, vals = None, []

        def flush():
            if opt is None:
                return
            if opt == '-NAME':
                d.name = vals[0]
            elif opt == '-EXPORT':
                d.exports = _pairs(vals)
            elif opt == '-OBS':
                d.obs = _pairs(vals)
            elif opt == '-ALT_EXPORT':
                d.alt = _pairs(vals)
            elif opt == '-SCALE':
                d.scale = safe_num(vals[0])
            elif opt == '-PREFIX':
                d.prefix = vals[0]
            elif opt == '-LAND':
                d.land = True
            elif opt == '-OCEAN':
                d.ocean = True
            elif opt == '-MATH':
                d.math = vals[0]
            elif opt == '-LEVEL':
                d.level = vals[0]
        for a in args:
            if a.startswith('-'):
                flush()
                opt, vals = a, []
            elif not a.startswith('$'):
                vals.append(a)
        flush()
        if d.name and d.exports:
            defs.append(d)
    return defs


def formula(name, kind):
    """the python expression of <NAME>/modform.gs ('mod') or obsform.gs ('obs') as a function of the inputs, or None"""
    path = os.path.join(geosutil_plots(), name, '%sform.gs' % kind)
    if name.endswith('_cc5'):
        path = os.path.join(geosutil_plots(), name[:-4], '%sform.gs' % kind)
    if not os.path.exists(path):
        return None
    for line in open(path):
        m = re.match(r"\s*'define q%s\s*=\s*(.*?);?\s*$" % ('mod' if kind == 'mod' else 'obs'), line)
        if m:
            expr = m.group(1).replace("'", '')
            expr = re.sub(r'(?:qname|oname)\.(\d+)', r'a\1', expr)
            code = compile(expr, path, 'eval')
            return lambda *a: eval(code, {'__builtins__': {}}, {'a%d' % (i + 1): x for i, x in enumerate(a)})
    return None


# ------------------------------------------------------------------------------------------ comparison datasets

class Input:
    """one field of a formula: a series, the variable name in it and its scale"""

    def __init__(self, series, name, scale):
        self.series, self.name, self.scale = series, name, safe_num(scale)


class Comparison:
    """what is compared with: tag (name in the file name), description, inputs, formula, kind ('A', 'V', 'M', 'OBS')"""

    def __init__(self, tag, desc, inputs, fn, kind, scale=1.0):
        self.tag, self.desc, self.inputs, self.fn, self.kind, self.scale = tag, desc, inputs, fn, kind, scale


def model_inputs(src, pdef):
    def build(exports):
        out = []
        for ex, gc, suf in exports:
            coll, alias, scale = src.locate(ex, gc, suf)
            out.append(Input(src.series(coll), alias, scale))
        return out
    try:
        return build(pdef.exports)
    except Exception:
        if not pdef.alt:
            raise
        return build(pdef.alt)


def comparison_from_source(src, pdef, kind):
    fn = formula(pdef.name, 'mod') if len(pdef.exports) > 1 else (lambda a: a)
    if fn is None:
        raise NotImplementedError('no modform.gs for %s' % pdef.name)
    return Comparison(src.expid, src.expdsc, model_inputs(src, pdef), fn, kind, pdef.scale)


def comparison_from_rc(rcpath, pdef):
    rc = VerificationRC(rcpath)
    wanted = pdef.obs or pdef.exports
    ins = []
    for ex, gc, suf in wanted:
        e = rc.find(ex, gc)
        if e is None:
            raise KeyError('%s:%s not in %s' % (ex, gc, rcpath))
        fname, ftype, var, scale = e
        ins.append(Input(open_series(rc.path_of(fname), ftype), var, scale))
    if len(wanted) == 1:
        fn = lambda a: a                     # noqa: E731
    else:
        fn = formula(pdef.name, 'obs')
        if fn is None:
            raise NotImplementedError('no obsform.gs for %s' % pdef.name)
    return Comparison(rc.obsnam, rc.obsdsc, ins, fn, 'OBS', 1.0)


def seasonal(inputs, fn, season, scale=1.0, level=0):
    """seasonal mean over the calendar months of the season of fn(inputs) of ONE month each (a 2-D array and its grid)"""
    per_cal, lon, lat = [], None, None
    months = [k for k in season.months if all(k in i.series.files for i in inputs)]
    for cm in season.cal:
        mm = [k for k in months if k % 100 == cm]
        if not mm:
            continue
        acc = None
        for k in mm:
            fields = []
            for i in inputs:
                a, lon, lat = i.series.read(k, i.name, level)
                if lon[-1] - lon[0] >= 360.0 - 1e-6:           # the last longitude repeats the first
                    a, lon = a[:, :-1], lon[:-1]
                fields.append(a * i.scale)
            f = fn(*fields) * scale
            acc = f if acc is None else acc + f
        per_cal.append(acc / len(mm))
    if not per_cal:
        raise ValueError('no months of %s in the window' % season.name)
    return np.mean(per_cal, axis=0), lon, lat


# ------------------------------------------------------------------------------------------ land/water mask

_MASK = {}


def landwater_mask():
    """the GEOS land/water mask (1 = water) on the plot grid, from the verification set as setmask.gs does"""
    if 'm' not in _MASK:
        gd = GradsData(os.path.join(verification_dir(), 'lwmask', 'lwmask_1080721_dc.tabl'))
        a = gd.read('lwmask', gd.dset, 0)
        _MASK['m'] = grid.to_plot_grid(a, gd.xdef, gd.ydef)
    return _MASK['m']


def apply_mask(a, pdef):
    if pdef.land:
        return np.where(landwater_mask() < 0.5, a, np.nan)
    if pdef.ocean:
        return np.where(landwater_mask() > 0.5, a, np.nan)
    return a


# ------------------------------------------------------------------------------------------ text with GrADS font codes

def grads_text(s):
    """plot.rc titles use `a (superscript), `b (subscript), `n (normal) and font codes: to matplotlib mathtext"""
    if '`' not in s:
        return s.replace('$', r'\$')
    parts = s.split('`')
    out = parts[0].replace('$', r'\$')
    for p in parts[1:]:
        code, txt = p[:1], p[1:]
        if code and code in 'ab' and txt.strip():
            out += (r'$^{\mathrm{%s}}$' if code == 'a' else r'$_{\mathrm{%s}}$') % txt.replace(' ', r'\ ')
        else:
            out += txt.replace('$', r'\$')
    return out


# ------------------------------------------------------------------------------------------ the page

class RCValues:
    """plot.rc lookups of makplot.gs: <NAME>/plot.rc with the PREFIX_ keys first, else grads_util/plot.rc"""

    def __init__(self, name, prefix, gc, level_name=''):
        self.pfx = (prefix + '_') if prefix else ''
        base = name[:-4] if name.endswith('_cc5') else name
        p = os.path.join(geosutil_plots(), base, 'plot.rc')
        self.specific = os.path.exists(p)
        self.rc = PlotRC(p if self.specific else os.path.join(geosutil_plots(), 'grads_util', 'plot.rc'))
        self.name, self.gc, self.level = name, gc, level_name

    def get(self, attr):
        if self.specific:
            return self.rc.get(self.pfx + attr, attr)
        return self.rc.get('%s_%s_%s_%s' % (self.name, self.gc, self.level, attr), '%s_%s_%s' % (self.name, self.gc, attr))


def compare_page(pdef, exp_in, exp, cmp_, season_name, outdir, rgb, begdate=None, enddate=None, cintdiff=True,
                 levtype='DLEVS', long_name=None, cache=None):
    """one page; returns (path, info).  exp_in: the experiment inputs of the plot (list of Input)."""
    name, gc = pdef.name, pdef.exports[0][1]
    fn_m = formula(name, 'mod') if len(exp_in) > 1 else (lambda a: a)
    if fn_m is None:
        raise NotImplementedError('no modform.gs for %s' % name)
    ser = exp_in[0].series
    bd, ed = begdate or ser.first, enddate or ser.last
    se = Season(ser, season_name, bd, ed)
    sc = Season(cmp_.inputs[0].series, season_name, bd, ed)

    ck = (pdef.key, season_name, bd, ed)
    if cache is not None and ck in cache:
        qm, lon_e, lat_e = cache[ck]
    else:
        qm, lon_e, lat_e = seasonal(exp_in, fn_m, se, pdef.scale)
        if cache is not None:
            cache.clear()
            cache[ck] = (qm, lon_e, lat_e)
    qo, lon_c, lat_c = seasonal(cmp_.inputs, cmp_.fn, sc, cmp_.scale)

    rcv = RCValues(name, pdef.prefix, gc)
    fact = rcv.get('FACTOR')
    fact = safe_num(fact) if fact else 1.0
    title = rcv.get('TITLE')
    if title is None:
        title = '%s:%s  %s' % (name, gc, long_name or name)
    ccint, ccols_s, clevs_s = rcv.get('CINT'), rcv.get('CCOLS'), rcv.get('CLEVS')
    dlevs_s, dcols_s = rcv.get(levtype), rcv.get('DCOLS')
    dpct = float(rcv.get('DPCT') or 0.1)
    if cintdiff:
        dcols_s = None
    if ccols_s is None or clevs_s is None:
        ccols_s = clevs_s = None

    qm = apply_mask(grid.to_plot_grid(qm, lon_e, lat_e), pdef) * fact
    qo = apply_mask(grid.to_plot_grid(qo, lon_c, lat_c), pdef) * fact
    if pdef.math == 'LOG':
        qm, qo = (np.log10(np.where(a > 0, a, np.nan)) for a in (qm, qo))
    if not np.isfinite(qm).any():
        raise ValueError('no valid values to plot (%s)' % ('no positive values for the log plot' if pdef.math == 'LOG' else 'all undefined'))

    mn, mx = grid.minmax(qm)
    qmax = max(abs(mn), abs(mx))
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
        levs, cols_idx, _ = shades_field(mmin, mmax, float(ccint) if ccint else None)
    top_cols = [rgb01(rgb, i) for i in cols_idx]

    ok = np.isfinite(qo)
    mean_m, std_m = grid.aave(np.where(ok, qm, np.nan))
    mean_o, std_o = grid.aave(np.where(ok, qo, np.nan))
    d0 = np.where(ok, qm - qo, np.nan)
    mean_d0, std_d0 = grid.aave(d0)

    n = 0
    dqrel = None
    if dcols_s is not None:
        dlevs = floats(dlevs_s)
        dcols_idx = ints(dcols_s)
        dcols_idx = (dcols_idx + [dcols_idx[-1]] * (len(dlevs) + 1))[:len(dlevs) + 1]
        qd = d0
    else:
        cint, n, dqrel = diff_levels(std_d0, qmax * 10.0 ** (-m), dpct)
        dlevs, dcols_idx, _ = shades_diff(cint)
        qd = d0 / 10.0 ** n
    dmin, dmax = grid.minmax(qd)
    mean_d, std_d = grid.aave(qd)
    dcols = [rgb01(rgb, i) for i in dcols_idx]

    pg = Page()
    pg.map_panel('top', lon, lat, qm, levs, top_cols, hatch_of(rgb, cols_idx))
    pg.map_panel('mid', lon, lat, qo, levs, top_cols, hatch_of(rgb, cols_idx))
    pg.map_panel('bot', lon, lat, qd, dlevs, dcols, hatch_of(rgb, dcols_idx))
    pg.vbar(levs, top_cols, ymid=5.5, scaley=1.0)
    pg.hbar(dlevs, dcols)

    pg.text(4.25, 10.85, grads_text(title), size=11, ha='center', weight='bold')
    if m != 0 and ccols_s is None:
        mtxt = '(x 10** -%d)' % m if m > 0 else '(x 10**%d)' % m
        pg.text(4.25, 10.62, '%s  %s (%s)  %s' % (exp.expid, season_name, se.count_label(), mtxt), size=8.5, ha='center')
    else:
        pg.text(4.25, 10.62, '%s  %s (%s,%s)' % (exp.expid, season_name, se.climate, se.count_label()), size=8.5, ha='center')
    pg.text(4.25, 7.22, '%s  %s (%s,%s)' % (cmp_.tag, season_name, sc.climate, sc.count_label()), size=8.5, ha='center')
    pg.text(4.25, 3.80, 'Difference (Top-Middle)' + ('  (x 10**%d)' % n if n != 0 else ''), size=8.5, ha='center')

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
    if dcols_s is None and cintdiff:
        for y, s in ((1.77, 'Plot represents'), (1.62, 'values > %s %%' % gnum(dqrel)), (1.47, 'Relative Difference'), (1.32, '( DQ/QMax )')):
            pg.text(0.05, y, s, size=5.5)
    pg.text(0.05, 0.08, '( EXPID: %s  DESC: %s )' % (exp.expid, exp.expdsc), size=5.0)

    mth = '_' + pdef.math if pdef.math and pdef.math != 'NULL' else ''
    base = os.path.join(outdir, '%s%s_%s%s.%s' % (name, mth, (pdef.prefix + '_') if pdef.prefix else '', cmp_.tag, season_name))
    info = dict(top=(mmax, mmin, mean_m, std_m), mid=(omax, omin, mean_o, std_o), dif=(dmax, dmin, mean_d, std_d),
                dqrel=dqrel, m=m, n=n, nmod=se.count_label(), nobs=sc.count_label(), climate=(se.climate, sc.climate))
    return pg.save(base), info
