"""Single-experiment pages of the 'template' family:  hdiag_<EXPORT>.<GC>_<LEVEL>.<SEASON> (map of the mean at a level),
hdiag_<EXPORT>.<GC>_z[log...].<SEASON> (zonal mean cross section, or a line for a 2-D field).  Port of
grads_util/template, hplot and zplot; the plots to make come from the 'run template' lines of landscape.script.
"""
import math
import os
import re
import warnings

import numpy as np

from . import grid
from .genplot import Input, grads_text, landwater_mask
from .gencmp import safe_num
from .gradsfiles import PlotRC, floats, geosutil_plots, ints
from .levels import gnum, shades_field
from .page import Page, coast_segments, hatch_of, rgb01
from .series import SEASONS, Season, UNDEF, yyyymm_label

import netCDF4  # noqa: E402

TAN = (212 / 255., 190 / 255., 146 / 255.)
GREY = (216 / 255., 216 / 255., 216 / 255.)


# ------------------------------------------------------------------------------------------ definitions

class TDef:
    def __init__(self):
        self.exports = []        # [(export, gc, suffix)]
        self.name = None
        self.alias = None
        self.levels = [0]        # list, or 'misc'
        self.level_names = {}    # level -> the text of the level in the script (.02, 0.4, ...), used in the file names
        self.zlog = 'OFF'
        self.ptop = None
        self.math = None

    @property
    def label(self):
        return self.alias or self.name or self.exports[0][0]

    def __repr__(self):
        return 'TDef(%s %s lev=%s zlog=%s ptop=%s)' % (self.exports, self.alias or self.name, self.levels, self.zlog, self.ptop)


def split_export(v):
    """EXPORT:GC[:SUFFIX] where EXPORT may contain '::' (GOCART::CO:GOCART, MCHEMTRI%DU::DUIM:PHYSICS)"""
    parts, cur, i = [], '', 0
    while i < len(v):
        if v[i] == ':' and v[i + 1:i + 2] == ':':
            cur += '::'
            i += 2
        elif v[i] == ':':
            parts.append(cur)
            cur = ''
            i += 1
        else:
            cur += v[i]
            i += 1
    parts.append(cur)
    return tuple((parts + ['', ''])[:3]) if len(parts) >= 2 else None


def load_registry(script=None):
    """[TDef] of the 'run template' lines of landscape.script"""
    script = script or os.path.join(geosutil_plots(), 'landscape.script')
    levels_var = []
    level_names = {}
    out = []
    for line in open(script):
        m = re.match(r"\s*set levels\s*=\s*'([^']*)'", line)
        if m:
            levels_var = [float(x) for x in m.group(1).split()]
            level_names = {float(x): x for x in m.group(1).split()}
            continue
        m = re.search(r'run template\s+(.*?)(?:\$INFO|")', line)
        if not m:
            continue
        toks = m.group(1).split()
        d = TDef()
        opt, vals = None, []

        def flush():
            if opt is None:
                return
            if opt == '-EXPORT':
                d.exports = [e for e in (split_export(v) for v in vals) if e]
            elif opt == '-NAME':
                d.name = vals[0]
            elif opt == '-ALIAS':
                d.alias = vals[0]
            elif opt == '-LEVELS':
                if vals and vals[0] == 'misc':
                    d.levels = 'misc'
                elif vals and vals[0] == '$levels':
                    d.levels = list(levels_var)
                    d.level_names = dict(level_names)
                elif vals and re.match(r'^[0-9.]+$', vals[0]):
                    d.levels = [float(v) for v in vals]
            elif opt == '-ZLOG' and vals:
                d.zlog = vals[0].upper()
            elif opt == '-PTOP' and vals:
                d.ptop = float(vals[0])
            elif opt == '-MATH' and vals:
                d.math = vals[0]
        for t in toks:
            if t.startswith('-') and not re.match(r'^-[0-9.]', t):
                flush()
                opt, vals = t, []
            else:
                vals.append(t)
        flush()
        if d.exports:
            out.append(d)
    return out


def formula_expr(name):
    """python function of the inputs for formulas/<NAME>.gs (the 'seasonalf -FUNCTION' line) or None"""
    path = os.path.join(geosutil_plots(), 'formulas', name + '.gs')
    if not os.path.exists(path):
        return None
    for line in open(path):
        if line.lstrip().startswith('*'):
            continue
        m = re.search(r"seasonalf -FUNCTION (.*) -NAME", line)
        if m and m.group(1).strip().strip("'") == 'string':
            return lambda *a: sum(a[1:], a[0])                       # the sum of all the inputs
        if m:
            expr = m.group(1).replace("'", '')
            expr = re.sub(r'qname\.(\d+)', lambda mm: 'a%d' % (int(mm.group(1)) - 1), expr)
            if 'smth9' in expr:
                return None
            code = compile(expr, path, 'eval')
            return lambda *a: eval(code, {'__builtins__': {}}, {'a%d' % (i + 1): x for i, x in enumerate(a)})
    return None


# ------------------------------------------------------------------------------------------ overrides of hplot / zplot

def _value(text):
    text = text.strip()
    m = re.match(r'''^(["'])(.*)\1\s*$''', text)
    if m:
        return m.group(2)
    try:
        return safe_num(text)
    except Exception:
        return text


def parse_overrides(path):
    """the 'if( export = ...' blocks of hplot / zplot: [(export, gc or None, {variable: value}, mask)]"""
    out = []
    cur = None
    for line in open(path):
        s = line.strip()
        if s.startswith('*'):
            continue
        m = re.match(r"if\(\s*export\s*=\s*'([^']+)'\s*(?:&\s*GC\s*=\s*'([^']+)'\s*)?\)", s)
        if m:
            cur = (m.group(1), m.group(2), {}, None)
            continue
        if cur is not None:
            if s.startswith('endif'):
                out.append(cur)
                cur = None
                continue
            m = re.match(r'(title|fact|clevs|ccols|cbscale|prefix|qtype)\s*=\s*(.*)$', s)
            if m:
                cur[2][m.group(1)] = _value(m.group(2))
                continue
            m = re.match(r"'setmask\s+(\d)'", s)
            if m:
                cur = (cur[0], cur[1], cur[2], int(m.group(1)))
    return out


_OVR = {}


def overrides(kind, export, gc):
    if kind not in _OVR:
        _OVR[kind] = parse_overrides(os.path.join(geosutil_plots(), 'grads_util', kind))
    d, mask = {}, None
    for ex, g, vals, mk in _OVR[kind]:
        if ex == export and (g is None or g == gc):
            d.update(vals)
            if mk is not None:
                mask = mk
    return d, mask


_RC = {}


def generic_rc():
    if 'rc' not in _RC:
        _RC['rc'] = PlotRC(os.path.join(geosutil_plots(), 'grads_util', 'plot.rc'))
    return _RC['rc']


def rc_lookup(rc_name, gc, level, attrs):
    """first value of <name>_<GC>_<level>_<ATTR>, <name>_<GC>_<ATTR> for the attributes tried in turn"""
    rc = generic_rc()
    for a in attrs:
        v = rc.get('%s_%s_%s_%s' % (rc_name, gc, level, a), '%s_%s_%s' % (rc_name, gc, a))
        if v is not None:
            return v
    return None


# ------------------------------------------------------------------------------------------ data

def read_cube(path, name):
    """(lev, lat, lon) float32 field of the first time with NaN for undefined, and lev, lat, lon"""
    ds = netCDF4.Dataset(path)
    ds.set_auto_maskandscale(False)
    try:
        from .series import find_var
        v = find_var(ds, name)
        a = np.asarray(v[0], dtype=np.float32)
        if a.ndim == 2:
            a = a[None]
            lev = np.array([0.0])
        else:
            lev = ds['lev'][:].astype(np.float64)
        lon, lat = ds['lon'][:].astype(np.float64), ds['lat'][:].astype(np.float64)
        fills = [float(getattr(v, k)) for k in ('_FillValue', 'missing_value') if hasattr(v, k)]
    finally:
        ds.close()
    a[np.abs(a) > UNDEF] = np.nan
    for f in fills:
        a[a == f] = np.nan
    return a, lev, lat, lon


def seasonal_zonal(inputs, fn, season):
    """seasonal mean of the zonal mean: (z[lev, lat], lev, lat)"""
    per_cal, lev, lat = [], None, None
    months = [k for k in season.months if all(k in i.series.files for i in inputs)]
    for cm in season.cal:
        mm = [k for k in months if k % 100 == cm]
        if not mm:
            continue
        acc = None
        for k in mm:
            fields = []
            for i in inputs:
                a, lev, lat, lon = read_cube(i.series.files[k], i.name)
                fields.append(a * np.float32(i.scale))
            f = fn(*fields)
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                zm = np.nanmean(f, axis=2)
            acc = zm if acc is None else acc + zm
        per_cal.append(acc / len(mm))
    if not per_cal:
        raise ValueError('no months of %s in the window' % season.name)
    return np.mean(per_cal, axis=0), lev, lat


def long_name(inp):
    k = inp.series.keys[0]
    ds = netCDF4.Dataset(inp.series.files[k])
    try:
        return getattr(ds[inp.name], 'long_name', inp.name)
    finally:
        ds.close()


# ------------------------------------------------------------------------------------------ levels of the shading

def _tokens(s):
    return [t for t in str(s).split()]


def shades_from_clevs(clevs_s, ccols_s, prefix):
    """the contour levels, colour indexes and the cint of hplot for user-defined CLEVS"""
    vals = [float(t) for t in _tokens(clevs_s)]
    beg, last = 0, len(vals) - 1
    cint = vals[beg + 1] - vals[beg] if len(vals) > 1 else 1.0
    colors = None
    for n in range(beg, last):
        prod = vals[n] * vals[n + 1]
        if prod < 0:
            cint = (vals[n + 1] - vals[n]) / 2.0
            colors = [55, 49, 47, 45, 44, 36, 34, 33, 32, 0, 21, 22, 23, 24, 25, 26, 27, 28, 69]
        else:
            colors = [55, 49, 47, 45, 44, 37, 36, 34, 33, 32, 31, 21, 22, 23, 24, 25, 26, 27, 28]
            if prefix == '0':
                colors[0] = 0
    if ccols_s:
        colors = ints(ccols_s)
    colors = (colors + [colors[-1]] * (len(vals) + 1))[:len(vals) + 1]
    return vals, colors, cint


def monotone(levs, cols_idx):
    """drop the levels (and their colours) that do not increase, which GrADS tolerates and contourf does not"""
    kept = [0]
    for i in range(1, len(levs)):
        if levs[i] > levs[kept[-1]]:
            kept.append(i)
    if len(kept) == len(levs):
        return levs, cols_idx
    return [levs[i] for i in kept], [cols_idx[0]] + [cols_idx[i + 1] for i in kept]


def hplot_scale(qmin, qmax):
    q = max(abs(qmin), abs(qmax))
    n = math.log10(q) if q > 0 else 0
    if n < 0:
        n = n - 2
    n = int(n)
    if n > 0:
        n = 0 if n <= 2 else n - 2
    return n


def zplot_scale(qmin, qmax):
    q = max(abs(qmin), abs(qmax))
    n = math.log10(q) if q > 0 else 0
    if n < 0:
        n = n - 2
    n = int(n)
    if n > 0:
        n = 0 if n <= 2 else n + 2
    return n


# ------------------------------------------------------------------------------------------ pages

def _title(tdef, ov, rc_name, gc, level_name, inp):
    t = ov.get('title')
    if t is None:
        t = rc_lookup(rc_name, gc, level_name, ['TITLE'])
    if t is None:
        t = long_name(inp)
    return t


def hplot_page(tdef, name, gc, inputs, fn, season_name, level, outdir, rgb, expid, expdsc, begdate=None, enddate=None):
    """map of the seasonal mean at one level"""
    ser = inputs[0].series
    bd, ed = begdate or ser.first, enddate or ser.last
    se = Season(ser, season_name, bd, ed)
    from .genplot import seasonal
    q, lon, lat = seasonal(inputs, fn, se, 1.0, level)
    level_name = tdef.level_names.get(level, '%g' % level)
    rc_name = tdef.alias or name
    ov, maskmode = overrides('hplot', name, gc)
    fact = ov.get('fact', None)
    if fact is None:
        f = rc_lookup(rc_name, gc, level_name, ['FACTOR'])
        fact = safe_num(f) if f else 1.0
    title = _title(tdef, ov, rc_name, gc, level_name, inputs[0])
    clevs_s = ov.get('clevs') or rc_lookup(rc_name, gc, level_name, ['CLEVS'])
    ccols_s = ov.get('ccols') or rc_lookup(rc_name, gc, level_name, ['CCOLS'])
    cbscale = ov.get('cbscale') or rc_lookup(rc_name, gc, level_name, ['CBSCALE'])
    cbscale = float(cbscale) if cbscale else 0.65
    prefix = ov.get('prefix', ' ')
    q = q * fact
    qd = grid.to_plot_grid(q, lon, lat)

    # statistics of the field on its own grid (GrADS 'stats qmod')
    mean_m, std_m = grid.aave_native(q, lat)

    if clevs_s:
        levs, cols_idx, cint = shades_from_clevs(clevs_s, ccols_s, prefix)
        levs, cols_idx = monotone(levs, cols_idx)
        n = 0
    else:
        mn, mx = grid.minmax(qd)
        n = hplot_scale(mn, mx)
        qd = qd / 10.0 ** n if n > 0 else qd * 10.0 ** (-n)
        mn, mx = grid.minmax(qd)
        levs, cols_idx, cint = shades_field(mn, mx)
        cint = cint * 2
        if ccols_s:
            cols_idx = ints(ccols_s)

    cols = [rgb01(rgb, i) for i in cols_idx]
    lw = landwater_mask()
    show = np.ones_like(qd, dtype=bool)
    if maskmode == 1:
        show = lw <= 0.5
    elif maskmode == 2:
        show = lw >= 0.5
    elif tdef.name in ('WET1',) or name == 'WET1':
        show = lw <= 0.5
    field = np.where(show & (np.abs(qd) - cint >= 0), qd, np.nan)

    pg = Page(landscape=True)
    ax = pg.fig.add_axes([0.5 / pg.W, 1.25 / pg.H, 10.0 / pg.W, 6.0 / pg.H], zorder=1)
    ax.set_xlim(0, 360)
    ax.set_ylim(-90, 90)
    LON, LAT = grid.LON025, grid.LAT025
    ax.contourf(LON, LAT, np.where(lw < 0.5, 0.0, np.nan), levels=[-1, 0.5], colors=[GREY])
    ax.contourf(LON, LAT, np.where((lw < 0.5) & np.isfinite(qd), 0.0, np.nan), levels=[-1, 0.5], colors=[TAN])
    if np.isfinite(field).any() and all(b > a for a, b in zip(levs, levs[1:])):
        ax.contourf(LON, LAT, np.ma.masked_invalid(field), levels=levs, colors=cols, extend="both")
    ax.add_collection(__import__('matplotlib.collections', fromlist=['LineCollection']).LineCollection(coast_segments(), colors='black', linewidths=1.2))
    fs = 7 * pg.fscale
    ax.set_xticks(range(0, 361, 60))
    ax.set_xticklabels(['0', '60E', '120E', '180', '120W', '60W', '0'], fontsize=fs)
    ax.set_yticks(range(-90, 91, 30))
    ax.set_yticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=fs)
    ax.grid(True, linestyle=':', color='#b0b0b0', linewidth=0.7)
    ax.tick_params(length=3, width=0.9, pad=2)
    for s in ax.spines.values():
        s.set_linewidth(1.4)
    pg.hbar(levs, cols, xmid=5.5, ymid=0.70, snum=cbscale)

    pg.text(5.5, 8.1, expdsc, size=9.5, ha='center', weight='bold')
    label = (tdef.alias or '%s:%s' % (name, gc))
    mathlabel = 'LOG  ' if tdef.math == 'LOG' else ''
    pg.text(5.5, 7.73, mathlabel + label, size=9.5, ha='center')
    lev_txt = '%s-mb ' % level_name if level != 0 else ''
    ntxt = '    (x10$^{%d}$)' % n if n != 0 else ''
    pg.text(5.5, 7.48, grads_text(lev_txt + title + '  %s (%s)' % (season_name, se.count_label())) + ntxt, size=9.5, ha='center')
    small = 6.4
    pg.text(0.14, 8.10, 'Beg: ' + yyyymm_label(bd), size=small)
    pg.text(0.14, 7.95, 'End: ' + yyyymm_label(ed), size=small)
    pg.text(0.14, 7.70, 'Mean: ' + gnum(mean_m), size=small)
    pg.text(0.14, 7.55, ' Std: ' + gnum(std_m), size=small)
    pg.text(0.05, 0.10, '( EXPID: %s )' % expid, size=6.0)
    mth = 'LOG_' if tdef.math == 'LOG' else ''
    base = os.path.join(outdir, ('hdiag_%s_%s%s.%s' % (tdef.alias, mth, level_name, season_name)) if tdef.alias else
                        'hdiag_%s.%s_%s%s.%s' % (name, gc, mth, level_name, season_name))
    return pg.save(base), dict(mean=mean_m, std=std_m, n=n, cint=cint)


def _ylevs(ptop):
    v = [1000, 700, 500, 300, 200, 100, 70, 50, 30, 20, 10, 7, 5, 3, 2, 1, 0.4, 0.2, 0.1, 0.04, 0.02, 0.01, .004, .002, .001]
    return [x for x in v if x >= ptop]


def zplot_page(tdef, name, gc, inputs, fn, season_name, outdir, rgb, expid, expdsc, zlog_flag, ptop=None, suffix='',
               begdate=None, enddate=None):
    """zonal mean: cross section for a 3-D field, line for a 2-D field"""
    ser = inputs[0].series
    bd, ed = begdate or ser.first, enddate or ser.last
    se = Season(ser, season_name, bd, ed)
    z, lev, lat = seasonal_zonal(inputs, fn, se)
    is3d = z.shape[0] > 1
    rc_name = tdef.alias or name
    ov, _ = overrides('zplot', name, gc)
    fact = ov.get('fact')
    if fact is None:
        f = rc_lookup(rc_name, gc, 'z', ['FACTOR'])
        fact = safe_num(f) if f else 1.0
    title = _title(tdef, ov, rc_name, gc, 'z', inputs[0])
    clevs_s = ov.get('clevs') or rc_lookup(rc_name, gc, 'z', ['Z_CLEVS', 'CLEVS'])
    ccols_s = ov.get('ccols') or rc_lookup(rc_name, gc, 'z', ['Z_CCOLS', 'CCOLS'])
    cbscale = ov.get('cbscale') or rc_lookup(rc_name, gc, 'z', ['CBSCALE'])
    cbscale = float(cbscale) if cbscale else 0.65
    axlim = rc_lookup(rc_name, gc, 'z', ['AXLIM'])
    ylab = rc_lookup(rc_name, gc, 'z', ['YLAB'])
    zl = rc_lookup(rc_name, gc, 'z', ['ZLOG'])
    if zl:
        zlog_flag = zl.strip().upper()
    z = z * fact
    if ptop is not None and is3d:
        keep = lev >= ptop
        z, lev = z[keep], lev[keep]
    if tdef.math == 'LOG':
        z = np.log(z + 0.00001)

    pg = Page(landscape=True)
    ax = pg.fig.add_axes([1.5 / pg.W, 0.75 / pg.H, 9.0 / pg.W, 6.75 / pg.H], zorder=1)
    fs = 7 * pg.fscale
    n = 0
    if is3d:
        prefix = ov.get('prefix', '0')
        if clevs_s and ccols_s:
            levs = floats(clevs_s)
            cols_idx = ints(ccols_s)
            cols_idx = (cols_idx + [cols_idx[-1]] * (len(levs) + 1))[:len(levs) + 1]
            levs, cols_idx = monotone(levs, cols_idx)
            auto = False
        else:
            mn, mx = np.nanmin(z), np.nanmax(z)
            n = zplot_scale(mn, mx)
            z = z / 10.0 ** n if n > 0 else z * 10.0 ** (-n)
            levs, cols_idx, _ = shades_field(float(np.nanmin(z)), float(np.nanmax(z)))
            auto = True
        use_log = zlog_flag == 'ON'
        if auto and zlog_flag != 'ON' and ptop is None:
            # GrADS sets a log axis when the largest magnitude lies above 100 hPa
            kmax = np.unravel_index(np.nanargmax(np.abs(np.where(np.isfinite(z), z, 0))), z.shape)[0]
            if lev[kmax] < 100:
                use_log = True
        cols = [rgb01(rgb, i) for i in cols_idx]
        Z = np.ma.masked_invalid(z)
        if all(b > a for a, b in zip(levs, levs[1:])) and np.isfinite(z).any():
            ax.contourf(lat, lev, Z, levels=levs, colors=cols, extend='both')
            ax.contour(lat, lev, Z, levels=levs, colors='k', linewidths=1.0)
        ax.set_ylim(1000.0, float(lev.min()) if not use_log else float(lev.min()))
        if use_log:
            ax.set_yscale('log')
            yl = _ylevs(float(lev.min()))
            ax.set_yticks(yl)
            ax.set_yticklabels(['%g' % v for v in yl], fontsize=fs)
            ax.set_ylim(1000.0, float(lev.min()))
        else:
            ax.set_ylim(1000.0, 0.0)
            ax.set_yticks(range(100, 1001, 100))
            ax.set_yticklabels([str(v) for v in range(100, 1001, 100)], fontsize=fs)
        pg.text(0.62, 4.1, 'Pressure (mb)', size=15, ha='center', va='center')
        pg.ov.texts[-1].set_rotation(90)
        pg.hbar(levs, cols, xmid=5.95, ymid=0.25, snum=cbscale)
    else:
        y = z[0]
        ax.plot(lat, y, color='k', linewidth=4, solid_capstyle='round')
        if axlim:
            lo, hi = [float(v) for v in axlim.split()[:2]]
            ax.set_ylim(lo, hi)
        ax.tick_params(axis='y', labelsize=fs)
        if ylab:
            from matplotlib.ticker import FormatStrFormatter
            ax.yaxis.set_major_formatter(FormatStrFormatter(ylab.replace('%', '%')))
    ax.set_xlim(-90, 90)
    ax.set_xticks(range(-90, 91, 30))
    ax.set_xticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=fs)
    ax.grid(True, linestyle=':', color='#b0b0b0', linewidth=0.7)
    ax.tick_params(length=3, width=0.9, pad=2)
    for s in ax.spines.values():
        s.set_linewidth(1.4)
    pg.text(5.96, 8.2, 'EXPID: %s  %s' % (expid, expdsc), size=9.5, ha='center', weight='bold')
    label = tdef.alias or '%s:%s' % (name, gc)
    mathlabel = 'LOG  ' if tdef.math == 'LOG' else ''
    ntxt = '    (x10$^{%d}$)' % n if n != 0 else ''
    pg.text(5.96, 7.8, grads_text('%s%s  %s  %s (%s)' % (mathlabel, label, title, season_name, se.count_label())) + ntxt, size=9.5, ha='center')
    pg.text(0.30, 7.90, 'Beg: ' + yyyymm_label(bd), size=6.4)
    pg.text(0.30, 7.75, 'End: ' + yyyymm_label(ed), size=6.4)
    mth = 'LOG_' if tdef.math == 'LOG' else ''
    base = os.path.join(outdir, ('hdiag_%s_%sz%s.%s' % (tdef.alias, mth, suffix, season_name)) if tdef.alias else
                        'hdiag_%s.%s_%sz%s.%s' % (name, gc, mth, suffix, season_name))
    return pg.save(base), dict(n=n)


# ------------------------------------------------------------------------------------------ one definition

def inputs_for(exp, tdef):
    ins = []
    for ex, gc, suf in tdef.exports:
        coll, alias, scale = exp.locate(ex, gc, suf)
        ins.append(Input(exp.series(coll), alias, scale))
    return ins


def make_plots(exp, tdef, season_name, outdir, rgb, begdate=None, enddate=None, only=None):
    """all pages of one template definition and season; returns (names made, messages)"""
    made, msgs = [], []
    inputs = inputs_for(exp, tdef)
    if len(inputs) == 1:
        fn = lambda a: a                     # noqa: E731
        name, gc = tdef.exports[0][0], tdef.exports[0][1]
    else:
        fn = formula_expr(tdef.name)
        if fn is None:
            raise NotImplementedError('no formula %s' % tdef.name)
        name, gc = tdef.name, tdef.exports[0][1]
    # the series may be shorter than the files of the other collections
    keys = None
    levels = tdef.levels
    k0 = inputs[0].series.keys[0]
    ds = netCDF4.Dataset(inputs[0].series.files[k0])
    try:
        v = ds[inputs[0].name]
        has_lev = v.ndim == 4
        flev = list(ds['lev'][:]) if has_lev else []
    finally:
        ds.close()
    if levels == 'misc':
        levels = [0] if not has_lev else []
    if not has_lev:
        levels = [0]
    do_z = has_lev or True
    for lev in levels:
        if has_lev and not any(abs(lev - f) < 1e-3 * max(1.0, abs(f)) for f in flev):
            continue
        if only and only != 'h':
            break
        try:
            p, _ = hplot_page(tdef, name, gc, inputs, fn, season_name, lev, outdir, rgb, exp.expid, exp.expdsc, begdate, enddate)
            made.append(os.path.basename(p))
        except Exception as e:
            msgs.append('%s %s %s: %r' % (tdef.label, season_name, lev, e))
    if do_z and (not only or only == 'z'):
        configs = [('', tdef.ptop, tdef.zlog)]
        if tdef.zlog == 'MULTI' and has_lev:
            configs = [('', 30.0, 'OFF'), ('log10', 10.0, 'ON')]
        for suffix, ptop, zf in configs:
            try:
                p, _ = zplot_page(tdef, name, gc, inputs, fn, season_name, outdir, rgb, exp.expid, exp.expdsc, zf, ptop, suffix,
                                  begdate, enddate)
                made.append(os.path.basename(p))
            except Exception as e:
                msgs.append('%s %s z%s: %r' % (tdef.label, season_name, suffix, e))
    return made, msgs
