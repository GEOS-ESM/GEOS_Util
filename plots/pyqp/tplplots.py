"""The template pages (maps per level, zonal means) of a whole experiment: one task per (definition, season)."""
import multiprocessing as mp
import os
import time

from .layout import plotdir
import warnings

from . import template
from .gencmp import Source
from .gradsfiles import read_rgb

_G = {}


def _init(exp_path, outdir, begdate, enddate, year):
    warnings.filterwarnings('ignore')
    _G.update(exp=Source(exp_path), out=outdir, beg=begdate, end=enddate, year=year, rgb=read_rgb(),
              reg=template.load_registry())


def _run(task):
    idx, season = task
    d = _G['reg'][idx]
    try:
        made, msgs = template.make_plots(_G['exp'], d, season, plotdir(_G['out'], _G['year'], season), _G['rgb'], _G['beg'], _G['end'])
    except Exception as e:
        return task, [], ['%s: %s' % (d.label, str(e)[:100])]
    return task, made, msgs


def run(exp_path, outdir, seasons, nproc=1, begdate=None, enddate=None, names=None, year='CLIM', log=print):
    _init(exp_path, outdir, begdate, enddate, year)
    exp = _G['exp']
    tl, skipped = [], 0
    seen = set()
    for i, d in enumerate(_G['reg']):
        if names and d.label not in names:
            continue
        key = (d.label, tuple(d.exports))
        if key in seen:
            continue
        seen.add(key)
        try:
            template.inputs_for(exp, d)
        except Exception:
            skipped += 1
            continue
        for s in seasons:
            tl.append((i, s))
    log('%d tasks (%d definitions are not in the experiment)' % (len(tl), skipped))
    t0 = time.time()
    n = ok = 0
    errors = []
    if nproc <= 1:
        it = map(_run, tl)
        pool = None
    else:
        pool = mp.get_context('fork').Pool(nproc, initializer=_init, initargs=(exp_path, outdir, begdate, enddate, year))
        it = pool.imap_unordered(_run, tl, chunksize=1)
    for task, made, msgs in it:
        n += 1
        ok += len(made)
        errors += msgs
        if n % max(1, len(tl) // 10) == 0:
            log('  %d/%d tasks, %d pages  (%.0fs)' % (n, len(tl), ok, time.time() - t0))
    if pool:
        pool.close()
        pool.join()
    log('%d pages in %.0fs, %d messages' % (ok, time.time() - t0, len(errors)))
    with open(os.path.join(outdir, 'template_messages.log'), 'w') as f:
        f.write('\n'.join(errors) + '\n')
    kinds = {}
    for e in errors:
        kinds.setdefault(e.split(': ', 1)[-1][:70], []).append(e)
    for k, v in sorted(kinds.items(), key=lambda kv: -len(kv[1]))[:15]:
        log('   %5d  %s    e.g. %s' % (len(v), k, v[0][:60]))
    return ok, errors
