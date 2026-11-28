"""Precipitation pages of the GrADS quickplot (port of precip/precip_2 and precipz):

precip2.<SEASON>             convective+anvil, large-scale and their difference (mm/day)
precipz_<OBS>.<SEASON>       zonal mean total precipitation against an observation; total, convective, large-scale zonal means
"""
import os

import numpy as np

from . import grid
from .gencmp import Source
from .genplot import Input, grads_text, seasonal
from .gradsfiles import read_rgb
from .obs import VerificationRC, open_series, rcs_for
from .page import Page, rgb01
from .series import Season, yyyymm_label
from .levels import gnum

CLEVS = [.2, .4, .6, .8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0, 2.3, 2.6, 3.0, 3.3, 3.6, 4.0, 4.5, 5.0, 5.5, 6.0, 7.0, 8.0, 9.0, 10., 11., 12., 15.]
CCOLS = [0, 50, 42, 43, 44, 45, 46, 47, 48, 49, 39, 38, 37, 36, 35, 34, 33, 32, 31, 21, 22, 23, 24, 25, 26, 27, 28, 29]
DLEVS = [-8, -7, -6, -5, -4, -3, -2, -1, -0.5, 0.5, 1, 2, 3, 4, 5, 6, 7, 8]
DCOLS = [55, 49, 47, 45, 44, 36, 34, 33, 32, 0, 21, 22, 23, 24, 25, 26, 27, 28, 69]
RED, GREEN, BLUE = '#ff3030', '#00dc00', '#2030ff'


def _inp(src, export):
    try:
        coll, alias, scale = src.locate(export, 'MOIST')
        return Input(src.series(coll), alias, scale)
    except Exception:
        return None


class Precip:
    def __init__(self, exp, begdate=None, enddate=None):
        self.exp = exp
        self.cn, self.ls, self.an = (_inp(exp, n) for n in ('CN_PRCP', 'LS_PRCP', 'AN_PRCP'))
        self.components = None not in (self.cn, self.ls, self.an)
        if not self.components:
            raise KeyError('no precipitation components')
        ser = self.ls.series
        self.bd, self.ed = begdate or ser.first, enddate or ser.last
        self.cache = {}

    def season(self, name):
        return Season(self.ls.series, name, self.bd, self.ed)

    def fields(self, name):
        if name not in self.cache:
            s = self.season(name)
            cn, lon, lat = seasonal([self.cn], lambda a: a, s, DAY, 0)
            an, _, _ = seasonal([self.an], lambda a: a, s, DAY, 0)
            ls, _, _ = seasonal([self.ls], lambda a: a, s, DAY, 0)
            self.cache[name] = (cn + an, ls, lon, lat)
        return self.cache[name]


DAY = 86400.0


def page2(p, season_name, outdir, rgb):
    con, lsp, lon, lat = p.fields(season_name)
    dif = lsp - con
    LON, LAT = grid.LON025, grid.LAT025
    pg = Page()
    cols = [rgb01(rgb, i) for i in CCOLS]
    dcols = [rgb01(rgb, i) for i in DCOLS]
    pg.map_panel('top', LON, LAT, grid.to_plot_grid(con, lon, lat), CLEVS, cols)
    pg.map_panel('mid', LON, LAT, grid.to_plot_grid(lsp, lon, lat), CLEVS, cols)
    pg.map_panel('bot', LON, LAT, grid.to_plot_grid(dif, lon, lat), DLEVS, dcols)
    pg.vbar(CLEVS, cols, xmid=7.75, ymid=5.5, scaley=1.0, snum=0.8)
    pg.hbar(DLEVS, dcols, snum=0.55)
    for y, a in ((10.0, con), (6.6, lsp), (3.2, dif)):
        m, s = grid.aave_native(a, lat)
        pg.text(0.52, y, 'Mean: ' + gnum(m), size=6, ha='center')
        pg.text(0.52, y - 0.2, 'Std: ' + gnum(s), size=6, ha='center')
    pg.text(4.25, 10.9, '%s  (%s)' % (p.exp.expdsc, season_name), size=8.6, ha='center', weight='bold')
    pg.text(4.25, 10.64, 'Convective + Anvil Precipitation (mm/day)', size=8.6, ha='center', weight='bold')
    pg.text(4.25, 7.23, 'Large-Scale Precipitation (mm/day)', size=8.6, ha='center', weight='bold')
    pg.text(4.25, 3.82, 'Large-Scale minus Convective  (mm/day)', size=8.6, ha='center', weight='bold')
    return pg.save(os.path.join(outdir, 'precip2.%s' % season_name))


def _zmean(a):
    with np.errstate(all='ignore'):
        return np.nanmean(a, axis=1)


def _legend(pg, box, entries):
    from matplotlib.patches import Rectangle
    x0, y0, x1, y1 = box
    pg.ov.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="white", ec="#555555", lw=0.8, zorder=1))
    n = len(entries)
    for k, (col, lw, txt) in enumerate(entries):
        y = y1 - (k + 1) * (y1 - y0) / (n + 1)
        pg.ov.plot([x0 + 0.25, x0 + 0.75], [y, y], color=col, lw=lw, zorder=2)
        pg.text(x0 + 0.95, y, txt, size=7)


def _axes(pg, box):
    x0, y0, x1, y1 = box
    ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
    ax.set_xlim(-90, 90)
    ax.set_xticks(range(-90, 91, 30))
    ax.set_xticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=8)
    ax.tick_params(length=3, width=0.8, labelsize=8)
    for s in ax.spines.values():
        s.set_linewidth(0.9)
    return ax


def pagez(p, rc, season_name, outdir):
    e = rc.find('TPREC', 'MOIST')
    fname, ftype, var, scale = e
    ser = open_series(rc.path_of(fname), ftype)
    from .gencmp import safe_num
    sc = safe_num(scale)
    so = Season(ser, season_name, ser.first, ser.last)
    obs, olon, olat = seasonal([Input(ser, var, scale)], lambda a: a, so, 1.0, 0)
    con, lsp, lon, lat = p.fields(season_name)
    tot = con + lsp
    se = p.season(season_name)
    pg = Page()
    top = _axes(pg, (1.9, 6.05, 8.0, 10.04))
    top.plot(olat, _zmean(obs), color='k', lw=1.5)
    top.plot(lat, _zmean(tot), color=BLUE, lw=1.0)
    top.set_ylim(0, 8)
    from matplotlib.ticker import FormatStrFormatter
    top.yaxis.set_major_formatter(FormatStrFormatter('%.1f'))
    _legend(pg, (2.26, 9.27, 4.24, 9.94), [(BLUE, 1.2, 'Experiment'), ('k', 1.4, rc.obsnam)])
    bot = _axes(pg, (1.9, 0.76, 8.0, 4.76))
    zt, zc, zl = _zmean(tot), _zmean(con), _zmean(lsp)
    lim = 8
    mx = float(np.nanmax(zt))
    if mx > lim:
        lim = 10
    if mx > lim:
        lim = 12
    if mx > lim:
        lim = 1.1 * mx
    bot.plot(lat, zl, color=GREEN, lw=1.0)
    bot.plot(lat, zc, color=RED, lw=1.0)
    bot.plot(lat, zt, color=BLUE, lw=1.0)
    bot.set_ylim(0, lim)
    bot.yaxis.set_major_formatter(FormatStrFormatter('%.1f'))
    _legend(pg, (2.12, 3.65, 4.55, 4.67), [(BLUE, 1.0, 'Total'), (RED, 1.0, 'Convective + Anvil'), (GREEN, 1.0, 'Large-Scale')])
    pg.text(4.967, 10.8, p.exp.expdsc, size=8.6, ha='center', weight='bold')
    pg.text(4.967, 10.31, 'Total Precipitation (mm/day) vs %s  %s (%s)' % (rc.obsnam, season_name, so.count_label()), size=8.6, ha='center', weight='bold')
    pg.text(4.967, 5.08, 'Total, Convective+Anvil, Large-Scale (mm/day) %s (%s)' % (season_name, se.count_label()), size=8.6, ha='center', weight='bold')
    return pg.save(os.path.join(outdir, 'precipz_%s.%s' % (rc.obsnam, season_name)))


def run_all(exp, seasons, outdir_for, begdate=None, enddate=None, log=print):
    try:
        p = Precip(exp, begdate, enddate)
    except KeyError:
        return []
    rgb = read_rgb()
    made = []
    rcs = []
    for path in rcs_for('precip'):
        try:
            rc = VerificationRC(path)
            if rc.find('TPREC', 'MOIST') and rc.obsnam:
                rcs.append(rc)
        except Exception:
            pass
    for s in seasons:
        od = outdir_for(s)
        try:
            made.append(os.path.basename(page2(p, s, od, rgb)))
        except Exception as e:
            log('   precip2 %s: %r' % (s, e))
        for rc in rcs:
            try:
                made.append(os.path.basename(pagez(p, rc, s, od)))
            except Exception as e:
                log('   precipz %s %s: %r' % (rc.obsnam, s, e))
    return made
