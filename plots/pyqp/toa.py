"""TOA zonal-mean radiation against an observation (port of olr/olr_z):  toa_radz_<OBS>.<SEASON>, toa_radz_cc5_<OBS>.<SEASON>

outgoing longwave, net shortwave (all sky and clear sky) and the two cloud forcings; the cc5 variant uses OLCC5 for clear-sky longwave.
"""
import os

import numpy as np

from .gencmp import safe_num
from .genplot import Input, seasonal
from .obs import VerificationRC, open_series, rcs_for
from .page import Page
from .series import Season

NAMES = [('OLR', 'IRRAD'), ('OLC', 'IRRAD'), ('RSR', 'SOLAR'), ('RSC', 'SOLAR')]


def _model(exp, cc5):
    ins = []
    for ex, gc in ((('OLR', 'IRRAD'), (('OLCC5' if cc5 else 'OLC'), 'IRRAD'), ('RSR', 'SOLAR'), ('RSC', 'SOLAR'))):
        coll, alias, scale = exp.locate(ex, gc)
        ins.append(Input(exp.series(coll), alias, scale))
    return ins


def _obs(rc, cc5):
    ins = []
    ser_cache = {}
    for ex, gc in (('OLR', 'IRRAD'), ('OLCC5' if cc5 else 'OLC', 'IRRAD'), ('RSR', 'SOLAR'), ('RSC', 'SOLAR')):
        e = rc.find(ex, gc)
        if e is None:
            raise KeyError(ex)
        fname, ftype, var, scale = e
        if fname not in ser_cache:
            ser_cache[fname] = open_series(rc.path_of(fname), ftype)
        ins.append(Input(ser_cache[fname], var, scale))
    return ins


def _z(inputs, season):
    out = []
    lat = None
    for i in inputs:
        f, lon, lat = seasonal([i], lambda a: a, season, 1.0, 0)
        with np.errstate(all='ignore'):
            out.append(np.nanmean(f, axis=1))
    return out, lat


def _axes(pg, box, ylim):
    x0, y0, x1, y1 = box
    ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
    ax.set_xlim(-90, 90)
    ax.set_ylim(*ylim)
    ax.set_xticks(range(-90, 91, 30))
    ax.grid(True, linestyle=':', color='#999999', linewidth=0.8)
    ax.tick_params(length=3, width=0.8, labelsize=7.5)
    for s in ax.spines.values():
        s.set_linewidth(1.0)
    return ax


def _legend(pg, box, entries):
    from matplotlib.patches import Rectangle
    x0, y0, x1, y1 = box
    pg.ov.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc='white', ec='#555555', lw=0.8, zorder=1))
    n = len(entries)
    for k, (col, lw, ls, txt) in enumerate(entries):
        y = y1 - (k + 1) * (y1 - y0) / (n + 1)
        pg.ov.plot([x0 + 0.2, x0 + 0.55], [y, y], color=col, lw=lw, ls=ls, zorder=2)
        pg.text(x0 + 0.7, y, txt, size=7)


def page(exp, rc, cc5, season_name, outdir, begdate=None, enddate=None):
    mins, oins = _model(exp, cc5), _obs(rc, cc5)
    ser = mins[0].series
    sm = Season(ser, season_name, begdate or ser.first, enddate or ser.last)
    so = Season(oins[0].series, season_name, oins[0].series.first, oins[0].series.last)
    (olr_m, olc_m, sr_m, sc_m), lat_m = _z(mins, sm)
    (olr_o, olc_o, sr_o, sc_o), lat_o = _z(oins, so)
    tag = ('cc5_' if cc5 else '') + rc.obsnam
    pg = Page()
    boxes = {'tl': (1.05, 6.6, 4.24, 9.61), 'tr': (5.0, 6.6, 8.23, 9.61), 'bl': (1.05, 1.91, 4.24, 4.93), 'br': (5.0, 1.91, 8.23, 4.93)}
    BLUE = '#2030ff'

    def draw(ax, o, m, thick=True, dotted=False):
        ls = ':' if dotted else '-'
        lw = 0.9 if dotted else 1.3
        ax.plot(lat_o, o, color='k', lw=lw, ls=ls)
        ax.plot(lat_m, m, color=BLUE, lw=lw, ls=ls)
    tl = _axes(pg, boxes['tl'], (140, 320))
    draw(tl, olr_o, olr_m)
    draw(tl, olc_o, olc_m, dotted=True)
    tr = _axes(pg, boxes['tr'], (-20, 100))
    draw(tr, olc_o - olr_o, olc_m - olr_m)
    bl = _axes(pg, boxes['bl'], (-20, 500))
    draw(bl, sr_o, sr_m)
    draw(bl, sc_o, sc_m, dotted=True)
    br = _axes(pg, boxes['br'], (-20, 200))
    draw(br, sc_o - sr_o, sc_m - sr_m)
    _legend(pg, (1.79, 5.55, 3.52, 6.09), [('k', 1.8, '-', 'All  Sky'), ('k', 0.9, ':', 'Clear Sky')])
    _legend(pg, (5.72, 5.55, 7.45, 6.09), [('k', 1.0, '-', tag), (BLUE, 1.0, '-', 'Model')])
    pg.text(4.25, 10.83, exp.expdsc, size=9, ha='center', weight='bold')
    pg.text(4.25, 10.5, 'TOA Zonal Mean Radiation (W/m\u00b2) %s (%s)' % (season_name, sm.count_label()), size=9, ha='center', weight='bold')
    for x, y, t in ((2.616, 9.80, 'Outgoing Longwave Radiation'), (2.616, 5.10, 'Net TOA Shortwave Radiation'),
                    (6.625, 9.80, 'TOA Longwave Radiation Cloud Forcing'), (6.625, 5.10, 'TOA Shortwave Radiation Cloud Forcing')):
        pg.text(x, y, t, size=8.5, ha='center', weight='bold')
    return pg.save(os.path.join(outdir, 'toa_radz_%s.%s' % (tag, season_name)))


def run_all(exp, seasons, outdir_for, begdate=None, enddate=None, log=print):
    made = []
    rcs = []
    for path in rcs_for('olr'):
        try:
            rc = VerificationRC(path)
            if rc.obsnam:
                rcs.append(rc)
        except Exception:
            pass
    for s in seasons:
        od = outdir_for(s)
        for rc in rcs:
            for cc5 in (False, True):
                try:
                    made.append(os.path.basename(page(exp, rc, cc5, s, od, begdate, enddate)))
                except (KeyError, FileNotFoundError):
                    pass
                except Exception as e:
                    log('   toa_radz %s %s: %r' % (rc.obsnam, s, e))
    return made
