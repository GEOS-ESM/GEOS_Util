"""Monthly-mean series (the files time_ave makes) and their seasonal means.

MonthlySeries   the monthly files of one collection: {yyyymm: path}
Season          which calendar months, the Actual / Climatology rule, and the number of seasons counted
seasonal_mean   mean over the years of the monthly means of a function of the stored fields, at one level
"""
import glob
import os
import re

import numpy as np
import netCDF4

from .gradsfiles import DDF, MONTHS

SEASONS = {m: [i + 1] for i, m in enumerate(MONTHS)}
SEASONS.update(DJF=[12, 1, 2], MAM=[3, 4, 5], JJA=[6, 7, 8], SON=[9, 10, 11], ANN=list(range(1, 13)))
UNDEF = 1.0e14


def yyyymm_label(yyyymm):
    return '%s %d' % (MONTHS[yyyymm % 100 - 1], yyyymm // 100)


class MonthlySeries:
    def __init__(self, files):
        self.files = {k: v for k, v in files.items() if os.path.isfile(v)}
        if not self.files:
            raise FileNotFoundError('no monthly files')
        self.keys = sorted(self.files)

    @classmethod
    def from_collection_dir(cls, directory):
        """<dir>/xdf.tabl (a descriptor with a template) if it exists, else every *.monthly.YYYYMM.* file of <dir>"""
        tabl = os.path.join(directory, 'xdf.tabl')
        if os.path.exists(tabl):
            try:
                return cls(dict(DDF(tabl).months()))
            except Exception:
                pass
        files = {}
        for f in glob.glob(os.path.join(directory, '*.monthly.??????.nc4')):
            m = re.search(r'\.monthly\.(\d{6})\.nc4$', f)
            if m and '.clim.' not in f:
                files[int(m.group(1))] = f
        return cls(files)

    @classmethod
    def from_ddf(cls, path):
        return cls(dict(DDF(path).months()))

    @property
    def first(self):
        return self.keys[0]

    @property
    def last(self):
        return self.keys[-1]

    def read(self, key, name, level):
        a, lon, lat = read_level(self.files[key], name, level)
        if lat[0] > lat[-1]:
            a, lat = a[::-1], lat[::-1].copy()
        return a, lon, lat


class Season:
    """months of a season selected from a series for a requested window

    The window is Actual when it lies inside the series (only the months of the window are used) and
    Climatology otherwise (every month of the series is used), as in the GrADS seasonal utilities.
    """

    def __init__(self, series, name, begdate, enddate):
        self.name = name
        self.cal = SEASONS[name]
        inside = series.first <= begdate and enddate <= series.last
        self.climate = 'Actual' if inside else 'Climatology'
        lo, hi = (begdate, enddate) if inside else (series.first, series.last)
        self.beg, self.end = lo, hi
        self.months = [k for k in series.keys if lo <= k <= hi and k % 100 in self.cal]
        n = len(self.months)
        div = {1: 1, 3: 3, 12: 12}[len(self.cal)]
        self.count = n / div

    def count_label(self):
        c = self.count
        return '%d' % c if abs(c - round(c)) < 1e-9 else '%.1f' % (int(c * 10) / 10.0)


def find_var(ds, name):
    """the variable of a netCDF file; GrADS names are not case sensitive"""
    if name in ds.variables:
        return ds[name]
    for k in ds.variables:
        if k.lower() == name.lower():
            return ds[k]
    raise KeyError('%s not found in %s' % (name, getattr(ds, 'filepath', lambda: '')()))


def level_index(lev, value):
    i = int(np.argmin(np.abs(np.asarray(lev) - value)))
    return i


def read_level(path, name, level, cache=None):
    """one 2-D field (lat, lon) at a pressure level (or the 2-D field when level == 0), NaN where undefined"""
    ds = netCDF4.Dataset(path)
    ds.set_auto_maskandscale(False)
    try:
        v = find_var(ds, name)
        if v.ndim == 4:
            lev = ds['lev'][:]
            k = level_index(lev, level)
            if abs(lev[k] - level) > 1e-3 * max(1.0, abs(level)):
                raise ValueError('level %g not in %s' % (level, os.path.basename(path)))
            a = v[0, k]
        else:
            a = v[0]
        lon, lat = ds['lon'][:].copy(), ds['lat'][:].copy()
        fills = [float(getattr(v, k)) for k in ('_FillValue', 'missing_value') if hasattr(v, k)]
    finally:
        ds.close()
    a = np.asarray(a, dtype=np.float64)
    a[np.abs(a) > UNDEF] = np.nan
    for f in fills:
        a[a == f] = np.nan
    return a, lon, lat


def seasonal_mean(series, season, fn, names, level):
    """mean over the calendar months of the season of the per-calendar-month means of fn(*fields)

    fn gets the fields listed in names (one 2-D array each) of ONE month and returns a 2-D array.
    """
    per_cal = []
    lon = lat = None
    for cm in season.cal:
        mm = [k for k in season.months if k % 100 == cm]
        if not mm:
            continue
        acc = None
        for k in mm:
            fields = []
            for nm in names:
                a, lon, lat = series.read(k, nm, level)
                fields.append(a)
            f = fn(*fields)
            acc = f if acc is None else acc + f
        per_cal.append(acc / len(mm))
    if not per_cal:
        raise ValueError('no months of %s in the window' % season.name)
    return np.mean(per_cal, axis=0), lon, lat
