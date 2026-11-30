#!/usr/bin/env python3
"""quickplot.py: Python replacement of the GrADS quickplot (pyqp)

  quickplot.py iau    -source EXPDIR -cmp MERRA2_MEANS -season JAN DEC -out OUT/EXPID -year Y2026 [-j N]
                      [-begdate YYYYMM -enddate YYYYMM] [-level L ...] [-stat BIAS STD RMS]
  quickplot.py obs    -source EXPDIR -season JAN DEC -out OUT/EXPID -year Y2026 [-j N] [-begdate YYYYMM -enddate YYYYMM]
                      [-name olr precip ...] [-cmpexp EXPDIR ...]       (genplot family: MERRA-2, ERA5, observations)
  quickplot.py template -source EXPDIR -season JAN DEC -out OUT/EXPID -year Y2026 [-j N] [-name ...]
                      (maps per level and zonal means of every field: hdiag_<EXPORT>.<GC>_<LEVEL|z>.<SEASON>)
  quickplot.py all    -source EXPDIR -season DJF JJA -out EXPDIR/plots_CLIM [-flat] [-begdate YYYYMM -enddate YYYYMM]
                      [-cmpexp EXPDIR ...] [-cintdiff ON] [-ncpus N] [-family iau obs template horiz]
                      (all plot families; -flat writes <out>/<name>.gif as the GrADS quickplot did: what gcmpost.script runs)
  quickplot.py viewer -source EXPDIR -out OUT/EXPID         (the HTML pages of the plots found under OUT/EXPID)

The plot files are written as <out>/hdiag_<STAT>_<CMP>_<EXPORT>.<GC>_<LEVEL>.<SEASON>.png with the link
.gif -> .png next to each, the names the quickplot web pages ask for.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for v in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS'):
    os.environ.setdefault(v, '1')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('iau')
    a.add_argument('-source', required=True)
    a.add_argument('-cmp', required=True)
    a.add_argument('-season', nargs='+', required=True)
    a.add_argument('-out', required=True, help='the experiment directory of the pages: <out>/<year>/<SEASON>/ gets the plots')
    a.add_argument('-year', default='CLIM', help='Y2026, CLIM, ... (default CLIM)')
    a.add_argument('-j', type=int, default=0, help='worker processes (default: half of the cores, at most 32)')
    a.add_argument('-begdate', type=int)
    a.add_argument('-enddate', type=int)
    a.add_argument('-level', nargs='+', type=float)
    a.add_argument('-stat', nargs='+', choices=['BIAS', 'STD', 'RMS'])
    a.add_argument('-nomaps', action='store_true', help='only the zonal cross sections')
    a.add_argument('-nozonal', action='store_true', help='only the maps')
    o = sub.add_parser('obs')
    o.add_argument('-source', required=True)
    o.add_argument('-season', nargs='+', required=True)
    o.add_argument('-out', required=True)
    o.add_argument('-year', default='CLIM')
    o.add_argument('-j', type=int, default=0)
    o.add_argument('-begdate', type=int)
    o.add_argument('-enddate', type=int)
    o.add_argument('-name', nargs='+', help='plot names (default: all)')
    o.add_argument('-cmpexp', nargs='*', default=[], help='other experiments to compare with')
    o.add_argument('-nomasks', action='store_true', help='skip the plots with a land or ocean mask')
    t = sub.add_parser('template')
    t.add_argument('-source', required=True)
    t.add_argument('-season', nargs='+', required=True)
    t.add_argument('-out', required=True)
    t.add_argument('-year', default='CLIM')
    t.add_argument('-j', type=int, default=0)
    t.add_argument('-begdate', type=int)
    t.add_argument('-enddate', type=int)
    t.add_argument('-name', nargs='+')
    al = sub.add_parser('all')
    al.add_argument('-source', required=True)
    al.add_argument('-season', nargs='+', required=True)
    al.add_argument('-out', required=True)
    al.add_argument('-year', default='')
    al.add_argument('-flat', action='store_true', help='plots directly in -out (the default for -year \'\')')
    al.add_argument('-j', type=int, default=0)
    al.add_argument('-ncpus', type=int, default=0, help='as the PLOT_OPTIONS of plot.rc: number of workers')
    al.add_argument('-begdate', type=int)
    al.add_argument('-enddate', type=int)
    al.add_argument('-cmpexp', nargs='*', default=[])
    al.add_argument('-cintdiff', default='ON')
    al.add_argument('-family', nargs='+', default=["iau", "obs", "template", "horiz", "quad", "gwd", "precip", "rad", "lcmp", "res", "diurnal", "qbo", "tseries"])
    hc = sub.add_parser('horiz')
    hc.add_argument('-source', required=True)
    hc.add_argument('-season', nargs='+', required=True)
    hc.add_argument('-out', required=True)
    hc.add_argument('-year', default='CLIM')
    hc.add_argument('-j', type=int, default=0)
    hc.add_argument('-begdate', type=int)
    hc.add_argument('-enddate', type=int)
    hc.add_argument('-cmpexp', nargs='*', default=[])
    qd = sub.add_parser('quad')
    qd.add_argument('-source', required=True)
    qd.add_argument('-season', nargs='+', required=True)
    qd.add_argument('-out', required=True)
    qd.add_argument('-year', default='CLIM')
    qd.add_argument('-j', type=int, default=0)
    qd.add_argument('-begdate', type=int)
    qd.add_argument('-enddate', type=int)
    qd.add_argument('-cmpexp', nargs='*', default=[])
    v = sub.add_parser('viewer')
    v.add_argument('-source', required=True)
    v.add_argument('-out', required=True)
    args, extra = ap.parse_known_args(argv)
    if extra:
        print('quickplot.py: ignored options: %s' % ' '.join(extra))

    if args.cmd == 'iau':
        from pyqp import iau
        nproc = args.j or min(32, max(1, len(os.sched_getaffinity(0)) // 2))
        beg, end = args.begdate, args.enddate
        iau.run(args.source, args.cmp, args.out, args.season, nproc, beg, end, args.level, None, args.stat, year=args.year,
                maps=not args.nomaps, zonal=not args.nozonal)
    elif args.cmd == 'obs':
        from pyqp import obsplots
        nproc = args.j or min(32, max(1, len(os.sched_getaffinity(0)) // 2))
        obsplots.run(args.source, args.out, args.season, nproc, args.begdate, args.enddate, args.name, args.cmpexp, args.year,
                     masks=not args.nomasks)
    elif args.cmd == 'template':
        from pyqp import tplplots
        nproc = args.j or min(32, max(1, len(os.sched_getaffinity(0)) // 2))
        tplplots.run(args.source, args.out, args.season, nproc, args.begdate, args.enddate, args.name, args.year)
    elif args.cmd == 'all':
        from pyqp import runall
        nproc = args.j or args.ncpus or min(32, max(1, len(os.sched_getaffinity(0)) // 2))
        cmpexps = [c.split(':')[0] for c in args.cmpexp]
        year = '' if args.flat else args.year
        tot, err = runall.run(args.source, args.out, args.season, nproc, args.begdate, args.enddate, cmpexps, year,
                              args.cintdiff.upper() != 'OFF', tuple(args.family))
    elif args.cmd == 'horiz':
        from pyqp import hcmpplots
        nproc = args.j or min(32, max(1, len(os.sched_getaffinity(0)) // 2))
        hcmpplots.run(args.source, args.out, args.season, nproc, args.begdate, args.enddate, [c.split(':')[0] for c in args.cmpexp], args.year)
    elif args.cmd == 'quad':
        from pyqp import quadplots
        nproc = args.j or min(32, max(1, len(os.sched_getaffinity(0)) // 2))
        quadplots.run(args.source, args.out, args.season, nproc, args.begdate, args.enddate, [c.split(':')[0] for c in args.cmpexp], args.year)
    elif args.cmd == 'viewer':
        from pyqp.gencmp import Source
        from pyqp.viewer import write_viewer
        exp = Source(args.source)
        man = write_viewer(args.out, exp.expid, exp.expdsc)
        print('viewer written to %s : %s' % (args.out, {y: {s: len(f) for s, f in m.items()} for y, m in man.items()}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
