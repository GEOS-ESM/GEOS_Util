#!/usr/bin/env python3
"""quickplot.py: Python replacement of the GrADS quickplot (pyqp)

  quickplot.py iau    -source EXPDIR -cmp MERRA2_MEANS -season JAN DEC -out OUT/EXPID -year Y2026 [-j N]
                      [-begdate YYYYMM -enddate YYYYMM] [-level L ...] [-stat BIAS STD RMS]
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
    v = sub.add_parser('viewer')
    v.add_argument('-source', required=True)
    v.add_argument('-out', required=True)
    args = ap.parse_args(argv)

    if args.cmd == 'iau':
        from pyqp import iau
        nproc = args.j or min(32, max(1, len(os.sched_getaffinity(0)) // 2))
        beg, end = args.begdate, args.enddate
        iau.run(args.source, args.cmp, args.out, args.season, nproc, beg, end, args.level, None, args.stat, year=args.year)
    elif args.cmd == 'viewer':
        from pyqp.gencmp import Source
        from pyqp.viewer import write_viewer
        exp = Source(args.source)
        man = write_viewer(args.out, exp.expid, exp.expdsc)
        print('viewer written to %s : %s' % (args.out, {y: {s: len(f) for s, f in m.items()} for y, m in man.items()}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
