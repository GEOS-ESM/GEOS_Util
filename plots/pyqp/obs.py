"""Observation datasets of the VERIFICATION.<name>.rc files.

VerificationRC   one VERIFICATION.<name>.rc: OBSNAM, OBSDSC and the (EXPORT, GC) -> file, variable, scale table
GradsData        a GrADS descriptor of flat binary data (.ctl / .tabl with DSET, XDEF, YDEF, TDEF, VARS)
ObsSeries        the monthly fields of a dataset behind the same interface as MonthlySeries
rcs_for          which VERIFICATION.<name>.rc belong to a plot (the links that GEOS_Util/plots/configure makes)
"""
import glob
import os
import re

import numpy as np

from .gradsfiles import MONTHS, geosutil_plots
from .series import MonthlySeries

VERIFICATION = '/discover/nobackup/projects/gmao/share/gmao_ops/verification'


def verification_dir():
    return os.environ.get('VERIFICATION', VERIFICATION)


def _tokens(line):
    return [t.strip("'") for t in re.findall(r"'[^']*'|[^\s,]+", line)]


class VerificationRC:
    def __init__(self, path):
        self.path = path
        self.name = os.path.basename(path)[len('VERIFICATION.'):-len('.rc')]
        self.obsnam = self.obsdsc = None
        self.entries = {}          # (export, gc) -> (filename, filetype, variable, scale)
        fname = ftype = None
        in_fields = False
        for line in open(path):
            line = line.split('#')[0].rstrip()
            if not line.strip():
                continue
            s = line.strip()
            if s.startswith('OBSNAM:'):
                self.obsnam = s.split(':', 1)[1].strip()
            elif s.startswith('OBSDSC:'):
                self.obsdsc = s.split(':', 1)[1].strip()
            elif s.startswith('filename:'):
                fname = s.split(':', 1)[1].strip().strip("'")
            elif s.startswith('filetype:'):
                ftype = s.split(':', 1)[1].strip().strip("'")
            elif s.startswith('fields:'):
                in_fields = True
                s = s.split(':', 1)[1]
            if in_fields:
                if s.startswith('::'):
                    in_fields = False
                    continue
                t = _tokens(s)
                if len(t) >= 4:
                    self.entries[(t[0], t[1])] = (fname, ftype, t[2], t[3])

    def find(self, export, gc):
        return self.entries.get((export, gc))

    def path_of(self, fname):
        f = fname.replace('VERIFICATION//', '').replace('VERIFICATION/', '')
        return os.path.join(verification_dir(), f)


# ---------------------------------------------------------------------------------- the dirs of the rc files

def rcs_for(name):
    """VERIFICATION rc files that apply to the plot NAME (its own directory and the links of 'configure')"""
    base = geosutil_plots()
    if name.endswith('_cc5'):
        name = name[:-4]
    out = []
    own = glob.glob(os.path.join(base, name, 'VERIFICATION.*.rc'))
    for f in own:
        out.append(os.path.realpath(f))
    cfg = os.path.join(base, 'configure')
    if os.path.exists(cfg):
        text = open(cfg).read().replace('\\\n', ' ')
        for m in re.finditer(r'set dirs = `echo ([^`]*)`\s*foreach dir \(\$dirs\)\s*cd [^\n]*\s*if \(! -l (VERIFICATION\.[^ ]+\.rc)\)',
                             text):
            if name in m.group(1).split():
                p = os.path.join(base, 'VERIFICATION_RCS', m.group(2))
                if os.path.exists(p):
                    out.append(os.path.realpath(p))
    seen, res = set(), []
    for p in sorted(out, key=lambda x: os.path.basename(x)):
        if os.path.basename(p) not in seen:
            seen.add(os.path.basename(p))
            res.append(p)
    return res


# ---------------------------------------------------------------------------------- GrADS binary descriptors

def _parse_start(tok):
    """first time of a TDEF: 00:00Z01JAN85, 00Z01MAR2000, JAN1983, 00:00Z01jan1979 -> (year, month)"""
    m = re.search(r'(?:\d\d(?::\d\d)?Z)?(?:\d\d)?([A-Za-z]{3})(\d{2,4})$', tok)
    if not m:
        raise ValueError('time %s' % tok)
    y = int(m.group(2))
    if y < 100:
        y += 2000 if y < 50 else 1900
    return y, MONTHS.index(m.group(1).upper()) + 1


class GradsData:
    def __init__(self, path):
        self.path = path
        base = os.path.dirname(os.path.abspath(path))
        self.dset = None
        self.big = None
        self.yrev = False
        self.template = False
        self.sequential = False
        self.undef = None
        self.fileheader = self.theader = self.xyheader = 0
        self.xdef = self.ydef = None
        self.vars = []
        self.tdef = None
        self.zlevs = None
        self.zrev = False
        self._zn = 0
        invars = False
        for line in open(path):
            w = line.split()
            if not w:
                continue
            k = w[0].lower()
            if self._zn:                       # the levels of a zdef continue on the next lines
                got = []
                for x in w:
                    try:
                        got.append(float(x))
                    except ValueError:
                        break
                else:
                    self.zlevs = np.array(list(self.zlevs) + got[:self._zn - len(self.zlevs)])
                    if len(self.zlevs) >= self._zn:
                        self._zn = 0
                    continue
                self._zn = 0
            if invars:
                if k == 'endvars':
                    invars = False
                else:
                    nl = int(w[1])
                    self.vars.append((w[0], max(nl, 1)))
                continue
            if k == 'dset':
                self.dset = w[1]
                if self.dset.startswith('^'):
                    self.dset = os.path.join(base, self.dset[1:])
            elif k == 'options' or k == 'format':
                for o in (x.lower() for x in w[1:]):
                    if o == 'big_endian':
                        self.big = True
                    elif o == 'little_endian':
                        self.big = False
                    elif o == 'yrev':
                        self.yrev = True
                    elif o == 'template':
                        self.template = True
                    elif o == 'sequential':
                        self.sequential = True
                    elif o == 'zrev':
                        self.zrev = True
            elif k == 'zdef':
                n = int(w[1])
                if w[2].lower() == 'levels':
                    self.zlevs = np.array([float(x) for x in w[3:3 + n]])
                    self._zn = n if len(self.zlevs) < n else 0
                elif w[2].lower() == 'linear':
                    self.zlevs = float(w[3]) + float(w[4]) * np.arange(n)
            elif k == 'undef':
                self.undef = float(w[1])
            elif k == 'fileheader':
                self.fileheader = int(w[1])
            elif k == 'theader':
                self.theader = int(w[1])
            elif k == 'xyheader':
                self.xyheader = int(w[1])
            elif k in ('xdef', 'ydef'):
                ax = self._axis(w)
                if k == 'xdef':
                    self.xdef = ax
                else:
                    self.ydef = ax
            elif k == 'tdef':
                i = next(j for j, t in enumerate(w) if t.lower() == 'linear')
                n = int(w[i - 1])
                y0, m0 = _parse_start(w[i + 1])
                inc = w[i + 2].lower()
                mm = re.fullmatch(r'(\d+)(mo|mon|yr)', inc)
                if not mm:
                    raise ValueError('only monthly or yearly time steps are supported: %s' % inc)
                step = int(mm.group(1)) * (12 if mm.group(2) == 'yr' else 1)
                self.tdef = (n, y0, m0, step)
            elif k == 'vars':
                invars = True
        if self.dset is None or self.xdef is None or self.ydef is None or self.tdef is None:
            raise ValueError('incomplete descriptor %s' % path)
        if self.big is None:
            self.big = False
        self.nx, self.ny = len(self.xdef), len(self.ydef)

    @staticmethod
    def _axis(w):
        n = int(w[1])
        if w[2].lower() == 'linear':
            s, d = float(w[3]), float(w[4])
            return s + d * np.arange(n)
        if w[2].lower() == 'levels':
            return np.array([float(x) for x in w[3:3 + n]])
        raise ValueError('axis %s' % w[2])

    def times(self):
        """[(yyyymm, file, index of the time in the file)]"""
        n, y0, m0, step = self.tdef
        out, count = [], {}
        for k in range(n):
            y, m = divmod(y0 * 12 + (m0 - 1) + k * step, 12)
            m += 1
            name = self.dset
            if self.template:
                name = name.replace('%y4', '%04d' % y).replace('%y2', '%02d' % (y % 100)).replace('%m2', '%02d' % m)
            i = count.get(name, 0)
            count[name] = i + 1
            out.append((y * 100 + m, name, i))
        return out

    def field_bytes(self):
        return self.nx * self.ny * 4 + self.xyheader + (8 if self.sequential else 0)

    def timestep_bytes(self):
        nfield = self.field_bytes()
        return self.theader + sum(nz for _, nz in self.vars) * nfield

    def read(self, name, fname, tindex, level=0):
        off = 0
        nzv = 1
        for v, nz in self.vars:
            if v.lower() == name.lower():
                nzv = nz
                break
            off += nz
        else:
            raise KeyError('%s is not in %s' % (name, self.path))
        if self.zrev and nzv > 1:
            level = nzv - 1 - level
        pos = (self.fileheader + tindex * self.timestep_bytes() + self.theader + (off + level) * self.field_bytes()
               + self.xyheader + (4 if self.sequential else 0))
        a = np.fromfile(fname, dtype='>f4' if self.big else '<f4', count=self.nx * self.ny, offset=pos)
        a = a.astype(np.float64).reshape(self.ny, self.nx)
        if self.yrev:
            a = a[::-1]
        if self.undef is not None:
            a[np.abs(a - self.undef) <= abs(self.undef) * 1e-5] = np.nan
        a[np.abs(a) > 1e14] = np.nan
        return a


class ObsSeries:
    """monthly fields of a GrADS binary dataset: files = {yyyymm: (file, time index)} (keys, first, last as MonthlySeries)"""

    def __init__(self, gd):
        self.gd = gd
        self.files = {}
        self.where = {}
        for key, f, i in gd.times():
            if os.path.isfile(f):
                self.where[key] = (f, i)
                self.files[key] = f
        if not self.where:
            raise FileNotFoundError('no data files for %s' % gd.path)
        self.keys = sorted(self.where)

    @property
    def first(self):
        return self.keys[0]

    @property
    def last(self):
        return self.keys[-1]

    def read(self, key, name, level):
        f, i = self.where[key]
        zl = 0
        nz = dict((v.lower(), n) for v, n in self.gd.vars).get(name.lower(), 1)
        if nz > 1 and self.gd.zlevs is not None:
            zl = int(np.argmin(np.abs(self.gd.zlevs - level)))
            if abs(self.gd.zlevs[zl] - level) > 1e-3 * max(1.0, abs(level)):
                raise ValueError('level %g not in %s' % (level, self.gd.path))
        a = self.gd.read(name, f, i, zl)
        return a, self.gd.xdef.copy(), np.asarray(self.gd.ydef, dtype=np.float64)

    def levels(self, name):
        nz = dict((v.lower(), n) for v, n in self.gd.vars).get(name.lower(), 1)
        return np.asarray(self.gd.zlevs, dtype=np.float64) if nz > 1 and self.gd.zlevs is not None else np.array([0.0])


def open_series(path, ftype):
    """the series of a verification file (ftype BIN for a binary descriptor, HDF/CFIO/SDF for netCDF templates)"""
    if ftype == 'BIN':
        return ObsSeries(GradsData(path))
    if ftype in ('HDF', 'CFIO'):
        from .gradsfiles import DDF
        return MonthlySeries(dict(DDF(path).months()))
    raise NotImplementedError('file type %s (%s)' % (ftype, path))
