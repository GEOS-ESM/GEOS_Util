"""Time series of global means of the monthly files: PS_TIME_SERIES.gif and RAD_TIME_SERIES.gif (port of tseries/ps and
tseries/rad).  They are written to <out> (or <out>/<year>) and not to a season directory."""
import datetime
import os

import numpy as np

from .gencmp import safe_num
from .page import Page
from .series import MONTHS

GRAV = 9.80665


def area_mean(a, lat):
    w = np.cos(np.deg2rad(lat))[:, None] * np.ones((1, a.shape[1]))
    ok = np.isfinite(a)
    return float((a[ok] * w[ok]).sum() / w[ok].sum()) if ok.any() else float('nan')


def global_series(src, export, gc, keys=None):
    coll, alias, scale = src.locate(export, gc)
    ser = src.series(coll)
    s = safe_num(scale)
    out = {}
    for k in ser.keys:
        a, lon, lat = ser.read(k, alias, 0)
        out[k] = area_mean(a * s, lat)
    return out


def _dates(keys):
    return [datetime.date(k // 100, k % 100, 1) for k in keys]


def _xaxis(ax, dates, fs):
    import matplotlib.dates as md
    d0, d1 = dates[0], dates[-1]
    span = (d1 - d0).days
    ax.set_xlim(d0, d1)
    if span <= 130:
        step = max(1, int(round(span / 6.0 / 5.0)) * 5) if span > 30 else 5
        ticks = [d0 + datetime.timedelta(days=i) for i in range(0, span + 1, step) if i <= span - step / 2.0]
        ticks.append(d1)
        labels = ['%d%s' % (t.day, MONTHS[t.month - 1]) for t in ticks]
    else:
        years = (d1 - d0).days / 365.25
        ystep = 1 if years <= 8 else 2 if years <= 16 else 5 if years <= 40 else 10
        ticks = [datetime.date(y, 1, 1) for y in range(d0.year + (0 if d0.month == 1 else 1), d1.year + 1, ystep)]
        if not ticks:
            ticks = [d0, d1]
        labels = ['%d' % t.year for t in ticks]
    ax.set_xticks([md.date2num(t) for t in ticks])
    ax.set_xticklabels([l + ('\n%d' % t.year if span <= 130 and (i == 0 or t.month == 1 and t.day == 1) else '') for i, (l, t) in enumerate(zip(labels, ticks))],
                       fontsize=fs)


def _panel(pg, box):
    x0, y0, x1, y1 = box
    ax = pg.fig.add_axes([x0 / pg.W, y0 / pg.H, (x1 - x0) / pg.W, (y1 - y0) / pg.H], zorder=1)
    ax.grid(True, linestyle=':', color='#999999', linewidth=0.8)
    for s in ax.spines.values():
        s.set_linewidth(1.2)
    ax.tick_params(length=3, width=0.9)
    return ax


def ps_page(exp, outdir):
    """total surface pressure and its dry and wet parts"""
    try:
        total = global_series(exp, 'MASS', 'AGCM')
        total = {k: v * GRAV + 1.0 for k, v in total.items()}            # MASS*grav + 1 (the script's make_ts function), in Pa
    except Exception:
        total = global_series(exp, 'PS', 'DYN')
    wet = {}
    for ex in ('TQV', 'TQL', 'TQI'):
        try:
            s = global_series(exp, ex, 'AGCM')
        except Exception:
            if ex == 'TQV':
                raise
            continue
        for k, v in s.items():
            wet[k] = wet.get(k, 0.0) + v
    keys = sorted(set(total) & set(wet))
    if len(keys) < 2:
        raise ValueError('a time series needs two months or more')
    dates = _dates(keys)
    qtot = np.array([total[k] / 100.0 for k in keys])
    qwet = np.array([wet[k] * GRAV / 100.0 for k in keys])
    qdry = qtot - qwet
    pg = Page(landscape=True)
    fs = 7.5 * pg.fscale

    def span(a):
        ave = a.mean()
        d = max(a.max() - ave, ave - a.min())
        return ave, 2 * d
    tave, tdif = span(qtot)
    dave, ddif = span(qdry)
    wave = qwet.mean()
    ddif = max(ddif, tdif, 1e-9)
    ax1 = _panel(pg, (1.47, 4.76, 10.5, 7.65))
    ax1.plot(dates, qtot, 'k', lw=1.0)
    ax1.axhline(tave, color='k', lw=0.6)
    ax1.set_ylim(tave - 0.6 * ddif, tave + 0.6 * ddif)
    ax1.tick_params(labelsize=fs)
    _xaxis(ax1, dates, fs)
    ax1.yaxis.set_major_formatter(__import__('matplotlib.ticker', fromlist=['FormatStrFormatter']).FormatStrFormatter('%.2f'))
    ax2 = _panel(pg, (1.47, 0.76, 10.5, 3.74))
    ax2.plot(dates, qdry, color='#1030ff', lw=1.6)
    ax2.axhline(dave, color='#1030ff', lw=0.8)
    ax2.set_ylim(dave - 0.6 * ddif, dave + 0.6 * ddif)
    ax2.tick_params(axis='y', colors='#1030ff', labelsize=fs)
    ax2.yaxis.set_major_formatter(__import__('matplotlib.ticker', fromlist=['FormatStrFormatter']).FormatStrFormatter('%.2f'))
    _xaxis(ax2, dates, fs)
    ax3 = ax2.twinx()
    ax3.plot(dates, qwet, color='#ff3030', lw=1.0)
    ax3.axhline(wave, color='#ff3030', lw=0.6)
    ax3.set_ylim(wave - 0.6 * ddif, wave + 0.6 * ddif)
    ax3.tick_params(axis='y', colors='#ff3030', labelsize=fs)
    ax3.yaxis.set_major_formatter(__import__('matplotlib.ticker', fromlist=['FormatStrFormatter']).FormatStrFormatter('%.2f'))
    # labels of the means at the left
    def ypos(ax, v):
        lo, hi = ax.get_ylim()
        b, t = ax.get_position().y0 * pg.H, ax.get_position().y1 * pg.H
        return b + (v - lo) / (hi - lo) * (t - b)
    pg.text(1.4, ypos(ax1, tave), '%.6g' % tave, size=6.5, ha='right')
    pg.text(1.4, ypos(ax2, dave), '%.6g' % dave, size=6.5, ha='right', color='#1030ff')
    yw = ypos(ax3, wave)
    yd = ypos(ax2, dave)
    if abs(yw - yd) < 0.2:
        yw = yd - 0.2 if yd >= yw else yd + 0.2
    pg.text(1.4, yw, '%.6g' % wave, size=6.5, ha='right', color='#ff3030')
    months = len(keys)
    trend = (qdry[-1] - qdry[0]) / months * 12 * 10
    pg.text(6.15, 0.23, 'Dry Mass Trend: %.3f (mb/decade)' % trend, size=9, ha='center')
    pg.text(6.15, 8.25, '%s: %s' % (exp.expid, exp.expdsc), size=10, ha='center')
    pg.text(6.15, 7.95, 'Globally Integrated Total (Dry + QV+QL+QI) Surface Pressure (mb)', size=10.5, ha='center')
    pg.text(6.15, 4.00, 'Dry (Blue) and Wet [QV+QL+QI] (Red) Surface Pressure (mb)', size=10.5, ha='center')
    return pg.save(os.path.join(outdir, 'PS_TIME_SERIES'))


def rad_page(exp, outdir):
    """globally averaged TOA radiation budget: outgoing longwave, net downward shortwave and their difference"""
    lw = global_series(exp, 'OLR', 'IRRAD')
    sw = global_series(exp, 'RSR', 'SOLAR')
    keys = sorted(set(lw) & set(sw))
    if len(keys) < 2:
        raise ValueError('a time series needs two months or more')
    dates = _dates(keys)
    rlw = np.array([lw[k] for k in keys])
    rsw = np.array([sw[k] for k in keys])
    net = rsw - rlw
    pg = Page(landscape=True)
    fs = 7.5 * pg.fscale
    from matplotlib.ticker import FormatStrFormatter
    mx, mn = max(rlw.max(), rsw.max()), min(rlw.min(), rsw.min())
    ave = (mx + mn) / 2
    dif = 1.1 * (mx - ave)
    ax1 = _panel(pg, (2.0, 4.26, 10.5, 7.4))
    ax1.plot(dates, rlw, color='#ff3030', lw=1.0)
    ax1.plot(dates, rsw, color='#2030ff', lw=1.0)
    ax1.axhline(rlw.mean(), color='#ff3030', lw=0.6)
    ax1.axhline(rsw.mean(), color='#2030ff', lw=0.6)
    ax1.set_ylim(ave - dif, ave + dif)
    ax1.yaxis.set_major_formatter(FormatStrFormatter('%.0f'))
    ax1.tick_params(labelsize=fs)
    _xaxis(ax1, dates, fs)
    ax2 = _panel(pg, (2.0, 0.76, 10.5, 3.74))
    ax2.plot(dates, net, color='#00e000', lw=1.0)
    ax2.axhline(net.mean(), color='#00e000', lw=0.6)
    lo, hi = net.min(), net.max()
    ax2.set_ylim(lo * 1.05, hi * 1.05)
    ax2.tick_params(labelsize=fs)
    _xaxis(ax2, dates, fs)

    def ypos(ax, v):
        lo_, hi_ = ax.get_ylim()
        b, t = ax.get_position().y0 * pg.H, ax.get_position().y1 * pg.H
        return b + (v - lo_) / (hi_ - lo_) * (t - b)
    yl, ys = ypos(ax1, rlw.mean()), ypos(ax1, rsw.mean())
    if abs(yl - ys) < 0.1:
        ys = yl + 0.1 if yl <= ys else yl - 0.1
    pg.text(1.4, yl, '%.6g' % rlw.mean(), size=6.5, ha='right', color='#ff3030')
    pg.text(1.4, ys, '%.6g' % rsw.mean(), size=6.5, ha='right', color='#2030ff')
    pg.text(1.4, ypos(ax2, net.mean()), '%.6g' % net.mean(), size=6.5, ha='right', color='#00e000')
    pg.text(6.15, 8.25, '%s: %s' % (exp.expid, exp.expdsc), size=10.5, ha='center')
    pg.text(6.15, 7.95, 'Globally Averaged TOA Radiation Budget (W/m$^2$)', size=11, ha='center')
    for x0, x1, col, txt in ((2.0, 2.5, '#ff3030', 'Outgoing LW Rad'), (4.6, 5.1, '#2030ff', 'Net Downward SW Rad'), (7.9, 8.4, '#00e000', 'Net Downward Rad')):
        pg.ov.plot([x0, x1], [7.5, 7.5], color=col, lw=1.5)
        pg.text(x1 + 0.1, 7.5, txt, size=10.5)
    return pg.save(os.path.join(outdir, 'RAD_TIME_SERIES'))


def rad_clim_page(exp, outdir):
    """the same for the climatology of the calendar months, DEC of the year before the first year to FEB of the year after"""
    lw = global_series(exp, 'OLR', 'IRRAD')
    sw = global_series(exp, 'RSR', 'SOLAR')
    keys = sorted(set(lw) & set(sw))
    y0 = keys[0] // 100

    def clim(s):
        acc = {}
        for k in keys:
            acc.setdefault(k % 100, []).append(s[k])
        return {m: float(np.mean(v)) for m, v in acc.items()}
    cl, cs = clim(lw), clim(sw)
    months = [(y0 - 1, 12)] + [(y0, m) for m in range(1, 13)] + [(y0 + 1, 1), (y0 + 1, 2)]
    dates = [datetime.date(y, m, 1) for y, m in months]
    rlw = np.array([cl.get(m, np.nan) for y, m in months])
    rsw = np.array([cs.get(m, np.nan) for y, m in months])
    net = rsw - rlw
    pg = Page(landscape=True)
    fs = 7.5 * pg.fscale
    from matplotlib.ticker import FormatStrFormatter
    import matplotlib.dates as md
    mx, mn = np.nanmax([rlw, rsw]), np.nanmin([rlw, rsw])
    ave = (mx + mn) / 2
    dif = 1.1 * (mx - ave)
    mlw, msw, mnet = float(np.nanmean(rlw[1:13])), float(np.nanmean(rsw[1:13])), float(np.nanmean(net[1:13]))
    ok = np.isfinite(rlw)
    ax1 = _panel(pg, (2.0, 4.26, 10.5, 7.4))
    ax1.plot(np.array(dates), rlw, color='#ff3030', lw=1.0)
    ax1.plot(np.array(dates), rsw, color='#2030ff', lw=1.0)
    ax1.axhline(mlw, color='#ff3030', lw=0.6)
    ax1.axhline(msw, color='#2030ff', lw=0.6)
    ax1.set_ylim(ave - dif, ave + dif)
    ax1.yaxis.set_major_formatter(FormatStrFormatter('%.0f'))
    ax2 = _panel(pg, (2.0, 0.76, 10.5, 3.74))
    ax2.plot(np.array(dates), net, color='#00e000', lw=1.0)
    ax2.axhline(mnet, color='#00e000', lw=0.6)
    lo, hi = np.nanmin(net) * 1.1, np.nanmax(net) * 1.1
    ax2.set_ylim(min(lo, hi), max(lo, hi))
    for ax in (ax1, ax2):
        ax.set_xlim(dates[0], dates[-1])
        ax.set_xticks([md.date2num(d) for d in dates])
        ax.set_xticklabels([MONTHS[d.month - 1] + ('\n%d' % d.year if i == 0 or d.month == 1 else '') for i, d in enumerate(dates)], fontsize=fs)
        ax.tick_params(axis='y', labelsize=fs)

    def ypos(ax, v):
        lo_, hi_ = ax.get_ylim()
        b, t_ = ax.get_position().y0 * pg.H, ax.get_position().y1 * pg.H
        return b + (v - lo_) / (hi_ - lo_) * (t_ - b)
    yl, ys = ypos(ax1, mlw), ypos(ax1, msw)
    if abs(yl - ys) < 0.1:
        ys = yl + 0.1 if yl <= ys else yl - 0.1
    pg.text(1.4, yl, '%.6g' % mlw, size=6.5, ha='right', color='#ff3030')
    pg.text(1.4, ys, '%.6g' % msw, size=6.5, ha='right', color='#2030ff')
    pg.text(1.4, ypos(ax2, mnet), '%.6g' % mnet, size=6.5, ha='right', color='#00e000')
    pg.text(6.15, 8.25, '%s: %s' % (exp.expid, exp.expdsc), size=10.5, ha='center')
    pg.text(6.15, 7.95, 'Globally Averaged TOA Radiation Budget (W/m$^2$)', size=11, ha='center')
    for x0, x1, col, txt in ((2.0, 2.5, '#ff3030', 'Outgoing LW Rad'), (4.6, 5.1, '#2030ff', 'Net Downward SW Rad'), (7.9, 8.4, '#00e000', 'Net Downward Rad')):
        pg.ov.plot([x0, x1], [7.5, 7.5], color=col, lw=1.5)
        pg.text(x1 + 0.1, 7.5, txt, size=10.5)
    return pg.save(os.path.join(outdir, 'RAD_TIME_SERIES_CLIM'))


def run(exp, outdir, log=print):
    os.makedirs(outdir, exist_ok=True)
    made = []
    for name, fn in (('PS', ps_page), ('RAD', rad_page), ('RAD_CLIM', rad_clim_page)):
        try:
            made.append(os.path.basename(fn(exp, outdir)))
        except Exception as e:
            log('   time series %s: %r' % (name, e))
    return made
