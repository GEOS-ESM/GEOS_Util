"""The variance / covariance pages (quad.py) of a whole experiment against MERRA-2 and the other experiments."""
import multiprocessing as mp
import os
import time
import warnings

from . import quad
from .gencmp import Source
from .gradsfiles import PlotRC, geosutil_plots, read_rgb
from .layout import plotdir
from .obs import verification_dir

_G = {}
QUAD_SOURCES = [('MERRA2_MEANS', 'A')]


def _init(exp_path, outdir, begdate, enddate, cmpexps, year):
    warnings.filterwarnings('ignore')
    _G.update(exp=Source(exp_path), out=outdir, beg=begdate, end=enddate, year=year, rgb=read_rgb(),
              rc=PlotRC(os.path.join(geosutil_plots(), 'grads_util', 'plot.rc')), src=[])
    for path, kind in QUAD_SOURCES + [(c, 'M') for c in cmpexps]:
        p = path if os.path.isabs(path) else os.path.join(verification_dir(), path)
        try:
            _G['src'].append((Source(p), kind))
        except Exception as e:
            print('comparison %s is not available: %r' % (path, e))


def _run(task):
    what, spec, arg, season = task
    done, errs = [], []
    exp = _G['exp']
    outdir = plotdir(_G['out'], _G['year'], season)
    for src, kind in _G['src']:
        tag, desc = src.expid, src.expdsc
        try:
            if what == 'h':
                for t in ('p', 's'):
                    r = quad.horiz_page(exp, src, tag, desc, spec, arg, t, season, outdir, _G['rgb'], _G['rc'], _G['beg'], _G['end'])
                    done.append(os.path.basename(r[0]))
            elif what == 'z':
                r = quad.zonal_page(exp, src, tag, desc, spec, arg, season, outdir, _G['rgb'], _G['rc'], _G['beg'], _G['end'])
                done.append(os.path.basename(r[0]))
            else:
                r = quad.vint_page(exp, src, tag, desc, spec, season, outdir, _G['rgb'], _G['rc'], _G['beg'], _G['end'])
                done.append(os.path.basename(r[0]))
        except (KeyError, FileNotFoundError):
            pass                                        # the experiment or the comparison does not have the fields
        except Exception as e:
            errs.append('%s %s %s %s %s: %r' % (tag, what, spec, arg, season, e))
    return task, done, errs


def run(exp_path, outdir, seasons, nproc=1, begdate=None, enddate=None, cmpexps=(), year='CLIM', log=print):
    _init(exp_path, outdir, begdate, enddate, list(cmpexps), year)
    exp = _G['exp']
    horiz, zonal = quad.registry()
    tl = []

    def have(e1, e2):
        try:
            quad.Quad(exp, e1, e2)
            return True
        except Exception:
            return False
    for e1, e2, lev in horiz:
        if have(e1, e2):
            for s in seasons:
                tl.append(('h', (e1, e2), lev, s))
    for e1, e2 in zonal:
        if have(e1, e2):
            for s in seasons:
                for ptop in ('100', '1'):
                    tl.append(('z', (e1, e2), ptop, s))
                tl.append(('v', (e1, e2), None, s))
    log('%d tasks' % len(tl))
    t0 = time.time()
    n = ok = 0
    errors = []
    if nproc <= 1:
        it = map(_run, tl)
        pool = None
    else:
        pool = mp.get_context('fork').Pool(nproc, initializer=_init, initargs=(exp_path, outdir, begdate, enddate, list(cmpexps), year))
        it = pool.imap_unordered(_run, tl, chunksize=1)
    for task, done, errs in it:
        n += 1
        ok += len(done)
        errors += errs
        if n % max(1, len(tl) // 10) == 0:
            log('  %d/%d tasks, %d pages  (%.0fs)' % (n, len(tl), ok, time.time() - t0))
    if pool:
        pool.close()
        pool.join()
    log('%d pages in %.0fs, %d messages' % (ok, time.time() - t0, len(errors)))
    for e in errors[:20]:
        log('   ' + e)
    return ok, errors
