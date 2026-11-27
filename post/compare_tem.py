#!/usr/bin/env python3
"""compare_tem.py REF.nc4 NEW.nc4 : error of every TEM_Diag variable relative to the size of the field,
and where the largest differences are (level, latitude)."""
import sys
import numpy as np
import netCDF4

a = netCDF4.Dataset(sys.argv[1])
b = netCDF4.Dataset(sys.argv[2])
lat, lev = a['lat'][:], a['lev'][:]
print('%-8s %10s %10s %10s %9s  %-s' % ('var', 'max|ref|', 'maxerr/max', 'rmserr/rms', 'n>1e-3', 'worst (lev hPa, lat)'))
for n in a.variables:
    if n in ('lon', 'lat', 'lev', 'time'):
        continue
    x = np.ma.filled(a[n][0, :, :, 0], 1e15).astype(np.float64)
    y = np.ma.filled(b[n][0, :, :, 0], 1e15).astype(np.float64)
    ux, uy = np.abs(x) > 1e14, np.abs(y) > 1e14
    nund = int((ux != uy).sum())
    ok = ~ux & ~uy
    if not ok.any():
        print('%-8s all undefined' % n)
        continue
    d = np.where(ok, np.abs(x - y), 0)
    mx = np.abs(x[ok]).max()
    rms = np.sqrt((x[ok] ** 2).mean())
    rmsd = np.sqrt((d[ok] ** 2).mean())
    big = int((d > 1e-3 * mx).sum())
    iw = np.unravel_index(np.argmax(d), d.shape)
    print('%-8s %10.3g %10.2e %10.2e %9d  lev %7.2f lat %7.2f   ref %.4g new %.4g   undef-mismatch %d'
          % (n, mx, d.max() / mx if mx else 0, rmsd / rms if rms else 0, big, lev[iw[0]], lat[iw[1]], x[iw], y[iw], nund))
