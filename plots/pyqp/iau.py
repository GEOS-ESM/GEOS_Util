"""The IAU error pages: DUDT_ANA, DVDT_ANA, DTDT_ANA, DQVDT_ANA (AGCM) at the levels of the IAU page, for the
BIAS, STD and RMS statistics, against a comparison source (MERRA-2).  Maps only here; the zonal cross sections are
a different page type."""
import multiprocessing as mp
import os
import time

from .viewer import LEVELS, PAGES

VARIABLES = [(f['export'], f['gc']) for f in PAGES['IAU_Error_Analysis']['fields'] if f['export']]
STATS = ['BIAS', 'STD', 'RMS']

_G = {}


def tasks(seasons, levels=None, variables=None, stats=None):
    """one task per (season, variable, level); the statistics of a task are made together"""
    out = []
    for s in seasons:
        for (ex, gc) in (variables or VARIABLES):
            for lev in (levels or LEVELS):
                out.append((s, ex, gc, lev, tuple(stats or STATS)))
    return out


def _init(exp_path, cmp_path, outdir, begdate, enddate, cache_size, year='CLIM'):
    from .gencmp import Source
    from .gradsfiles import PlotRC, geosutil_plots, read_rgb
    import functools
    from . import series
    gu = os.path.join(geosutil_plots(), 'grads_util')
    _G.update(exp=Source(exp_path), cmp=Source(cmp_path), rc=PlotRC(os.path.join(gu, 'plot.rc')),
              rgb=read_rgb(os.path.join(gu, 'rgbset.gs')), out=outdir, beg=begdate, end=enddate, year=year)
    # the same month files are read by the three statistics of a level
    series.read_level = functools.lru_cache(maxsize=cache_size)(series.read_level)


def _run(task):
    from .gencmp import map_page
    s, ex, gc, lev, stats = task
    done, err = [], None
    for st in stats:
        try:
            p, _ = map_page(_G['exp'], _G['cmp'], ex, gc, lev, s, st, os.path.join(_G['out'], _G['year'], s), _G['rc'], _G['rgb'],
                            begdate=_G['beg'], enddate=_G['end'], level_name='%g' % lev)
            done.append(os.path.basename(p))
        except Exception as e:                      # keep going: a missing level or field is reported at the end
            err = '%s %s:%s %s %s %s: %r' % (s, ex, gc, lev, st, 'map', e)
            break
    return task, done, err


def run(exp_path, cmp_path, outdir, seasons, nproc=1, begdate=None, enddate=None, levels=None, variables=None,
        stats=None, log=print, year='CLIM'):
    tl = tasks(seasons, levels, variables, stats)
    os.makedirs(outdir, exist_ok=True)
    t0 = time.time()
    n = ok = 0
    errors = []
    if nproc <= 1:
        _init(exp_path, cmp_path, outdir, begdate, enddate, 96, year)
        it = map(_run, tl)
        pool = None
    else:
        pool = mp.get_context('fork').Pool(nproc, initializer=_init,
                                           initargs=(exp_path, cmp_path, outdir, begdate, enddate, 96, year))
        it = pool.imap_unordered(_run, tl, chunksize=1)
    for task, done, err in it:
        n += 1
        ok += len(done)
        if err:
            errors.append(err)
        if n % max(1, len(tl) // 10) == 0:
            log('  %d/%d tasks, %d pages  (%.0fs)' % (n, len(tl), ok, time.time() - t0))
    if pool:
        pool.close()
        pool.join()
    log('%d pages in %.0fs, %d tasks with errors' % (ok, time.time() - t0, len(errors)))
    for e in errors[:10]:
        log('   ' + e)
    return ok, errors
