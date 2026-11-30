"""Zonal-mean line plots of the experiment and several analyses (port of lcmp/lcmp1, lplt1, lplt2):

line_<EXPORT>_z.<SEASON>      profiles in pressure at three latitudes (U V T Q RH2)
line_<EXPORT>_lats.<SEASON>   zonal mean against latitude at one or two levels (ZLE SLP U V T Q RH2)

The experiment is the thick black line, every analysis of the lcmp rc files a thin coloured line; the axis limits and the
latitudes of the profiles come from the first control analysis (MERRA2) as in the GrADS scripts.
MERRA-1 (its data are not on disk) and the NCEP reanalysis (GRIB) are left out.
"""
import os

import numpy as np

from .gencmp import Source, safe_num
from .gradsfiles import read_rgb
from .obs import ObsSeries, VerificationRC, open_series, rcs_for, verification_dir
from .page import Page
from .series import Season, yyyymm_label
from .template import read_cube

EXPORTS = [('ZLE', 'DYN'), ('SLP', 'DYN'), ('U', 'DYN'), ('V', 'DYN'), ('T', 'DYN'), ('Q', 'MOIST'), ('RH2', 'MOIST')]
FACM = {'U': 1, 'V': 1, 'T': 1, 'ZLE': 1, 'Q': 1000, 'RH2': 100, 'SLP': 0.01}
DEFAULT = {1: (0, 0, 0), 2: (250, 60, 60), 3: (0, 220, 0), 4: (30, 60, 255), 5: (0, 220, 200), 6: (240, 0, 130), 7: (230, 220, 50),
           8: (240, 130, 40), 9: (160, 0, 200)}
ZINFO = {'U': ('Zonal Mean U-Wind (m/sec)', False, 10.0, (-30, 0, 30)), 'V': ('Zonal Mean V-Wind (m/sec)', False, 10.0, (-30, 0, 30)),
         'T': ('Zonal Mean Temperature (K)', True, 0.1, (-85, 0, 85)), 'Q': ('Zonal Mean Specific Humidity (g/kg)', False, 300.0, (-60, 0, 60)),
         'RH2': ('Zonal Mean Relative Humidity (%)', False, 10.0, (-85, 0, 85))}
LINFO = {'U': ('U', 'Zonal Mean U-Wind (m/sec)', (200, 850)), 'V': ('V', 'Zonal Mean V-Wind (m/sec)', (200, 850)),
         'T': ('T', 'Zonal Mean Temperature (K)', (100, 850)), 'Q': ('QV', 'Zonal Mean Specific Humidity (g/kg)', (500, 925)),
         'RH2': ('RH', 'Zonal Mean Relative Humidity (%)', (500, 925)), 'ZLE': ('H', 'Zonal Mean Heights (m)', (300, 850)),
         'SLP': ('Sea-Level Pressure', 'Zonal Mean Sea-Level Pressure (mb)', (1000,))}
YLEVS = [1000, 700, 500, 300, 200, 100, 70, 50, 30, 20, 10, 7, 5, 3, 2, 1, 0.4, 0.2, 0.1, 0.04, 0.02, 0.01]


class Data:
    """one dataset: its series, variable name and scale"""

    def __init__(self, tag, desc, series, name, scale, color):
        self.tag, self.desc, self.series, self.name, self.scale, self.color = tag, desc, series, name, safe_num(scale), color
        self.cache = {}

    def cube(self, key):
        if isinstance(self.series, ObsSeries):
            lev = self.series.levels(self.name)
            planes = []
            for lv in lev:
                a, lon, lat = self.series.read(key, self.name, lv)
                planes.append(a)
            if lat[0] > lat[-1]:
                planes = [p[::-1] for p in planes]
                lat = lat[::-1]
            return np.array(planes), lev, np.asarray(lat), lon
        a, lev, lat, lon = read_cube(self.series.files[key], self.name)
        if lat[0] > lat[-1]:
            a, lat = a[:, ::-1], lat[::-1]
        return a, lev, lat, lon

    def zonal(self, season):
        """seasonal mean of the zonal mean: (z[lev, lat], lev, lat) of the season (a Season of this dataset)"""
        if season.name not in self.cache:
            per, lev, lat = [], None, None
            for cm in season.cal:
                mm = [k for k in season.months if k % 100 == cm and k in self.series.files]
                if not mm:
                    continue
                acc = 0
                for k in mm:
                    a, lev, lat, lon = self.cube(k)
                    with np.errstate(all='ignore'):
                        acc = acc + np.nanmean(a * self.scale, axis=2)
                per.append(acc / len(mm))
            if not per:
                raise ValueError('no months of %s' % season.name)
            self.cache[season.name] = (np.mean(per, axis=0), lev, lat)
        return self.cache[season.name]


def _rc_order(paths):
    return sorted(paths, key=lambda p: ''.join(c for c in os.path.basename(p).lower() if c.isalnum()))


def datasets(exp, export, gc, rgb):
    """(model Data, [analysis Data] in the order of the rc files, control index or None)"""
    coll, alias, scale = exp.locate(export, gc)
    model = Data(exp.expid, exp.expdsc, exp.series(coll), alias, scale, 1)
    paths = _rc_order(rcs_for('lcmp'))
    n = len(paths)
    cols = {}
    for k in range(n):
        cols[k] = {0: 8, 1: 4, 2: 3, 3: 54, 4: 68, 5: 5, 6: 64, 7: 41}.get(n - 1 - k, 1)
    obs, control = [], None
    for k, p in enumerate(paths):
        try:
            rc = VerificationRC(p)
            if rc.obsnam == 'MERRA2':                                  # the files are the MERRA2_MEANS collection
                src = Source(os.path.join(verification_dir(), 'MERRA2_MEANS'))
                c2, a2, s2 = src.locate(export, gc)
                d = Data('MERRA2', rc.obsdsc, src.series(c2), a2, s2, cols[k])
            else:
                e = rc.find(export, gc)
                if e is None:
                    continue
                fname, ftype, var, sc = e
                d = Data(rc.obsnam, rc.obsdsc, open_series(rc.path_of(fname), ftype), var, sc, cols[k])
            d.index = k + 1
            obs.append(d)
            if d.tag == 'MERRA2':
                control = d
        except Exception:
            continue
    return model, obs, control, len(paths)


def _color(rgb, i):
    c = rgb.get(i) if i not in DEFAULT or i > 9 else DEFAULT[i]
    if i in (54, 64, 68, 41):
        c = rgb.get(i, (128, 128, 128))
    return tuple(v / 255.0 for v in (c or (128, 128, 128)))


def _axlim(f):
    f = f[np.isfinite(f)]
    if f.size == 0:
        return None
    lo, hi = float(f.min()), float(f.max())
    d = hi - lo
    return lo - 0.25 * d, hi + 0.25 * d


def _interp_lat(z, lat, value):
    out = np.full(z.shape[0], np.nan)
    for k in range(z.shape[0]):
        ok = np.isfinite(z[k])
        if ok.sum() > 1 and lat[ok].min() <= value <= lat[ok].max():
            out[k] = np.interp(value, lat[ok], z[k][ok])
    return out


def _at_level(z, lev, level):
    return z[int(np.argmin(np.abs(lev - level)))]


def _pick(z, lev, lat, level, lo, hi, kind):
    row = _at_level(z, lev, level)
    sel = (lat >= lo - 1e-6) & (lat <= hi + 1e-6) & np.isfinite(row)
    if not sel.any():
        return float(0.5 * (lo + hi))
    ls, vs = lat[sel], row[sel]
    if kind == 'min':
        return float(ls[np.argmin(vs)])
    i_max, i_min = int(np.argmax(vs)), int(np.argmin(vs))
    return float(ls[i_min] if abs(vs[i_min]) > abs(vs[i_max]) else ls[i_max])


def _header(pg, exp, season_name, se, title, xt, y0=8.2):
    pg.text(xt, y0, title, size=9, ha='center', weight='bold')
    pg.text(0.85 if xt < 6 else 1.15, 8.00, '%s  %s (%s)' % (exp.expid, season_name, se.count_label()), size=9.5, weight='bold')
    pg.text(0.85 if xt < 6 else 1.15, 7.75, exp.expdsc, size=8, weight='bold')
    pg.text(xt, y0 - 0.63 if xt < 6 else y0 - 0.65, 'Begin Date: ' + yyyymm_label(se.beg), size=6.4, ha='center', weight='bold')
    pg.text(xt, y0 - 0.78 if xt < 6 else y0 - 0.80, '  End Date: ' + yyyymm_label(se.end), size=6.4, ha='center', weight='bold')


def _legend(pg, obs, nobs, x0, x1, seas):
    for d in obs:
        y = 8.3 - 0.15 * (d.index - 1)
        pg.ov.plot([x0, x1], [y, y], color=d.rgbc, lw=1.1, zorder=5)
        pg.ov.plot([(x0 + x1) / 2], [y], marker='o', ms=3.5, color=d.rgbc, zorder=6)
        pg.text(x1 + 0.3, y, '%s (%s) %s' % (d.tag, d.nobs, d.clim), size=6.5, weight='bold')


_PREP = {}


def _prep(exp, export, gc, season_name, begdate, enddate, rgb):
    key = (exp.dir, export, season_name, begdate, enddate)
    if key not in _PREP:
        _PREP.clear()
        _PREP[key] = _prep1(exp, export, gc, season_name, begdate, enddate, rgb)
    return _PREP[key]


def _prep1(exp, export, gc, season_name, begdate, enddate, rgb):
    model, obs, control, nrc = datasets(exp, export, gc, rgb)
    se = Season(model.series, season_name, begdate or model.series.first, enddate or model.series.last)
    zm = model.zonal(se)
    zm = (zm[0] * FACM[export], zm[1], zm[2])
    good = []
    for d in obs:
        try:
            so = Season(d.series, season_name, se.beg, se.end)
            z = d.zonal(so)
            d.z = (z[0] * FACM[export], z[1], z[2])
            d.nobs, d.clim = so.count_label(), so.climate
            d.rgbc = _color(rgb, d.color)
            good.append(d)
        except Exception:
            continue
    ctrl = control if control in good else (good[0] if good else None)
    return model, zm, good, ctrl, se, nrc


def _frame(ax):
    ax.grid(True, linestyle=':', color='#888888', linewidth=0.8)
    ax.tick_params(length=3, width=0.8)
    for s in ax.spines.values():
        s.set_linewidth(1.2)


def lats_page(exp, export, gc, season_name, outdir, rgb, begdate=None, enddate=None):
    model, zm, obs, ctrl, se, nrc = _prep(exp, export, gc, season_name, begdate, enddate, rgb)
    name, title, levs = LINFO[export]
    pg = Page(landscape=True)
    boxes = [(1.40, 2.03, 5.64, 6.98), (6.40, 2.03, 10.64, 6.98)] if len(levs) == 2 else [(3.90, 2.03, 8.14, 6.98)]
    ref = ctrl.z if ctrl is not None else zm
    for box, lev in zip(boxes, levs):
        x0, y0, x1, y1 = box
        ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
        lim = _axlim(_at_level(ref[0], ref[1], lev))
        ax.axhline(0.0, color='#8888ff', lw=0.8)
        for d in obs:
            ax.plot(d.z[2], _at_level(d.z[0], d.z[1], lev), color=d.rgbc, lw=0.9)
        ax.plot(zm[2], _at_level(zm[0], zm[1], lev), color='k', lw=1.6)
        ax.set_xlim(-90, 90)
        if lim:
            ax.set_ylim(*lim)
        ax.set_xticks(range(-90, 91, 30))
        ax.set_xticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=9)
        ax.tick_params(labelsize=9)
        _frame(ax)
        pg.text((x0 + x1) / 2, y1 + 0.28, name if export == 'SLP' else '%s   Level: %d' % (name, lev), size=11, ha='center')
        pg.text((x0 + x1) / 2, y0 - 0.38, 'Latitude', size=9.5, ha='center')
    _header(pg, exp, season_name, se, title, 6.0)
    _legend(pg, obs, nrc, 8.5, 9.0, season_name)
    return pg.save(os.path.join(outdir, 'line_%s_lats.%s' % (export, season_name)))


def z_page(exp, export, gc, season_name, outdir, rgb, begdate=None, enddate=None):
    model, zm, obs, ctrl, se, nrc = _prep(exp, export, gc, season_name, begdate, enddate, rgb)
    title, zlog, ptop, fixed = ZINFO[export]
    ref = ctrl.z if ctrl is not None else zm
    lat = ref[2]
    z, lev = ref[0], ref[1]
    if export in ('T', 'Q'):
        lats = list(fixed)
    elif export == 'U':
        lats = [_pick(z, lev, lat, 200, lat.min(), -20, 'max'), 0.0, _pick(z, lev, lat, 200, 20, lat.max(), 'max')]
    elif export == 'V':
        lats = [_pick(z, lev, lat, 950, -60, -30, 'max'), _pick(z, lev, lat, 200, -30, 30, 'max'), _pick(z, lev, lat, 950, 30, 60, 'max')]
    else:
        lats = [_pick(z, lev, lat, 500, -60, 0, 'min'), _pick(z, lev, lat, 700, -10, 10, 'max'), _pick(z, lev, lat, 500, 0, 60, 'min')]
    pg = Page(landscape=True)
    boxes = [(0.93, 0.71, 3.81, 7.30), (4.28, 0.71, 7.17, 7.30), (7.63, 0.71, 10.52, 7.30)]
    for n, (box, la) in enumerate(zip(boxes, lats)):
        x0, y0, x1, y1 = box
        ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
        keep = (lev <= 1000.0 + 1e-6) & (lev >= ptop * (1 - 1e-6))
        prof = _interp_lat(ref[0], ref[2], la)
        lim = _axlim(prof[keep])
        ax.axvline(0.0, color='#8888ff', lw=0.8)
        for d in obs:
            p = _interp_lat(d.z[0], d.z[2], la)
            kk = (d.z[1] <= 1000.0 + 1e-6) & (d.z[1] >= ptop * (1 - 1e-6))
            ax.plot(p[kk], d.z[1][kk], color=d.rgbc, lw=0.9)
        pm = _interp_lat(zm[0], zm[2], la)
        km = (zm[1] <= 1000.0 + 1e-6) & (zm[1] >= ptop * (1 - 1e-6))
        ax.plot(pm[km], zm[1][km], color='k', lw=1.6)
        if zlog:
            ax.set_yscale('log')
            ticks = [v for v in YLEVS if ptop * (1 - 1e-6) <= v <= 1000]
            ax.set_yticks(ticks)
            ax.set_yticklabels(['%g' % v for v in ticks], fontsize=8)
            ax.minorticks_off()
        else:
            ticks = list(range(int(np.ceil(ptop / 100.0) * 100) if ptop > 100 else 100, 1001, 100))
            ax.set_yticks(ticks)
        ax.set_ylim(1000.0, ptop)
        if lim:
            ax.set_xlim(*lim)
        ax.tick_params(labelsize=8)
        if n:
            ax.tick_params(axis='y', labelleft=False) if False else None
        _frame(ax)
        pg.text((x0 + x1) / 2, y0 - 0.45, 'Lat: %g' % la, size=11, ha='center')
        if n == 0:
            pg.text(0.22, (y0 + y1) / 2, 'Pressure (mb)', size=11, ha='center')
            pg.ov.texts[-1].set_rotation(90)
    _header(pg, exp, season_name, se, title, 5.7)
    _legend(pg, obs, nrc, 8.2, 8.7, season_name)
    return pg.save(os.path.join(outdir, 'line_%s_z.%s' % (export, season_name)))


_G = {}


def _task(t):
    export, gc, s = t
    exp, od, begdate, enddate, rgb = _G['a']
    made, errs = [], []
    fns = [lats_page] + ([z_page] if export in ZINFO else [])
    for fn in fns:
        try:
            made.append(os.path.basename(fn(exp, export, gc, s, od(s), rgb, begdate, enddate)))
        except Exception as e:
            errs.append('lcmp %s %s %s: %r' % (fn.__name__, export, s, e))
    return made, errs


def run_all(exp, seasons, outdir_for, begdate=None, enddate=None, log=print, exports=None, nproc=1):
    import multiprocessing as mp
    rgb = read_rgb()
    tl = []
    for s in seasons:
        for export, gc in EXPORTS:
            if exports and export not in exports:
                continue
            try:
                exp.locate(export, gc)
            except Exception:
                continue
            tl.append((export, gc, s))
    _G['a'] = (exp, outdir_for, begdate, enddate, rgb)
    made = []
    if nproc <= 1 or len(tl) < 2:
        res = map(_task, tl)
        pool = None
    else:
        pool = mp.get_context('fork').Pool(min(nproc, len(tl)))
        res = pool.imap_unordered(_task, tl, chunksize=1)
    for m, errs in res:
        made += m
        for e in errs:
            log('   ' + e)
    if pool:
        pool.close()
        pool.join()
    return made
