"""Everything the python quickplot makes for an experiment, in one call (what the post job runs)."""
import os
import time

from .obs import verification_dir

FAMILIES = ('iau', 'obs', 'template', 'horiz', 'quad', 'gwd', 'precip', 'rad', 'lcmp', 'res', 'diurnal', 'qbo', 'tseries')


def _window(exp, begdate, enddate):
    """the first and last month of the experiment when the window is not given"""
    if begdate and enddate:
        return begdate, enddate
    for coll in ('geosgcm_prog', 'geosgcm_surf', 'geosgcm_moist'):
        try:
            ser = exp.series(coll)
            return begdate or ser.first, enddate or ser.last
        except Exception:
            continue
    return begdate, enddate


def _script_family(source, out, seasons, begdate, enddate, cmpexps, year, sub, script, label, with_expid, log):
    """families that are Python scripts of their own (residual circulation, diurnal): run per season, count the new gifs"""
    import subprocess
    import sys
    from .gencmp import Source
    from .gradsfiles import geosutil_plots
    from .layout import plotdir
    path = os.path.join(geosutil_plots(), sub, script)
    if not os.path.exists(path):
        return 0
    log('--- ' + label)
    exp = Source(source)
    begdate, enddate = _window(exp, begdate, enddate)
    if not begdate or not enddate:
        log('   no monthly files: skipped')
        return 0
    n = 0
    for s in seasons:
        od = plotdir(out, year, s)
        os.makedirs(od, exist_ok=True)
        t0 = time.time()
        cmd = [sys.executable, '-u', path, '-source', source, '-plotsdir', od, '-begdate', str(begdate), '-enddate', str(enddate), '-season', s]
        if with_expid:
            cmd += ['-expid', exp.expid]
        if cmpexps:
            cmd += ['-cmpexp'] + list(cmpexps)
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        n += len([f for f in os.listdir(od) if f.endswith('.%s.gif' % s) and os.path.getmtime(os.path.join(od, f)) >= t0 - 1])
        if r.returncode:
            log('   %s %s failed: %s' % (label, s, r.stdout[-300:].replace('\n', ' ')))
    return n


def run(source, out, seasons, nproc, begdate=None, enddate=None, cmpexps=(), year='', cintdiff=True, families=FAMILIES, log=print):
    t0 = time.time()
    total = 0
    errors = []
    if 'iau' in families:
        from . import iau
        cmp_ = os.path.join(verification_dir(), 'MERRA2_MEANS')
        log('--- IAU error pages vs MERRA-2')
        ok, err = iau.run(source, cmp_, out, seasons, nproc, begdate, enddate, year=year, log=log)
        total += ok
        errors += err
    if 'obs' in families:
        from . import obsplots
        log('--- comparisons with MERRA-2, ERA5, observations and %d experiments' % len(cmpexps))
        ok, err = obsplots.run(source, out, seasons, nproc, begdate, enddate, None, list(cmpexps), year, cintdiff=cintdiff, log=log)
        total += ok
        errors += err
    if 'template' in families:
        from . import tplplots
        log('--- maps and zonal means of every field')
        ok, err = tplplots.run(source, out, seasons, nproc, begdate, enddate, None, year, log=log)
        total += ok
        errors += err
    if 'horiz' in families:
        from . import hcmpplots
        log('--- prognostic horizontal comparisons')
        ok, err = hcmpplots.run(source, out, seasons, nproc, begdate, enddate, list(cmpexps), year, cintdiff, log=log)
        total += ok
        errors += err
    if 'quad' in families:
        from . import quadplots
        log('--- variances and covariances')
        ok, err = quadplots.run(source, out, seasons, nproc, begdate, enddate, list(cmpexps), year, log=log)
        total += ok
        errors += err
    if 'gwd' in families:
        from . import gwd
        from .gencmp import Source
        from .layout import plotdir
        log('--- gravity-wave drag pages')
        try:
            made = gwd.run_all(Source(source), seasons, lambda s: plotdir(out, year, s), begdate, enddate, log=log)
            total += len(made)
        except KeyError:
            log('   no GWD collection: skipped')
    if 'precip' in families:
        from . import precip
        from .gencmp import Source
        from .layout import plotdir
        log('--- precipitation pages')
        made = precip.run_all(Source(source), seasons, lambda s: plotdir(out, year, s), begdate, enddate, log=log)
        total += len(made)
    if 'rad' in families:
        from . import rad
        from .gencmp import Source
        from .layout import plotdir
        log('--- radiation zonal pages')
        made = rad.run_all(Source(source), seasons, lambda s: plotdir(out, year, s), begdate, enddate, log=log)
        from . import toa
        made += toa.run_all(Source(source), seasons, lambda s: plotdir(out, year, s), begdate, enddate, log=log)
        total += len(made)
    if 'lcmp' in families:
        from . import lcmp
        from .gencmp import Source
        from .layout import plotdir
        log('--- zonal-mean line plots')
        made = lcmp.run_all(Source(source), seasons, lambda s: plotdir(out, year, s), begdate, enddate, log=log, nproc=min(nproc, 7))
        total += len(made)
    for fam, sub, script, label in (('res', 'res', 'process_and_plot_residual.py', 'residual circulation (EP flux, w*)'),
                                    ('diurnal', 'diurnal', 'plot_diurnal_imerg_amp_phs.py', 'diurnal precipitation')):
        if fam in families:
            total += _script_family(source, out, seasons, begdate, enddate, cmpexps, year, sub, script, label, fam == 'res', log)
    if 'qbo' in families and year != 'CLIM':
        from . import qbo
        from .gencmp import Source
        log('--- QBO')
        made = qbo.run_all(Source(source), out if not year else os.path.join(out, year), list(cmpexps), log=log)
        total += len(made)
    if 'tseries' in families and year != 'CLIM':
        from . import tseries
        from .gencmp import Source
        log('--- time series')
        made = tseries.run(Source(source), out if not year else os.path.join(out, year), log=log)
        total += len(made)
    log('=== %d plots in %.0f s, %d messages' % (total, time.time() - t0, len(errors)))
    return total, errors
