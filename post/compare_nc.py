#!/usr/bin/env python3
"""
compare_nc.py REF.nc4 NEW.nc4 [-r RTOL] [-v NAME ...]    (RTOL default 2e-5)

Compares two netCDF files variable by variable (as written by time_ave.x and time_ave.py):
variable list and order, dimensions, attributes, undef pattern, and the values
(max abs difference, max relative difference where the reference is not tiny).
Exit status 0 when everything agrees within float32 rounding.
"""
import sys
import numpy as np
import netCDF4


def main(ref, new, only, rtol=2e-5):
    a = netCDF4.Dataset(ref)
    b = netCDF4.Dataset(new)
    for d in (a, b):
        d.set_auto_maskandscale(False)
    bad = 0
    la, lb = list(a.variables), list(b.variables)
    if la != lb:
        print('VARIABLE LIST/ORDER DIFFERS')
        print('  only in ref:', [x for x in la if x not in lb][:10])
        print('  only in new:', [x for x in lb if x not in la][:10])
        print('  same order  :', [x for x in la if x in lb] == [x for x in lb if x in la])
        bad += 1
    for k in a.dimensions:
        if k not in b.dimensions or len(a.dimensions[k]) != len(b.dimensions[k]):
            print('DIM differs', k)
            bad += 1
    print('%-18s %10s %10s %9s %s' % ('variable', 'maxabs', 'maxrel', 'undef', 'attrs'))
    for name in la:
        if name not in b.variables or (only and name not in only):
            continue
        va, vb = a[name], b[name]
        if va.dimensions != vb.dimensions:
            print(name, 'DIMS differ', va.dimensions, vb.dimensions)
            bad += 1
            continue
        da, db = va[:], vb[:]
        if da.dtype.kind != 'f':
            same = np.array_equal(da, db)
            print('%-18s %s' % (name, 'identical' if same else 'DIFFERENT'))
            bad += 0 if same else 1
            continue
        ua = np.abs(da) > 1e14
        ub = np.abs(db) > 1e14
        nundef = int((ua != ub).sum())
        both = ~ua & ~ub
        diff = np.abs(da.astype(np.float64) - db.astype(np.float64))
        maxabs = float(diff[both].max()) if both.any() else 0.0
        scale = np.abs(da.astype(np.float64))
        big = both & (scale > 1e-3 * max(float(scale[both].max()) if both.any() else 1.0, 1e-30))
        maxrel = float((diff[big] / scale[big]).max()) if big.any() else 0.0
        ka = {x: va.getncattr(x) for x in va.ncattrs() if x not in ('_FillValue',)}
        kb = {x: vb.getncattr(x) for x in vb.ncattrs() if x not in ('_FillValue',)}
        adiff = [x for x in set(ka) | set(kb) if str(ka.get(x)) != str(kb.get(x))]
        flag = ''
        if nundef or maxrel > rtol:
            flag = '  <-- CHECK'
            bad += 1
        print('%-18s %10.3g %10.3g %9d %s%s' % (name, maxabs, maxrel, nundef, adiff or 'same', flag))
    for gname in ('Conventions',):
        if getattr(a, gname, None) != getattr(b, gname, None):
            print('global attribute differs:', gname)
    print('RESULT:', 'OK' if bad == 0 else '%d problem(s)' % bad)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    args = sys.argv[1:]
    only = []
    rtol = 2e-5
    if '-r' in args:
        i = args.index('-r')
        rtol = float(args[i + 1])
        del args[i:i + 2]
    if '-v' in args:
        i = args.index('-v')
        only = args[i + 1:]
        args = args[:i]
    sys.exit(main(args[0], args[1], only, rtol))
