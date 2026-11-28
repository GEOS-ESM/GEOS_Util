"""Readers for the text files the GrADS quickplot is configured with.

PlotRC     grads_util/plot.rc (KEY: value; the last line with the key wins; lines starting with * are comments)
read_rgb   grads_util/rgbset.gs  ('set rgb N R G B')
DDF        GrADS data descriptor / xdf.tabl with a time template (DSET with %y4 %m2, CHSUB, TDEF)
HistoryRC  HISTORY.rc: EXPID, EXPDSC, collections and their fields
"""
import os
import re

MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']


def geosutil_plots():
    """directory of GEOS_Util/plots: $GEOSUTIL/plots if it has grads_util, else the directory that holds this package"""
    if os.environ.get('GEOSUTIL') and os.path.isdir(os.path.join(os.environ['GEOSUTIL'], 'plots', 'grads_util')):
        return os.path.join(os.environ['GEOSUTIL'], 'plots')
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class RGB(dict):
    """colour index -> (R, G, B); tiles[index] = hatch pattern for the hatched colours ('set tile' of rgbset.gs)"""
    tiles = None


HATCH = {1: '--', 2: '..', 3: '\\\\\\', 4: '||', 5: '////', 6: 'xx', 7: '++'}


def read_rgb(path=None):
    path = path or os.path.join(geosutil_plots(), 'grads_util', 'rgbset.gs')
    rgb = RGB({0: (255, 255, 255), 1: (0, 0, 0), 84: (204, 204, 204), 85: (137, 137, 137)})
    rgb.tiles = {}
    tiles = {}
    for line in open(path):
        w = line.replace("'", ' ').split()
        if len(w) >= 6 and w[0] == 'set' and w[1] == 'rgb' and w[3].lstrip('-').isdigit():
            rgb[int(w[2])] = (int(w[3]), int(w[4]), int(w[5]))
        elif len(w) >= 8 and w[0] == 'set' and w[1] == 'tile':
            tiles[int(w[2])] = (int(w[3]), int(w[7]))        # pattern, background colour
    for n, (pat, bg) in tiles.items():
        if bg in rgb:
            rgb[n] = rgb[bg]
            rgb.tiles[n] = HATCH.get(pat, '///')
    return rgb


class PlotRC:
    def __init__(self, path):
        self.d = {}
        for line in open(path):
            if line.startswith('*') or ':' not in line:
                continue
            k, v = line.split(':', 1)
            self.d[k.strip()] = v.strip()

    def get(self, *keys):
        """value of the first key that exists (None if none does)"""
        for k in keys:
            if k in self.d:
                return self.d[k]
        return None


def floats(v):
    return [float(x) for x in v.split()] if v is not None else None


def ints(v):
    return [int(x) for x in v.split()] if v is not None else None


class DDF:
    """a GrADS descriptor with a time template; gives the files of a monthly series"""

    def __init__(self, path):
        self.path = path
        self.dset = None
        self.chsub = []
        self.tdef = None
        base = os.path.dirname(os.path.abspath(path))
        for line in open(path):
            w = line.split()
            if not w:
                continue
            k = w[0].lower()
            if k == 'dset':
                self.dset = w[1]
                if self.dset.startswith('^'):
                    self.dset = os.path.join(base, self.dset[1:])
            elif k == 'chsub':
                self.chsub.append((int(w[1]), int(w[2]), w[3]))
            elif k == 'tdef':
                # 'tdef time N linear 00:00Z01JAN1980 1mo'  or  'tdef N linear 00:00Z01JAN1980 1mo'
                n = next(int(t) for t in w[1:] if t.isdigit())
                m = next(re.match(r'(\d\d):(\d\d)Z(\d\d)([A-Za-z]{3})(\d{4})', t) for t in w if re.match(r'\d\d:\d\dZ', t))
                self.tdef = (n, MONTHS.index(m.group(4).upper()) + 1, int(m.group(5)))

    def months(self):
        """[(yyyymm, path)] for every time of the descriptor"""
        n, m0, y0 = self.tdef
        out = []
        for k in range(n):
            y, m = divmod(y0 * 12 + (m0 - 1) + k, 12)
            m += 1
            name = self.dset
            sub = [s for (a, b, s) in self.chsub if a <= k + 1 <= b]
            if sub:
                name = name.replace('%ch', sub[0])
            name = name.replace('%y4', '%04d' % y).replace('%m2', '%02d' % m)
            out.append((y * 100 + m, name))
        return out


def _tokens(line):
    return [t.strip("'") for t in re.findall(r"'[^']*'|[^\s,]+", line)]


class HistoryRC:
    def __init__(self, path):
        self.path = path
        self.lines = [l.split('#')[0].rstrip() for l in open(path).read().splitlines()]
        self.expid = self.key('EXPID')
        self.expdsc = self.key('EXPDSC')
        self._fields = None

    def key(self, key):
        for l in self.lines:
            if l.strip().startswith(key + ':'):
                return l.split(':', 1)[1].strip()
        return None

    def collection_key(self, coll, key):
        pat = re.compile(r'^\s*%s\.%s:\s*(.*)$' % (re.escape(coll), re.escape(key)), re.I)
        for l in self.lines:
            m = pat.match(l)
            if m:
                return m.group(1).strip().rstrip(',').strip().strip("'")
        return None

    def fields(self):
        """{collection: [(export, gc, alias, scale)]} from the <collection>.fields tables (one row per line)"""
        if self._fields is not None:
            return self._fields
        out, coll = {}, None
        for l in self.lines:
            m = re.match(r'^\s*(\S+)\.fields:\s*(.*)$', l)
            if m:
                coll = m.group(1)
                out[coll] = []
                l = m.group(2)
            elif coll is None:
                continue
            if l.strip().startswith('::'):
                coll = None
                continue
            t = _tokens(l)
            if len(t) >= 2:
                out[coll].append(tuple((t + [None, None])[:4]))
        self._fields = out
        return out

    def find_all(self, export, gc, suffix=''):
        """(collection, alias, scale) of every collection that holds EXPORT:GC (';'-joined rows are split).
        With a suffix (EXPORT:GC:SUFFIX of the GOCART-2G plots) the variable is the alias of the row that ends with the
        suffix, else EXPORT+SUFFIX."""
        for coll, rows in self.fields().items():
            for r in rows:
                exps, gcs = r[0].split(';'), r[1].split(';')
                als = r[2].split(';') if r[2] else [None] * len(exps)
                for i, e in enumerate(exps):
                    g = gcs[i] if i < len(gcs) else gcs[0]
                    if e == export and g == gc:
                        if suffix:
                            names = [a for a in (r[2].split(';') if r[2] else []) if a.endswith(suffix)]
                            yield coll, (names[0] if names else export + suffix), (r[3] or '1') if len(r) > 3 and r[3] not in ('',) and not (r[3] or '').startswith("'") else '1'
                            continue
                        a = als[i] if i < len(als) and als[i] else e
                        yield coll, a, (r[3] or '1')

    def find(self, export, gc):
        """(collection, alias, scale) of the first collection that holds EXPORT:GC"""
        return next(self.find_all(export, gc), None)
