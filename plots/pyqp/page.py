"""The quickplot page: three map panels (experiment, comparison, difference), colour bars, title, statistics.

Everything is placed in the 8.5 x 11 inch virtual page of GrADS (positions from genplt.gs and cbarn.gs) and the figure
is written at 753 x 1000 pixels, the size of the GIFs that gxyat made.
"""
import io
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt                      # noqa: E402
import numpy as np                                   # noqa: E402
from matplotlib.collections import LineCollection    # noqa: E402
from matplotlib.patches import Polygon, Rectangle    # noqa: E402

from .levels import gnum                             # noqa: E402

PAGE_W, PAGE_H = 8.5, 11.0
PX_W, PX_H = 753, 1000
PANEL = {'top': (1.5, 7.70, 7.0, 10.50), 'mid': (1.5, 4.30, 7.0, 7.10), 'bot': (1.5, 0.90, 7.0, 3.70)}   # x0 y0 x1 y1
BLUE, RED = '#0000e6', '#e61e1e'

_COAST = None


def coast_segments():
    """Natural Earth coastlines as lon (0..360) / lat polylines, cut where they cross the 0/360 meridian"""
    global _COAST
    if _COAST is not None:
        return _COAST
    cands = [os.environ.get('PYQP_COASTLINE', ''),
             os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'ne_110m_coastline.shp'),
             '/discover/nobackup/projects/jh_tutorials/JH_examples/JH_datafiles/Cartopy/2024/shapefiles/natural_earth/physical/ne_110m_coastline.shp',
             os.path.expanduser('~/.local/share/cartopy/shapefiles/natural_earth/physical/ne_110m_coastline.shp')]
    shp = next((c for c in cands if c and os.path.exists(c)), None)
    segs = []
    if shp:
        import cartopy.io.shapereader as shpreader
        for g in shpreader.Reader(shp).geometries():
            for line in (g.geoms if hasattr(g, 'geoms') else [g]):
                xy = np.asarray(line.coords)
                x = xy[:, 0] % 360.0
                y = xy[:, 1]
                cut = np.where(np.abs(np.diff(x)) > 180.0)[0] + 1
                for xs, ys in zip(np.split(x, cut), np.split(y, cut)):
                    if len(xs) > 1:
                        segs.append(np.column_stack([xs, ys]))
    _COAST = segs
    return segs


def trunc_label(v, ndot=2):
    """colour bar label as cbarn.gs writes it: the number cut (not rounded) after the decimal point"""
    s = '%.7g' % float(np.float32(v))
    if 'e' in s:
        s = '%.8f' % v
    off = 1 if v < 0 else 0
    dot = s.find('.', off)
    if dot < 0:
        return s
    dotloc = dot - off + 1                   # position of the '.' counted from the first digit, 1-based
    if dotloc == 2:
        keep = dotloc + ndot
    elif dotloc == 3:
        keep = dotloc + ndot - 1
    else:
        keep = dotloc
    return s[:keep + off]


class Page:
    def __init__(self, landscape=False):
        # landscape: the 11 x 8.5 inch page written at 1200 x 903 pixels
        self.W, self.H = (11.0, 8.5) if landscape else (PAGE_W, PAGE_H)
        px_w, px_h = (1200, 903) if landscape else (PX_W, PX_H)
        self.fscale = (px_w / 100.0 / self.W) / (PX_W / 100.0 / PAGE_W)
        self.fig = plt.figure(figsize=(px_w / 100.0, px_h / 100.0), dpi=100)
        self.ov = self.fig.add_axes([0, 0, 1, 1], zorder=10)
        self.ov.set_xlim(0, self.W)
        self.ov.set_ylim(0, self.H)
        self.ov.axis('off')
        self.ov.patch.set_alpha(0)
        self.axes = {}

    # ---------------------------------------------------------------- text
    def text(self, x, y, s, size=7, color='black', ha='left', va='center', weight='normal'):
        self.ov.text(x, y, s, fontsize=size * self.fscale, color=color, ha=ha, va=va, weight=weight)

    # ---------------------------------------------------------------- map panels
    def map_panel(self, key, lon, lat, data, levs, rgb_cols, hatches=None):
        x0, y0, x1, y1 = PANEL[key]
        ax = self.fig.add_axes([x0 / self.W, y0 / self.H, (x1 - x0) / self.W, (y1 - y0) / self.H], zorder=1)
        self.axes[key] = ax
        ax.set_xlim(0, 360)
        ax.set_ylim(-90, 90)
        if len(levs) > 1 and not all(b > a for a, b in zip(levs, levs[1:])):
            pass                               # a constant field has no contour levels: only the frame and the coast lines
        elif len(levs) < 2:                      # one contour value: two colours (matplotlib needs two levels or more)
            ax.contourf(lon, lat, np.ma.masked_invalid(data), levels=[-1e30] + list(levs) + [1e30], colors=list(rgb_cols)[:len(levs) + 1])
        elif hatches and any(hatches):
            ax.contourf(lon, lat, np.ma.masked_invalid(data), levels=levs, colors=rgb_cols, extend='both', hatches=hatches)
        else:
            ax.contourf(lon, lat, np.ma.masked_invalid(data), levels=levs, colors=rgb_cols, extend='both')
        ax.add_collection(LineCollection(coast_segments(), colors='black', linewidths=1.0))
        ax.set_xticks(range(0, 361, 60))
        ax.set_xticklabels(['0', '60E', '120E', '180', '120W', '60W', '0'], fontsize=7)
        ax.set_yticks(range(-90, 91, 30))
        ax.set_yticklabels(['90S', '60S', '30S', 'EQ', '30N', '60N', '90N'], fontsize=7)
        ax.tick_params(length=2.5, width=0.8, pad=2)
        for s in ax.spines.values():
            s.set_linewidth(0.9)
        return ax

    # ---------------------------------------------------------------- colour bars (cbarn.gs)
    def vbar(self, levs, rgb_cols, xmid=7.75, ymid=5.7, scaley=0.9, snum=0.8):
        n = len(rgb_cols)
        ywid = min(0.5 * scaley, self.H * 0.8 / n)
        xwid = 0.2
        xl, xr = xmid - xwid / 2, xmid + xwid / 2
        yb = ymid - ywid * n / 2
        size = 7.0 * snum / 0.8
        for k in range(n):
            yt = yb + ywid
            col = rgb_cols[k]
            if k == 0:
                self.ov.add_patch(Polygon([(xl, yt), ((xl + xr) / 2, yb), (xr, yt)], closed=True, fc=col, ec='black', lw=0.8))
            elif k == n - 1:
                self.ov.add_patch(Polygon([(xl, yb), ((xl + xr) / 2, yt), (xr, yb)], closed=True, fc=col, ec='black', lw=0.8))
            else:
                self.ov.add_patch(Rectangle((xl, yb), xwid, ywid, fc=col, ec='black', lw=0.8))
            if k < n - 1:
                self.text(xr + 0.05, yt, trunc_label(levs[k]), size=size)
            yb = yt

    def hbar(self, levs, rgb_cols, xmid=4.25, ymid=0.4, snum=0.55, xwid=None, height=0.2):
        n = len(rgb_cols)
        ywid = 0.4
        xwid = xwid or min(0.8, self.W * 0.8 / n)
        yoff = height
        xl = xmid - xwid * n / 2
        yb, yt = ymid, ymid + yoff
        size = 7.0 * snum / 0.8
        for k in range(n):
            xr = xl + xwid
            col = rgb_cols[k]
            ym = (yb + yt) / 2
            if k == 0:
                self.ov.add_patch(Polygon([(xl, ym), (xr, yb), (xr, yt)], closed=True, fc=col, ec='black', lw=0.8))
            elif k == n - 1:
                self.ov.add_patch(Polygon([(xr, ym), (xl, yb), (xl, yt)], closed=True, fc=col, ec='black', lw=0.8))
            else:
                self.ov.add_patch(Rectangle((xl, yb), xwid, yt - yb, fc=col, ec='black', lw=0.8))
            if k < n - 1:
                self.text(xr, yb - 0.05, trunc_label(levs[k]), size=size, ha='center', va='top')
            xl = xr

    # ---------------------------------------------------------------- output
    def save(self, base, ncolors=256):
        """<base>.png (palette PNG) and the symbolic link <base>.gif -> <base>.png that the web pages ask for"""
        from PIL import Image
        buf = io.BytesIO()
        self.fig.savefig(buf, format='png', dpi=100)
        plt.close(self.fig)
        buf.seek(0)
        im = Image.open(buf).convert('RGB').quantize(colors=ncolors, method=Image.MEDIANCUT, dither=Image.NONE)
        os.makedirs(os.path.dirname(os.path.abspath(base)), exist_ok=True)
        png = base + '.png'
        im.save(png, optimize=True)
        gif = base + '.gif'
        if os.path.lexists(gif):
            os.remove(gif)
        os.symlink(os.path.basename(png), gif)
        return png


def hatch_of(rgb, idxs):
    t = getattr(rgb, 'tiles', None) or {}
    return [t.get(i) for i in idxs]


def rgb01(rgb, idx):
    return tuple(c / 255.0 for c in rgb.get(idx, (170, 170, 170)))      # colours that rgbset.gs does not define are drawn grey
