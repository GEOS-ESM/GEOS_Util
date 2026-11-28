"""The experiment-versus-comparison pages of the genplot family for a whole experiment.

One task per (plot, season): the experiment's seasonal mean is computed once and compared with MERRA-2, ERA5 (the default
comparison datasets of quickplot), the observations of the VERIFICATION rc files of the plot and any other experiment.
"""
import multiprocessing as mp
import os
import time

from .layout import plotdir
import traceback
import warnings

from . import closeness, genplot
from .gencmp import Source
from .gradsfiles import read_rgb
from .obs import rcs_for, verification_dir

DEFAULT_CMPOPS = [('MERRA2_MEANS', 'A'), ('ERA5_Monthly', 'V')]
_G = {}


def _init(exp_path, outdir, begdate, enddate, cmpexps, year, cintdiff):
    warnings.filterwarnings('ignore')
    _G.update(exp=Source(exp_path), out=outdir, beg=begdate, end=enddate, year=year, cintdiff=cintdiff,
              rgb=read_rgb(), reg={d.key: d for d in genplot.load_registry()}, cache={}, src={}, cmpexps=cmpexps)
    for path, kind in DEFAULT_CMPOPS + [(c, 'M') for c in cmpexps]:
        p = path if os.path.isabs(path) else os.path.join(verification_dir(), path)
        try:
            _G['src'][path] = (Source(p), kind)
        except Exception as e:
            print('comparison %s is not available: %r' % (path, e))


def available(pdef, exp):
    """True when the experiment has every export of the plot"""
    try:
        genplot.model_inputs(exp, pdef)
        return True
    except Exception:
        return False


def _run(task):
    key, season = task
    import copy
    d0 = _G['reg'][key]
    exp = _G['exp']
    done, errs = [], []
    if d0.math == 'LOG':                                  # genplot makes the log plot and then the linear one
        for variant in ('LOG', None):
            d = copy.copy(d0)
            d.math = variant
            t, dn, er = _run_one(d, task, exp)
            done += dn
            errs += er
        return task, done, errs
    return _run_one(d0, task, exp)


def _run_one(d, task, exp):
    key, season = task
    done, errs = [], []
    try:
        exp_in = genplot.model_inputs(exp, d)
    except Exception as e:
        return task, done, ['%s: not in the experiment (%s)' % (key, e)]
    todo = []
    for path, (src, kind) in _G['src'].items():
        try:
            todo.append(genplot.comparison_from_source(src, d, kind))
        except Exception:
            pass
    for rcp in rcs_for(d.name):
        try:
            todo.append(genplot.comparison_from_rc(rcp, d))
        except Exception:
            pass
    outdir = plotdir(_G['out'], _G['year'], season)
    for c in todo:
        try:
            lev = 'DLEVS' if c.kind in ('A', 'OBS') else 'ALEVS'
            png, info = genplot.compare_page(d, exp_in, exp, c, season, outdir, _G['rgb'], _G['beg'], _G['end'],
                                             cintdiff=_G['cintdiff'], levtype=lev, cache=_G['cache'])
            done.append(os.path.basename(png))
        except Exception as e:
            errs.append('%s %s %s: %r' % (key, c.tag, season, e))
    # closeness of the comparison experiments to MERRA-2, ERA5 and the observations
    for c in [x for x in todo if x.kind == 'M']:
        for r in [x for x in todo if x.kind in ('A', 'V', 'OBS') and x.tag != c.tag]:
            try:
                lev = 'DLEVS'
                png, info = closeness.closeness_page(d, exp_in, exp, c, r, season, outdir, _G['rgb'], _G['beg'], _G['end'], levtype=lev)
                done.append(os.path.basename(png))
            except Exception as e:
                errs.append('%s %s closeness to %s %s: %r' % (key, c.tag, r.tag, season, e))
    return task, done, errs


def run(exp_path, outdir, seasons, nproc=1, begdate=None, enddate=None, names=None, cmpexps=(), year='CLIM', cintdiff=True,
        masks=True, log=print):
    _init(exp_path, outdir, begdate, enddate, list(cmpexps), year, cintdiff)
    reg = _G['reg']
    keys = [k for k, d in reg.items() if (names is None or k in names or d.name in names) and (masks or not (d.land or d.ocean))]
    tl = [(k, s) for k in keys for s in seasons]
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
    for e in errors[:40]:
        log('   ' + e)
    return ok, errors
