"""Radiation zonal-mean pages (port of rad/rad and rad_1.gs): radz (shortwave and longwave heating), radz2 (net heating), ozone.

GrADS shaded these with 'set rbrange' (its rainbow ramp); the ramp is approximated here with the same colour order.
"""
import os

import numpy as np

from .genplot import Input, grads_text
from .gradsfiles import read_rgb
from .page import Page, rgb01
from .quad import _label_boxes
from .series import Season
from .template import _ylevs, seasonal_zonal

DAY = 86400.0
STOPS = [(150, 0, 200), (40, 40, 255), (0, 130, 255), (0, 200, 255), (0, 200, 150), (0, 200, 0), (150, 220, 0), (240, 230, 60),
         (240, 160, 40), (250, 60, 40)]
ENDS = ((255, 255, 255), (255, 0, 140))
LOW = [1000, 820, 650, 500, 400, 300, 200, 140, 100, 70, 50, 40, 30, 20, 14, 10]


def rainbow(n):
    out = []
    for k in range(n):
        t = k / max(n - 1, 1) * (len(STOPS) - 1)
        i = min(int(t), len(STOPS) - 2)
        f = t - i
        out.append(tuple((STOPS[i][c] * (1 - f) + STOPS[i + 1][c] * f) / 255.0 for c in range(3)))
    return out


def rb_levels(lo, hi, cint, data):
    """levels lo+cint .. hi-cint and the colours, trimmed to the range of the data"""
    levs = [round(lo + k * cint, 10) for k in range(1, int(round((hi - lo) / cint)))]
    dmin, dmax = float(np.nanmin(data)), float(np.nanmax(data))
    keep = [v for v in levs if v >= dmin - cint and v <= dmax + cint]
    return keep


def _panel(pg, box, lat, lev, F, levs, cols, lines, ptop, ylevs, log, title, ylab=True, bar_y=None):
    x0, y0, x1, y1 = box
    ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
    keep = (lev <= 1000.0 + 1e-6) & (lev >= ptop * (1 - 1e-6))
    Fm = np.ma.masked_invalid(F[keep])
    if np.isfinite(F[keep]).any() and len(levs) > 1:
        ax.contourf(lat, lev[keep], Fm, levels=levs, colors=cols, extend='both')
        ll = [v for v in lines if abs(v) > 1e-9 and np.nanmin(F[keep]) <= v <= np.nanmax(F[keep])]
        if len(ll) > 1:
            cs = ax.contour(lat, lev[keep], Fm, levels=ll, colors='k', linewidths=0.7)
    if log:
        ax.set_yscale('log')
        ticks = [v for v in ylevs if ptop * (1 - 1e-6) <= v <= 1000]
        ax.set_yticks(ticks)
        ax.set_yticklabels(['%g' % v for v in ticks], fontsize=7)
        ax.minorticks_off()
    else:
        ticks = [v for v in range(100, 1001, 100)]
        ax.set_yticks(ticks)
        ax.set_yticklabels([str(v) for v in ticks], fontsize=7)
    ax.set_ylim(1000.0, ptop)
    ax.set_xlim(-90, 90)
    ax.set_xticks(range(-90, 91, 30))
    ax.set_xticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=7)
    ax.grid(True, linestyle=':', color='#aaaaaa', linewidth=0.7)
    ax.tick_params(length=2.5, width=0.8, pad=2)
    for s in ax.spines.values():
        s.set_linewidth(1.0)
    pg.text((x0 + x1) / 2, y1 + 0.15, title, size=9, ha='center')
    if ylab:
        pg.text(x0 - 0.5, (y0 + y1) / 2, 'Pressure (mb)', size=7, ha='center')
        pg.ov.texts[-1].set_rotation(90)
    if bar_y is not None and len(levs) > 0:
        n = len(cols)
        pg.hbar(levs, cols, xmid=(x0 + x1) / 2 - 0.05, ymid=bar_y, snum=0.5, xwid=4.4 / n, height=0.11)


BOX = {'tl': (0.73, 4.75, 5.24, 8.26), 'tr': (6.23, 4.75, 10.74, 8.26), 'bl': (0.73, 0.5, 5.24, 4.0), 'br': (6.23, 0.5, 10.74, 4.0)}


class Rad:
    def __init__(self, exp, begdate=None, enddate=None):
        self.exp = exp
        self.f = {}
        for name, gcs in (('RADSW', ('RADIATION',)), ('RADLW', ('RADIATION',)), ('O3', ('CHEMISTRY', 'DYN'))):
            for gc in gcs:
                try:
                    coll, alias, scale = exp.locate(name, gc)
                    self.f[name] = Input(exp.series(coll), alias, scale)
                    break
                except Exception:
                    pass
        if 'RADSW' not in self.f and 'RADLW' not in self.f:
            raise KeyError('no radiation heating rates')
        ref = next(iter(self.f.values()))
        self.bd, self.ed = begdate or ref.series.first, enddate or ref.series.last
        self.ref = ref
        self.cache = {}

    def season(self, name):
        return Season(self.ref.series, name, self.bd, self.ed)

    def z(self, name, season):
        key = (name, season.name)
        if key not in self.cache:
            self.cache[key] = seasonal_zonal([self.f[name]], lambda a: a, season) if name in self.f else None
        return self.cache[key]


def _header(pg, r, season_name, s):
    pg.text(5.5, 8.31, grads_text(r.exp.expdsc), size=11, ha='center')
    pg.text(5.5, 8.10, '%s (%s)' % (season_name, s.count_label()), size=11, ha='center')


def _rb(pg_cols_rgb, levs):
    n = len(levs) + 1
    cols = rainbow(n - 2) if n > 2 else [(0.5, 0.5, 1.0)]
    return [tuple(c / 255.0 for c in ENDS[0])] + cols + [tuple(c / 255.0 for c in ENDS[1])]


def radz(r, season_name, outdir, rgb):
    s = r.season(season_name)
    sw, lw = r.z('RADSW', s), r.z('RADLW', s)
    pg = Page(landscape=True)
    ptop = float(sw[1].min())
    yl = _ylevs(ptop)
    spec = [('tl', sw, 0, 16, 1.0, True, 'Heating from Shortwave Radiation (K/day)'), ('tr', lw, -16, 0, 1.0, True, 'Heating from Longwave Radiation (K/day)'),
            ('bl', sw, 0, 2, 0.2, False, 'Heating from Shortwave Radiation (K/day)'), ('br', lw, -6, 0, 0.5, False, 'Heating from Longwave Radiation (K/day)')]
    for pos, z, lo, hi, cint, log, title in spec:
        F = z[0] * DAY
        levs = rb_levels(lo, hi, cint, F[(z[1] <= 1000.0) & (z[1] >= (ptop if log else 10.0))])
        cols = _rb(None, levs)
        _panel(pg, BOX[pos], z[2], z[1], F, levs, cols, levs, ptop if log else 10.0, yl, log, title, ylab=pos in ('tl', 'bl'),
               bar_y=4.40 if pos in ('tl', 'tr') else 0.12)
    _header(pg, r, season_name, s)
    return pg.save(os.path.join(outdir, 'radz.%s' % season_name))


def radz2(r, season_name, outdir, rgb):
    s = r.season(season_name)
    sw, lw = r.z('RADSW', s), r.z('RADLW', s)
    pg = Page(landscape=True)
    ptop = float(sw[1].min())
    yl = _ylevs(ptop)
    net = (sw[0] + lw[0]) * DAY
    for pos, lo, hi, log in (('tl', -8, 4, True), ('bl', -8, 2, False)):
        sub = net[(sw[1] <= 1000.0) & (sw[1] >= (ptop if log else 10.0))]
        levs = rb_levels(lo, hi, 0.5, sub)
        _panel(pg, BOX[pos], sw[2], sw[1], net, levs, _rb(None, levs), levs, ptop if log else 10.0, yl, log, 'Net Heating from Radiation (K/day)',
               bar_y=4.40 if pos == 'tl' else 0.12)
    _header(pg, r, season_name, s)
    return pg.save(os.path.join(outdir, 'radz2.%s' % season_name))


O3_TOP = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16, 18, 20, 40, 60, 80, 100, 200, 300, 400, 500]
O3_LOW = [.01, .02, .03, .04, .05, .06, .07, .08, .09, .10, .12, .14, .16, .18, .20, .40, .60, .80, 1.0, 2.0, 3.0, 4.0, 5.0]
O3_COLS = [0, 59, 58, 57, 56, 55, 49, 47, 45, 44, 37, 36, 34, 33, 32, 31, 21, 22, 23, 24, 25, 26, 27, 28]


def ozone(r, season_name, outdir, rgb):
    if 'O3' not in r.f:
        raise KeyError('no ozone')
    s = r.season(season_name)
    z = r.z('O3', s)
    pg = Page(landscape=True)
    ptop = float(z[1].min())
    yl = _ylevs(ptop)
    F = z[0] * 1e6
    cols = [rgb01(rgb, i) for i in O3_COLS]
    _panel(pg, BOX['tl'], z[2], z[1], F, O3_TOP, cols, O3_TOP, ptop, yl, True, 'Total Ozone', bar_y=4.40)
    _panel(pg, BOX['bl'], z[2], z[1], F, O3_LOW, cols, O3_LOW, 10.0, yl, False, 'Total Ozone', bar_y=0.12)
    _header(pg, r, season_name, s)
    return pg.save(os.path.join(outdir, 'ozone.%s' % season_name))


def run_all(exp, seasons, outdir_for, begdate=None, enddate=None, log=print):
    try:
        r = Rad(exp, begdate, enddate)
    except KeyError:
        return []
    rgb = read_rgb()
    made = []
    for s in seasons:
        od = outdir_for(s)
        for fn in (radz, radz2, ozone):
            try:
                made.append(os.path.basename(fn(r, s, od, rgb)))
            except Exception as e:
                log('   rad %s %s: %r' % (fn.__name__, s, e))
    return made
