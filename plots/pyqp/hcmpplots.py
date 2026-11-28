"""The prognostic horizontal comparisons (horiz_<TAG>_<pname>_<LEVEL>.<SEASON>) of a whole experiment: one task per
(field, level, season) for every comparison dataset (MERRA-2, ERA5, other experiments)."""
import multiprocessing as mp
import os
import time
import warnings

from . import hcmp, zcmp
from .gencmp import Source
from .gradsfiles import PlotRC, geosutil_plots, read_rgb
from .layout import plotdir
from .obs import verification_dir
from .obsplots import DEFAULT_CMPOPS

_G = {}


def _init(exp_path, outdir, begdate, enddate, cmpexps, year, cintdiff):
    warnings.filterwarnings('ignore')
    _G.update(exp=Source(exp_path), out=outdir, beg=begdate, end=enddate, year=year, cintdiff=cintdiff, rgb=read_rgb(),
              rc=PlotRC(os.path.join(geosutil_plots(), 'grads_util', 'plot.rc')), src=[], tab=zcmp.progz_table())
    for path, kind in DEFAULT_CMPOPS + [(c, 'M') for c in cmpexps]:
        p = path if os.path.isabs(path) else os.path.join(verification_dir(), path)
        try:
            _G['src'].append((Source(p), kind))
        except Exception as e:
            print('comparison %s is not available: %r' % (path, e))


def _run(task):
    export, level, season = task
    done, errs = [], []
    for src, kind in _G['src']:
        if level == 'z':
            facm, tops = _G['tab'][export]
            for ptop, log in tops:
                try:
                    r = zcmp.zcmp_page(_G['exp'], src, kind, export, ptop, log, season, plotdir(_G['out'], _G['year'], season), _G['rgb'],
                                       _G['rc'], _G['beg'], _G['end'], _G['cintdiff'], facm=facm)
                    done.append(os.path.basename(r[0]))
                except KeyError:
                    pass
                except Exception as e:
                    errs.append('%s %s z%s%s %s: %r' % (src.expid, export, 'log' if log else '', ptop, season, e))
            continue
        try:
            r = hcmp.hcmp_page(_G['exp'], src, kind, export, level, season, plotdir(_G['out'], _G['year'], season), _G['rgb'], _G['rc'],
                               _G['beg'], _G['end'], _G['cintdiff'])
            if r:
                done.append(os.path.basename(r[0]))
        except KeyError:
            pass                                    # the comparison does not have the field
        except ValueError as e:
            if 'not in' not in str(e):              # the comparison does not have the level
                errs.append('%s %s %s %s: %r' % (src.expid, export, level, season, e))
        except Exception as e:
            errs.append('%s %s %s %s: %r' % (src.expid, export, level, season, e))
    return task, done, errs


def run(exp_path, outdir, seasons, nproc=1, begdate=None, enddate=None, cmpexps=(), year='CLIM', cintdiff=True, log=print):
    _init(exp_path, outdir, begdate, enddate, list(cmpexps), year, cintdiff)
    exp = _G['exp']
    tl = []
    for ex, gc, lev in hcmp.registry():
        if ex not in hcmp.SUPPORTED:
            continue
        try:
            exp.locate('ZLE' if ex == 'HE' else ex, hcmp.GCMAP[ex])
        except Exception:
            continue
        for s in seasons:
            tl.append((ex, lev, s))
    zdone = set()
    for ex, gc, lev in hcmp.registry():
        if ex in zcmp.SUPPORTED and ex in _G['tab'] and ex not in zdone:
            try:
                exp.locate(ex, hcmp.GCMAP[ex])
            except Exception:
                continue
            zdone.add(ex)
            for s in seasons:
                tl.append((ex, 'z', s))
    log('%d tasks' % len(tl))
    t0 = time.time()
    n = ok = 0
    errors = []
    if nproc <= 1:
        it = map(_run, tl)
        pool = None
    else:
        pool = mp.get_context('fork').Pool(nproc, initializer=_init, initargs=(exp_path, outdir, begdate, enddate, list(cmpexps), year, cintdiff))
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
