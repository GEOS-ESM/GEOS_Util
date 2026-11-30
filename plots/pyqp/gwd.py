"""Gravity-wave drag pages of the GrADS quickplot (port of gwd/gwd, gwd_1.gs, gwd_t.gs, gwd_2.gs):

gwdudtz_1 / gwdudtz_2 / gwdvdtz_1 / gwdtdtz_1   zonal-mean tendencies: total, orographic, Rayleigh, background
gwds1 / gwds2 / gwds3                          surface stress maps (shaded, vectors) and the orographic standard deviation
"""
import os

import numpy as np

from . import grid
from .gencmp import Source
from .genplot import Input, grads_text, seasonal
from .gradsfiles import read_rgb
from .genplot import landwater_mask
from .levels import DIFF_CCOLS, shades_field
from .page import Page, rgb01
from .series import Season
from .template import _ylevs, seasonal_zonal
from .quad import _label_boxes

DAY = 86400.0
STRESS = [('TAUOROX', 'GWD'), ('TAUOROY', 'GWD'), ('TAUBKGX', 'GWD'), ('TAUBKGY', 'GWD')]


def _inp(src, export, gcs):
    for gc in gcs:
        try:
            coll, alias, scale = src.locate(export, gc)
            return Input(src.series(coll), alias, scale)
        except Exception:
            continue
    return None


class GWD:
    def __init__(self, exp, begdate=None, enddate=None):
        self.exp = exp
        self.v = {n: _inp(exp, n, ('GWD',)) for n in ('DUDT', 'DUDT_ORO', 'DUDT_RAY', 'DVDT', 'DVDT_ORO', 'DVDT_RAY', 'TTMGW', 'DTDT_ORO', 'DTDT_RAY',
                                                      'TAUOROX', 'TAUOROY', 'TAUBKGX', 'TAUBKGY')}
        self.v['SGH'] = _inp(exp, 'SGH', ('AGCM', 'SUPERDYNAMICS', 'GWD'))
        if self.v['DUDT'] is None:
            raise KeyError('no GWD collection')
        ser = self.v['DUDT'].series
        self.bd, self.ed = begdate or ser.first, enddate or ser.last
        self.cache = {}

    def season(self, name):
        return Season(self.v['DUDT'].series, name, self.bd, self.ed)

    def zonal(self, name, season):
        i = self.v[name]
        if i is None:
            return None
        key = (name, season.name)
        if key not in self.cache:
            try:
                self.cache[key] = seasonal_zonal([i], lambda a: a, season)
            except Exception:
                self.cache[key] = None
        return self.cache[key]

    def map(self, name, season):
        i = self.v[name]
        if i is None:
            return None
        key = ('m', name, season.name)
        if key not in self.cache:
            try:
                self.cache[key] = seasonal([i], lambda a: a, season, 1.0, 0)
            except Exception:
                self.cache[key] = None
        return self.cache[key]


def _to_lev(zon, lev, ptop):
    return zon[(lev <= 1000.0 + 1e-6) & (lev >= ptop * (1 - 1e-6))]


def _bkg(g, season, tot, oro, ray):
    a, b, c = g.zonal(tot, season), g.zonal(oro, season), g.zonal(ray, season)
    if a is None or b is None or c is None:
        return None
    return a[0] - b[0] - c[0], a[1], a[2]


def _tend(g, season, which, comp):
    """(z[lev, lat], lev, lat) of a tendency: comp in total, oro, ray, bkg"""
    names = {'u': ('DUDT', 'DUDT_ORO', 'DUDT_RAY'), 'v': ('DVDT', 'DVDT_ORO', 'DVDT_RAY'), 't': ('TTMGW', 'DTDT_ORO', 'DTDT_RAY')}[which]
    if comp == 'bkg':
        return _bkg(g, season, *names)
    return g.zonal(names[{'total': 0, 'oro': 1, 'ray': 2}[comp]], season)


def _zaxes(pg, box, lev, lat, F, shade_levs, shade_cols, line_levs, ptop, ylevs, title, positive_split=False, xmid_bar=None, nolabel=False):
    x0, y0, x1, y1 = box
    ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
    keep = (lev <= 1000.0 + 1e-6) & (lev >= ptop * (1 - 1e-6))
    Fm = np.ma.masked_invalid(F[keep])
    if np.isfinite(F[keep]).any():
        ax.contourf(lat, lev[keep], Fm, levels=shade_levs, colors=shade_cols, extend='both')
        if line_levs:
            ll = sorted(set(line_levs))
            lo, hi = np.nanmin(F[keep]), np.nanmax(F[keep])
            ll = [v for v in ll if lo <= v <= hi]
            if len(ll) > 1:
                cs = ax.contour(lat, lev[keep], Fm, levels=ll, colors='k', linewidths=0.7)
                if not nolabel:
                    try:
                        _label_boxes(ax.clabel(cs, fontsize=6, fmt='%g', inline=False))
                    except Exception:
                        pass
    ax.set_yscale('log')
    ax.set_xlim(-90, 90)
    ax.set_ylim(1000.0, ptop)
    ticks = [v for v in ylevs if ptop * (1 - 1e-6) <= v <= 1000]
    ax.set_yticks(ticks)
    ax.set_yticklabels(['%g' % v for v in ticks], fontsize=7)
    ax.minorticks_off()
    ax.set_xticks(range(-90, 91, 30))
    ax.set_xticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=7)
    ax.tick_params(length=2.5, width=0.8, pad=2)
    for s in ax.spines.values():
        s.set_linewidth(1.0)
    return ax


# panels: (position box, title, component)
BOXES = {'tl': (0.73, 4.66, 5.24, 7.65), 'tr': (6.23, 4.66, 10.74, 7.65), 'bl': (0.73, 0.75, 5.24, 3.85), 'br': (6.23, 0.75, 10.74, 3.85)}
ORDER = [('tl', 'total'), ('tr', 'oro'), ('bl', 'bkg'), ('br', 'ray')]
TITLES = {'u': {'total': 'Total U-Wind Tendency (ORO+BKG+Rayleigh) (m/sec/day)', 'oro': 'U-Wind Tendency from Orographic GWD (m/sec/day)',
                'ray': 'U-Wind Tendency from Rayleigh Friction (m/sec/day)', 'bkg': 'U-Wind Tendency from Background GWD'},
          'v': {'total': 'Total V-Wind Tendency (ORO+BKG+Rayleigh) (m/sec/day)', 'oro': 'V-Wind Tendency from Orographic GWD (m/sec/day)',
                'ray': 'V-Wind Tendency from Rayleigh Friction (m/sec/day)', 'bkg': 'V-Wind Tendency from Background GWD'},
          't': {'total': 'Total Temperature Tendency (ORO+BKG+Rayleigh)  (K/day)', 'oro': 'Temperature Tendency from Orographic GWD (K/day)',
                'ray': 'Temperature Tendency from Rayleigh Friction (K/day)', 'bkg': 'Temperature Tendency from Background GWD (K/day)'}}
LOW = [1000, 820, 650, 500, 400, 300, 200, 140, 100, 70, 50, 40, 30, 20, 14, 10]


def tend_page(g, which, mode, season_name, outdir, rgb):
    """mode: 'full' (1000 to the model top), 'low' (1000-10 hPa, u only), 't' (temperature, shaded)"""
    season = g.season(season_name)
    rgb = type(rgb)(rgb)
    rgb[84], rgb[85] = (204, 204, 204), (137, 137, 137)
    pg = Page(landscape=True)
    ref = g.zonal('DUDT', season)
    lev = ref[1]
    ptop = float(lev.min()) if mode != 'low' else 10.0
    ylevs = LOW if mode == 'low' else _ylevs(ptop)
    if mode == 'low':
        sh, cols = [-0.1, 0.1], [rgb01(rgb, i) for i in (84, 0, 85)]
        lines = [k * 1.0 for k in range(-40, 41) if k] + [-.5, -.4, -.3, -.2, -.1, .1, .2, .3, .4, .5]
    elif which == 'u':
        sh, cols = [-0.5, 0.5], [rgb01(rgb, i) for i in (84, 0, 85)]
        lines = [k * 10.0 for k in range(-20, 21) if k] + [-5, -4, -3, -2, -1, -.5, .5, 1, 2, 3, 4, 5]
    elif which == 'v':
        sh, cols = [-0.2, 0.2], [rgb01(rgb, i) for i in (84, 0, 85)]
        lines = [float(k) for k in range(-40, 41) if k] + [-.5, -.2, .2, .5]
    else:
        sh = [-2.5, -2, -1.5, -1, -.8, -.6, -.4, -.2, -0.1, 0.1, .2, .4, .6, .8, 1, 1.5, 2, 2.5]
        cols = [rgb01(rgb, i) for i in [55, 49, 47, 45, 44, 36, 34, 33, 32, 0, 21, 22, 23, 24, 25, 26, 27, 28, 69]]
        lines = None
    for pos, comp in ORDER:
        t = _tend(g, season, which, comp)
        box = BOXES[pos]
        title_y = 7.81 if pos in ('tl', 'tr') else 4.0
        pg.text((box[0] + box[2]) / 2 if pos in ('tl', 'tr') else (box[0] + box[2]) / 2, title_y, TITLES[which][comp], size=8.5, ha='center')
        pg.text(box[0] - 0.5 if pos in ('tl', 'tr') else box[0] - 0.1, (box[1] + box[3]) / 2 if pos in ('tl', 'tr') else 1.14, 'Pressure (mb)', size=6.5, ha='center')
        pg.ov.texts[-1].set_rotation(90)
        ok = t is not None and np.isfinite(t[0]).any()
        if not ok:
            msg = 'Not Exported'
            if which in ("u", "v") and comp == "ray" and (lambda o: o is not None and np.isfinite(o[0]).any())(_tend(g, season, which, "oro")):
                msg = 'Entire Grid Undefined'
            pg.text(2.1 if pos == 'bl' else 8.25, 1.76 if msg == 'Not Exported' else 1.62, msg, size=10.5, ha='center')
            if pos in ('tl', 'tr'):
                _zaxes(pg, box, lev, ref[2], np.full_like(ref[0], np.nan), sh, cols, None, ptop, ylevs, '')
            continue
        F, lv, lt = t[0] * DAY, t[1], t[2]
        if mode == 't' or which == 't':
            F = np.where(F >= 0, F, F * 100.0)
        _zaxes(pg, box, lv, lt, F, sh, cols, lines, ptop, ylevs, '')
        if which == 't' and pos in ('tl', 'tr', 'bl', 'br'):
            xm = (box[0] + box[2]) / 2
            pg.hbar(sh, cols, xmid=xm, ymid=4.30 if pos in ('tl', 'tr') else 0.2, snum=0.5, xwid=0.24, height=0.11)
    pg.text(5.5, 8.31, grads_text(g.exp.expdsc), size=11, ha='center')
    note = '  (Note: Negative values have been multiplied by 100)' if which == 't' else ''
    pg.text(5.5, 8.10, '%s (%s)%s' % (season_name, season.count_label(), note), size=11 if not note else 8.5, ha='center', weight='bold' if note else 'normal')
    name = {('u', 'full'): 'gwdudtz_1', ('u', 'low'): 'gwdudtz_2', ('v', 'full'): 'gwdvdtz_1', ('t', 't'): 'gwdtdtz_1'}[(which, mode)]
    return pg.save(os.path.join(outdir, '%s.%s' % (name, season_name)))


# ------------------------------------------------------------------------------------------ surface stress maps
MAPBOX = {"tl": (0.37, 4.76, 5.41, 7.79), "tr": (5.87, 4.76, 10.90, 7.79), "br": (5.87, 1.06, 10.90, 3.95)}


def _panel_map(pg, box, lon, lat, F, levs, cols, rgb, vectors=None, lmask=None):
    x0, y0, x1, y1 = box
    ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
    ax.set_xlim(0, 360)
    ax.set_ylim(-90, 90)
    if lmask is not None:
        ax.contourf(grid.LON025, grid.LAT025, lmask, levels=[-1.0, 0.5, 2.0], colors=[rgb01(rgb, 92), (1, 1, 1)])
    if F is not None and np.isfinite(F).any():
        ax.contourf(lon, lat, np.ma.masked_invalid(F), levels=levs, colors=cols, extend='both')
    from matplotlib.collections import LineCollection
    from .page import coast_segments
    ax.add_collection(LineCollection(coast_segments(), colors='black', linewidths=1.2))
    ax.set_xticks(range(0, 361, 60))
    ax.set_xticklabels(['0', '60E', '120E', '180', '120W', '60W', '0'], fontsize=7)
    ax.set_yticks(range(-90, 91, 30))
    ax.set_yticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=7)
    ax.tick_params(length=2.5, width=0.8, pad=2)
    for s in ax.spines.values():
        s.set_linewidth(1.4)
    return ax


def _mag(g, season, xn, yn, fact=1.0):
    a, b = g.map(xn, season), g.map(yn, season)
    if a is None or b is None:
        return None
    return np.hypot(a[0], b[0]) * fact, a[1], a[2]


def _vec(g, season, pairs, fact=1.0):
    mx = my = None
    lon = lat = None
    for xn, yn in pairs:
        a, b = g.map(xn, season), g.map(yn, season)
        if a is None or b is None:
            return None
        mx = a[0] if mx is None else mx + a[0]
        my = b[0] if my is None else my + b[0]
        lon, lat = a[1], a[2]
    return mx * fact, my * fact, lon, lat


def stress_page(g, season_name, outdir, rgb, kind):
    """kind: 1 shaded stress + zonal mean, 2 vectors, 3 orographic standard deviation"""
    season = g.season(season_name)
    pg = Page(landscape=True)
    lm = landwater_mask()
    small = 7.0
    if kind == 3:
        panels = [('tl', 'SGH', None, 50.0, 'Orographic Stnd.Dev. for GWD (m)')]
    else:
        panels = [('tl', 'TOTAL', None, 1.0, 'Total Surface Stress from GWD (N/m²)'), ('tr', 'ORO', None, 1.0, 'Orographic Surface Stress from GWD (N/m²)'),
                  ('br', 'BKG', None, 100.0, 'Background Surface Stress from GWD (N/m² x 10⁻²)')]
    for pos, what, _, fact_or_cint, title in panels:
        box = MAPBOX[pos]
        if kind == 3:
            m = g.map('SGH', season)
            data = None if m is None else (m[0], m[1], m[2])
            cint = 50.0
        elif what == 'TOTAL':
            a, b, c, d = (g.map(n, season) for n in ('TAUOROX', 'TAUOROY', 'TAUBKGX', 'TAUBKGY'))
            data = None if None in (a, b) else (np.hypot(a[0] + (c[0] if c else 0), b[0] + (d[0] if d else 0)), a[1], a[2])
            cint = 0.01
        elif what == 'ORO':
            data = _mag(g, season, 'TAUOROX', 'TAUOROY')
            cint = 0.01
        else:
            data = _mag(g, season, 'TAUBKGX', 'TAUBKGY', 100.0)
            cint = 0.01
        if kind == 2:
            if what == 'TOTAL':
                v = _vec(g, season, [('TAUOROX', 'TAUOROY'), ('TAUBKGX', 'TAUBKGY')])
            elif what == 'ORO':
                v = _vec(g, season, [('TAUOROX', 'TAUOROY')])
            else:
                v = _vec(g, season, [('TAUBKGX', 'TAUBKGY')], 100.0)
            ax = _panel_map(pg, box, None, None, None, None, None, rgb, lmask=lm)
            if v is not None:
                u, w, lon, lat = v
                sp = np.hypot(u, w)
                u, w = np.where(sp >= 0.01, -u, np.nan), np.where(sp >= 0.01, -w, np.nan)
                lo = lon % 360.0
                o = np.argsort(lo)
                u, w, lo = u[:, o], w[:, o], lo[o]
                X, Y = np.meshgrid(lo[::2], lat[::2])
                U, W = u[::2, ::2], w[::2, ::2]
                ok = np.isfinite(U)
                ref = float(np.nanmax(np.hypot(U, W))) if ok.any() else 1.0
                ax.quiver(X[ok], Y[ok], U[ok], W[ok], angles='xy', scale_units='xy', scale=ref / 12.0 if ref else 1.0, width=0.0012, headwidth=4, color='k')
                bx = (box[0] + box[2]) / 2
                by = box[1] - 0.45 if pos != 'br' else box[1] - 0.45
                pg.ov.annotate('', xy=(bx + 0.5, by), xytext=(bx - 0.5, by), arrowprops=dict(arrowstyle='->', lw=0.8))
                pg.text(bx, by - 0.2, '%.2g' % (ref * 1.0), size=9, ha='center')
        else:
            if data is not None and np.isfinite(data[0]).any():
                dgrid = grid.to_plot_grid(data[0], data[1], data[2])
                dgrid = np.where(np.abs(dgrid) >= cint, dgrid, np.nan)
                levs, idx, _ = shades_field(0.0, 1.0, cint)
                cols = [rgb01(rgb, i) for i in idx]
                ax = _panel_map(pg, box, grid.LON025, grid.LAT025, dgrid, levs, cols, rgb, lmask=lm)
                full = grid.to_plot_grid(data[0], data[1], data[2])
                if np.isfinite(full).any() and np.nanmax(full) > cint:
                    ax.contour(grid.LON025, grid.LAT025, np.ma.masked_invalid(full), levels=[cint], colors="k", linewidths=0.5)
                pg.hbar(levs, cols, xmid=(box[0] + box[2]) / 2 - 0.05, ymid=(4.33 if pos != "br" else 0.52), snum=0.45, xwid=0.27, height=0.15)
            else:
                _panel_map(pg, box, None, None, None, None, None, rgb, lmask=lm)
                pg.text(5.5, 5.0, 'Not Exported', size=12, ha='center')
        pg.text((box[0] + box[2]) / 2 - 0.1, 4.09 if pos == "br" else 7.92, title, size=8, ha="center")
    if kind == 1:
        from .gradsfiles import floats          # noqa: F401
        zs = [g.zonal(n, season) for n in ()]
        a, b = g.map('TAUBKGX', season), g.map('TAUBKGY', season)
        x0, y0, x1, y1 = 0.99, 0.64, 4.79, 3.89
        ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
        if a is not None and b is not None:
            m = np.hypot(a[0], b[0])
            lat = a[2]
            z = np.nanmean(m, axis=1) * 1e6
            ax.plot(lat, z, color='k', lw=2.2)
        ax.axhline(0, color=rgb01(rgb, 2), lw=0.8)
        ax.set_xlim(-90, 90)
        ax.set_ylim(-50, 850)
        ax.set_xticks(range(-90, 91, 30))
        ax.set_xticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=8.5)
        ax.tick_params(labelsize=8.5)
        pg.text(2.8, 4.06, 'Zonal-Mean BKG Surface Stress from GWD (N/m² x 10⁻⁶)', size=8, ha='center')
    pg.text(5.5, 8.31, grads_text(g.exp.expdsc), size=11, ha='center')
    pg.text(5.5, 8.10, '%s (%s)' % (season_name, season.count_label()), size=11, ha='center')
    return pg.save(os.path.join(outdir, 'gwds%d.%s' % (kind, season_name)))


def run_all(exp, seasons, outdir_for, begdate=None, enddate=None, log=print):
    g = GWD(exp, begdate, enddate)
    rgb = read_rgb()
    made = []
    for s in seasons:
        od = outdir_for(s)
        for fn in (lambda: tend_page(g, 'u', 'full', s, od, rgb), lambda: tend_page(g, 'u', 'low', s, od, rgb),
                   lambda: tend_page(g, 'v', 'full', s, od, rgb), lambda: tend_page(g, 't', 't', s, od, rgb),
                   lambda: stress_page(g, s, od, rgb, 1), lambda: stress_page(g, s, od, rgb, 2), lambda: stress_page(g, s, od, rgb, 3)):
            try:
                made.append(os.path.basename(fn()))
            except Exception as e:
                log('   gwd %s: %r' % (s, e))
    return made
