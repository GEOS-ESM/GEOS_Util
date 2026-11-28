"""Regridding to the 0.25 degree plot grid and area-weighted statistics (grads_util 'stats').

GrADS regrid2(..., bs_p1, ...) interpolates with Bessel's formula (the mean of the two parabolas through
three neighbouring points), in longitude and latitude.  Here Bessel is used where all 4 x 4 source points
are defined, bilinear interpolation where the 2 x 2 neighbours are, the grid value itself on a grid point,
and the point stays undefined otherwise.
"""
import numpy as np

LON025 = np.arange(0.0, 360.0, 0.25)
LAT025 = np.arange(-90.0, 90.0001, 0.25)
LON0625 = np.arange(0.0, 360.0, 0.625)           # the MERRA-2 grid of the prognostic comparisons
LAT05 = np.arange(-90.0, 90.0001, 0.5)


def _bessel_weights(t):
    """weights of the points i-1, i, i+1, i+2 for the position t in [0,1) between i and i+1"""
    wm1 = t * (t - 1) / 4
    w0 = ((1 - t * t) + (t - 1) * (t - 2) / 2) / 2
    w1 = (t * (t + 1) / 2 + t * (2 - t)) / 2
    w2 = t * (t - 1) / 4
    return wm1, w0, w1, w2


def _axis(a, x0, dx, xdst, axis, periodic):
    """Bessel and linear interpolation along one axis (uniform source grid x0 + i*dx); undefined where the
    points needed are undefined.  Returns (bessel, linear)."""
    n = a.shape[axis]
    pos = (xdst - x0) / dx
    i = np.floor(pos).astype(int)
    t = pos - i
    if not periodic:
        edge = i >= n - 1                       # the last grid point itself
        i = np.where(edge, n - 2, i)
        t = np.where(edge, 1.0, t)
    idx = np.stack([i - 1, i, i + 1, i + 2])
    if periodic:
        idx = idx % n
        no4 = np.zeros(len(xdst), dtype=bool)
    else:
        no4 = (idx[0] < 0) | (idx[3] > n - 1)   # no 4-point stencil at the boundary
        idx = np.clip(idx, 0, n - 1)
    shape = [1] * a.ndim
    shape[axis] = len(xdst)
    tt = t.reshape(shape)
    w = _bessel_weights(t)
    v = [np.take(a, idx[k], axis=axis) for k in range(4)]
    ok = [np.isfinite(x) for x in v]
    with np.errstate(invalid='ignore'):
        bess = sum(np.where(ok[k], v[k], 0.0) * w[k].reshape(shape) for k in range(4))
        lin = np.where(tt == 0.0, v[1], v[1] * (1 - tt) + v[2] * tt)
    bess = np.where(ok[0] & ok[1] & ok[2] & ok[3] & ~no4.reshape(shape), bess, np.nan)
    lin = np.where(np.where(tt == 0.0, ok[1], ok[1] & ok[2]), lin, np.nan)
    return bess, lin


def to_grid(a, lon, lat, lon_dst, lat_dst):
    """to a regular grid (undefined values stay undefined); longitudes of the destination are 0..360"""
    lon = np.asarray(lon) % 360.0
    order = np.argsort(lon)
    lon, a = lon[order], a[:, order]
    dlon, dlat = float(lon[1] - lon[0]), float(lat[1] - lat[0])
    b1, l1 = _axis(a, float(lon[0]), dlon, lon_dst, 1, True)
    bb, _ = _axis(b1, float(lat[0]), dlat, lat_dst, 0, False)
    _, ll = _axis(l1, float(lat[0]), dlat, lat_dst, 0, False)
    return np.where(np.isfinite(bb), bb, ll)


def to_plot_grid(a, lon, lat):
    """to a 0.25 degree grid, longitudes 0..359.75 (undefined values stay undefined)"""
    return to_grid(a, lon, lat, LON025, LAT025)


def weights():
    return np.cos(np.deg2rad(LAT025))[:, None] * np.ones((1, len(LON025)))


def aave(a):
    """area-weighted mean and standard deviation over the defined points (GrADS aave: the field is
    weighted with cos(lat); std = sqrt(aave(a*a) - aave(a)**2))"""
    w = weights()
    ok = np.isfinite(a)
    if not ok.any():
        return float('nan'), float('nan')
    ww = w[ok]
    mean = float((a[ok] * ww).sum() / ww.sum())
    msq = float((a[ok] ** 2 * ww).sum() / ww.sum())
    return mean, float(np.sqrt(max(msq - mean * mean, 0.0)))


def minmax(a):
    ok = np.isfinite(a)
    return (float(a[ok].min()), float(a[ok].max())) if ok.any() else (float('nan'), float('nan'))


def aave_native(a, lat):
    """area-weighted mean and standard deviation on the grid of the data itself (lat, lon), as GrADS 'stats' does"""
    w = np.cos(np.deg2rad(np.asarray(lat)))[:, None] * np.ones((1, a.shape[1]))
    ok = np.isfinite(a)
    if not ok.any():
        return float('nan'), float('nan')
    ww = w[ok]
    mean = float((a[ok] * ww).sum() / ww.sum())
    msq = float((a[ok].astype(np.float64) ** 2 * ww).sum() / ww.sum())
    return mean, float(np.sqrt(max(msq - mean * mean, 0.0)))
