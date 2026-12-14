#!/usr/bin/env python3
'''
Velocity Potential (CHI) & Streamfunction (PSI) Plotting Pipeline

Processes monthly outputs to produce horizontal maps at listed pressure levels.
Calculations are performed on native grids using spherical harmonics.
Datasets are then interpolated to a fixed grid for plotting.

Usage:
    Typically invoked via a wrapper shell script (run_chi_psi).
    Arguments: -source, -expid, -plotsdir, -begdate, -enddate, -season, -cmpexp
'''

import argparse
import gc
import glob
import os
import re
import sys
import traceback

import matplotlib
import numpy as np
import pygrib
import xarray as xr
from windspharm.xarray import VectorWind

# Non-interactive backend; must be set before pyplot is imported
matplotlib.use('Agg')
import cartopy.crs as ccrs
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
# Negative contour lines are dashed
plt.rcParams['contour.negative_linestyle'] = 'dashed'

# ==========================================================
# CONFIGURATION & CONSTANTS
# ==========================================================

# Prefix for every log line printed by this script
TAG = '[chi_psi] '

TARGET_LEVELS = [
    500, 400, 300, 250, 200, 150, 100, 70, 50, 30, 20, 10, 7, 5, 3, 1, 0.4]

# Fixed low-res global plotting grid (181x288, matching ecops and gdas1)
TARGET_LAT = np.linspace(-90, 90, 181)
TARGET_LON = np.linspace(-180, 178.75, 288)

# Any wind component beyond this (m/s) is not physically possible
MAX_PHYSICAL_WIND = 500.0

SEASON_MONTHS = {
    'ANN': list(range(1, 13)), 'DJF': [12, 1, 2],
    'MAM': [3, 4, 5], 'JJA': [6, 7, 8], 'SON': [9, 10, 11],
    'JAN': [1], 'FEB': [2], 'MAR': [3], 'APR': [4], 'MAY': [5],
    'JUN': [6], 'JUL': [7], 'AUG': [8], 'SEP': [9], 'OCT': [10],
    'NOV': [11], 'DEC': [12]
}

DAYS_IN_MONTH = {
    1: 31, 2: 28.25, 3: 31, 4: 30, 5: 31, 6: 30,
    7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31
}

MONTH_ABBR = {
    1: 'JAN', 2: 'FEB', 3: 'MAR', 4: 'APR', 5: 'MAY', 6: 'JUN',
    7: 'JUL', 8: 'AUG', 9: 'SEP', 10: 'OCT', 11: 'NOV', 12: 'DEC'
}

# Hard-coded non-standard verification datasets
VERIF_ROOT = '/discover/nobackup/projects/gmao/share/gmao_ops/verification'
VERIF_CONFIG = {
    'ecops': {
        'dir': os.path.join(VERIF_ROOT, 'ECMWF_OPS.NC4'),
        'glob': 'ecmwf.ana.*.nc4',
        'date_regex': r'ecmwf\.ana\.(\d{6})mm\.nc4',
        'format': 'netcdf', 'u': 'u', 'v': 'v', 'is_yearly': False
    },
    'gdas1': {
        'dir': os.path.join(VERIF_ROOT, 'NCEP_GDAS-1.NC4'),
        'glob': 'ncep_gdas.*.nc4',
        'date_regex': r'ncep_gdas\.(\d{6})mm\.nc4',
        'format': 'netcdf', 'u': 'uwnd', 'v': 'vwnd', 'is_yearly': False
    },
    'ncep': {
        'dir': os.path.join(VERIF_ROOT, 'NCEP-R2', 'pgb'),
        'glob': 'pgb.anl.*.avrg.grib',
        'date_regex': r'pgb\.anl\.(\d{6})\.avrg\.grib',
        'format': 'grib', 'u': 'UWND', 'v': 'VWND', 'is_yearly': False,
        'ctl': os.path.join(VERIF_ROOT, 'NCEP-R2',
                            'pgb.anl.197901.avrg.grib.ctl')
    },
}

# Observation datasets added only when their folder name is passed in -cmpexp.
# Keyed by that folder name; 'id' is the dataset ID used in ds_config.
CMPEXP_OBS_CONFIG = {
    'MERRA2_MEANS': {
        'id': 'MERRA-2',
        'config': {
            'dir': ('/discover/nobackup/projects/gmao/merra2/data/products'
                    '/MERRA2_all'),
            'glob': 'Y*/M*/MERRA2.instM_3d_asm_Np.*.nc4',
            'date_regex': r'MERRA2\.instM_3d_asm_Np\.(\d{6})\.nc4',
            'format': 'netcdf', 'u': 'U', 'v': 'V', 'is_yearly': False
        }
    },
    'ERA5_Monthly': {
        'id': 'ERA5',
        'config': {
            'dir': os.path.join(VERIF_ROOT, 'ERA5_Monthly'),
            'glob': '*/era5_pl.monthly.*.nc4',
            'date_regex': r'era5_pl\.monthly\.(\d{6})\.nc4',
            'format': 'netcdf', 'u': 'u', 'v': 'v', 'is_yearly': False
        }
    },
}

# ==========================================================
# PLOTTING CONSTANTS
# ==========================================================

# Full variable names for figure titles
VAR_DESCRIPTIONS = {'CHI': 'Velocity Potential', 'PSI': 'Streamfunction'}

# Cartopy map projection and gridlines
PROJECTION = ccrs.PlateCarree(central_longitude=180)  # Pacific at center
DATA_CRS = ccrs.PlateCarree()

# Figure geometry
FIGSIZE = (8.45, 11.5)
PANEL_L, PANEL_W, PANEL_H = 0.20, 0.60, 0.235
PANEL_Y = [0.670, 0.385, 0.100]
CBAR_Y, CBAR_H = 0.060, 0.015
CBAR_TICK_FONTSIZE = 8
SUPTITLE_Y, SUPTITLE_FONTSIZE = 0.96, 14
SIDEBAR_X = 0.015
SIDEBAR_TOP_GAP = 0.020
SIDEBAR_FONTSIZE = 9
MONO_FONT = ['Courier 10 Pitch', 'DejaVu Sans Mono']
FOOTER_X, FOOTER_Y, FOOTER_FONTSIZE = 0.015, 0.020, 8
CONTOUR_LEVEL_PAD = 1.05
MAX_CONTOUR_LEVELS = 50
VCBAR_GAP, VCBAR_W, VCBAR_SPAN_FRAC = 0.05, 0.02, 0.85


# ==========================================================
# STEP 1: CONFIGURATION & FILE DISCOVERY
# ==========================================================


def read_tabl(tabl):
    '''
    Returns (diag_dir, exp_id) from a .tabl file. diag_dir: the first DSET
    path up to and including /diag (None if absent). exp_id: TITLE's first
    token, else the folder just before /diag in DSET, else the DSET
    filename's text before '.inst3_3d_asm_Np' (None if none apply).
    '''
    title = dset = None
    with open(tabl) as f:
        for line in f:
            parts = line.split()
            if len(parts) < 2:
                continue
            key = parts[0].upper()
            if key == 'TITLE' and title is None:
                title = parts[1]
            elif key == 'DSET' and dset is None:
                dset = parts[1]

    diag_dir = folder = prefix = None
    if dset:
        head, sep, _ = dset.partition('/diag/')
        if sep:
            diag_dir = head + '/diag'
            folder = os.path.basename(head) or None
        pre, sep, _ = os.path.basename(dset).partition('.inst3_3d_asm_Np')
        if sep and pre:
            prefix = pre
    return diag_dir, title or folder or prefix


def build_dataset_config(base_source, base_id, cmpexp_list):
    '''
    Returns ds_config: ds_id -> file-search config, ordered Base, then each
    -cmpexp comparison in the order passed, then every VERIF_CONFIG dataset.

    Comparisons: the ':' suffix and any trailing '/' are removed, and any path
    containing NULL is skipped. A folder name that is a CMPEXP_OBS_CONFIG key
    uses that entry's id and config; the path itself is ignored. Any other
    folder name is an experiment comparison and becomes its own ID, unless it
    is found via its .tabl, which then supplies the ID (see read_tabl). An ID
    already in use is skipped with an error; Base and VERIF_CONFIG IDs win.

    Base and experiment comparisons: files are searched in <path>/geosgcm_prog
    if it exists, else in the diag directory named by the DSET line of
    <path>/inst3_3d_asm_Np.tabl. If neither exists, the geosgcm_prog config is
    kept, so no files are found. For logging, 'tried' holds the .tabl path and
    'tried_error' a DSET error if that .tabl exists.
    '''
    ds_config = {}
    for i, item in enumerate([base_source] + cmpexp_list):
        # Comparison path: without ':' suffix or trailing '/'; NULL skipped
        path = item if i == 0 else item.split(':')[0].rstrip('/')
        if i and 'NULL' in path:
            continue
        name = os.path.basename(path)
        obs = CMPEXP_OBS_CONFIG.get(name) if i else None

        if obs:
            ds_id, config = obs['id'], obs['config']
        else:
            ds_id = base_id if i == 0 else name
            # Experiment files are in <path>/geosgcm_prog if it exists, else
            # in the diag directory named by <path>/inst3_3d_asm_Np.tabl
            prog_dir = os.path.join(path, 'geosgcm_prog')
            config = {
                'dir': prog_dir, 'glob': '*.geosgcm_prog.monthly.*.nc*',
                'date_regex': r'\.geosgcm_prog\.monthly\.(\d{6})\.nc',
                'format': 'netcdf', 'u': 'U', 'v': 'V', 'is_yearly': False
            }
            if not os.path.isdir(prog_dir):
                tabl = os.path.join(path, 'inst3_3d_asm_Np.tabl')
                diag_dir, tabl_id = (read_tabl(tabl) if os.path.isfile(tabl)
                                     else (None, None))
                if diag_dir:
                    config.update({
                        'dir': diag_dir,
                        'glob': 'Y*/M*/*.inst3_3d_asm_Np.monthly.*.nc*',
                        'date_regex':
                            r'\.inst3_3d_asm_Np\.monthly\.(\d{6})\.nc'
                    })
                    # A comparison found via its .tabl takes the .tabl's ID
                    if i and tabl_id:
                        ds_id = tabl_id
                else:
                    # No usable source: log the .tabl as also searched, and
                    # as having no usable DSET line if it exists
                    config['tried'] = tabl
                    if os.path.isfile(tabl):
                        config['tried_error'] = (
                            f'No /diag path in DSET line of {tabl}.')

        # First use of an ID wins; Base and VERIF_CONFIG IDs always win
        if i and (ds_id in ds_config or ds_id in VERIF_CONFIG):
            print(f'{TAG}ERROR: Duplicate dataset ID "{ds_id}" ({path}) '
                  f'- skipping.')
            continue
        ds_config[ds_id] = config

    ds_config.update(VERIF_CONFIG)
    return ds_config


def discover_datasets(args, ds_config, exp_all, obs_all, exp_labels):
    '''
    Step 1: finds each dataset's monthly files, without loading any data, and
    sets Base's working window and the seasons for the run.

    Base: exits if no monthly files are found; its window and seasons are set
    by resolve_base_window. Comparisons (exp_all, then obs_all): any with no
    monthly files is skipped.

    Returns (ds_files, ds_months, exp_ids, obs_ids, skipped_ds, seasons):
      ds_files   : ds_id -> {YYYYMM: path}, for Base and each found comparison
      ds_months  : ds_id -> sorted months: Base's working window, or every
                   month found for a comparison
      exp_ids    : found experiment comparisons, in exp_all order
      obs_ids    : found observation comparisons, in obs_all order
      skipped_ds : ds_id -> reason, for each skipped comparison
      seasons    : the requested seasons that Base's window supports
    '''
    ds_files, ds_months, skipped_ds = {}, {}, {}

    print(f'{TAG}  Processing Base Experiment: {args.expid}')
    files_dict = get_available_months(ds_config[args.expid])
    if not files_dict:
        print(f'{TAG}      ERROR: Base Experiment has no files. Exiting.')
        sys.exit(1)
    ds_files[args.expid] = files_dict
    ds_months[args.expid], seasons = resolve_base_window(
        sorted(files_dict), args.begdate, args.enddate, args.season)

    for label, group in (('Experiment Comparisons', exp_all),
                         ('Observation Comparisons', obs_all)):
        print(f'{TAG}  {label}:')
        for i, ds_id in enumerate(group, 1):
            # Experiment comparisons also show their short label (e.g. ExpCmp1)
            suffix = f' ({exp_labels[ds_id]})' if ds_id in exp_labels else ''
            print(f'{TAG}    ({i} of {len(group)}) {ds_id}{suffix}')
            files_dict = get_available_months(ds_config[ds_id])
            if not files_dict:
                print(f'{TAG}      Skipping.')
                skipped_ds[ds_id] = 'No monthly files found'
                continue
            months = sorted(files_dict)
            print(f'{TAG}      Record covers {format_record_span(months)}.')
            ds_files[ds_id] = files_dict
            ds_months[ds_id] = months

    exp_ids = [e for e in exp_all if e in ds_files]
    obs_ids = [o for o in obs_all if o in ds_files]
    return ds_files, ds_months, exp_ids, obs_ids, skipped_ds, seasons


def resolve_base_window(months, begdate, enddate, req_seasons):
    '''
    Returns (base_months, seasons): Base's working window and the requested
    seasons it supports. months is every month in Base's record, sorted.

    Window: if begdate and enddate are both set (not NULL), every month from
    begdate to enddate, exiting if any is missing from the record; otherwise
    the full record. Exits if the window is empty.

    Seasons: a requested season is dropped if any of its calendar months is
    absent from the window. Exits if no season remains.
    '''
    if begdate != 'NULL' and enddate != 'NULL':
        req = generate_month_set(begdate, enddate)
        base_months = sorted(req & set(months))
        print(f'{TAG}      Record covers {format_record_span(months)}. '
              f'Using Requested Window ({begdate} to {enddate}): '
              f'{len(base_months)} of {len(req)} requested months found.')
        missing = sorted(req - set(months))
        if missing:
            print(f'{TAG}      ERROR: Requested window is missing '
                  f'{len(missing)} month(s): {", ".join(missing)}. Exiting.')
            sys.exit(1)
    else:
        base_months = months
        print(f'{TAG}      Record covers {format_record_span(months)}. '
              'Using Full Record.')

    if not base_months:
        print(f'{TAG}      ERROR: Base has no data in the requested '
              'window. Exiting.')
        sys.exit(1)

    # A season is kept only if each of its calendar months is in the window
    seasons, dropped = [], []
    for season in req_seasons:
        missing = [MONTH_ABBR[m] for m in
                   get_deficient_months(base_months, SEASON_MONTHS[season], 1)]
        if missing:
            dropped.append((season, missing))
        else:
            seasons.append(season)

    print(f'{TAG}      Season Coverage:')
    if not dropped:
        print(f'{TAG}      All {len(seasons)} requested seasons supported: '
              f'{", ".join(seasons)}')
    else:
        dropped_str = '; '.join(
            f'{s} (missing {", ".join(m)})' for s, m in dropped)
        supported_str = ', '.join(seasons) if seasons else 'none'
        print(f'{TAG}      {len(seasons)} supported '
              f'season{"s" if len(seasons) != 1 else ""}: {supported_str}; '
              f'{len(dropped)} dropped: {dropped_str}')

    if not seasons:
        print(f'{TAG}      ERROR: Base cannot support any requested '
              'season. Exiting.')
        sys.exit(1)
    if dropped:
        print(f'{TAG}      WARNING: Proceeding with reduced season list for '
              f'entire run: {", ".join(seasons)}.')

    return base_months, seasons


def get_available_months(config):
    '''
    Returns files_dict: YYYYMM -> path, for every existing file matching
    config['glob'] under config['dir'] whose name matches config['date_regex'].
    A yearly (is_yearly) file supplies all 12 months of its year. When two
    files supply the same month, the most recently modified one is used.

    Logs the search path (plus config['tried'] and config['tried_error'], if
    set), and an error if no monthly files are found.
    '''
    search = os.path.join(config['dir'], config['glob'])
    print(f'{TAG}      Searching: {search}')
    if 'tried' in config:
        print(f'{TAG}      Searching: {config["tried"]}')
    if 'tried_error' in config:
        print(f'{TAG}      ERROR: {config["tried_error"]}')

    # Newest first, so the first file kept for each month is the newest
    files = [f for f in glob.glob(search) if os.path.exists(f)]
    files.sort(key=os.path.getmtime, reverse=True)

    files_dict = {}
    for f in files:
        match = re.search(config['date_regex'], os.path.basename(f))
        if not match:
            continue
        date = match.group(1)
        yms = ([f'{date}{m:02d}' for m in range(1, 13)] if config['is_yearly']
               else [date])
        for ym in yms:
            if ym not in files_dict:
                files_dict[ym] = f

    if not files_dict:
        print(f'{TAG}      ERROR: No monthly files found.')
    return files_dict


def generate_month_set(start_ym, end_ym):
    '''Returns the set of YYYYMM strings from start_ym to end_ym, inclusive.'''
    start_y, start_m = int(start_ym[:4]), int(start_ym[4:])
    end_y, end_m = int(end_ym[:4]), int(end_ym[4:])
    months = set()
    y, m = start_y, start_m
    while y < end_y or (y == end_y and m <= end_m):
        months.add(f'{y:04d}{m:02d}')
        m += 1
        if m > 12:
            m = 1
            y += 1
    return months


def format_record_span(months):
    '''
    Returns the "Record covers" text for a sorted, non-empty list of YYYYMM
    months: its month count and first/last months, plus the span (first to
    last month, including both ends) and number missing if any are absent.
    '''
    first, last = months[0], months[-1]
    span = ((int(last[:4]) - int(first[:4])) * 12
            + int(last[4:6]) - int(first[4:6]) + 1)
    missing = span - len(months)
    if missing:
        return (f'{len(months)} of {span} months in span ({first} to {last}), '
                f'{missing} missing')
    return f'{len(months)} months ({first} to {last})'


def get_deficient_months(months, cal_months, min_count):
    '''
    Returns the calendar months in cal_months, in the order given, that occur
    fewer than min_count times among the YYYYMM strings in months.
    '''
    counts = {m: 0 for m in cal_months}
    for ym in months:
        m = int(ym[4:6])
        if m in counts:
            counts[m] += 1
    return [m for m in cal_months if counts[m] < min_count]


# ==========================================================
# STEP 2: WINDOW RESOLUTION
# ==========================================================


def build_window_plan(base_id, seasons, ds_months, exp_ids, obs_ids,
                      exp_labels):
    '''
    Step 2: resolves the window each comparison uses vs Base, and every window
    Step 3 must compute, without loading any data.

    Each comparison (exp_ids, then obs_ids) gets a pairwise plan from
    resolve_pairwise; one with no usable window is dropped. Each usable
    observation then gets a closeness plan from resolve_closeness with every
    usable experiment comparison.

    Returns (exp_ids, obs_ids, pairwise_plan, closeness_plan, no_window_ds,
             reasons):
      exp_ids, obs_ids : comparisons with a usable window, in input order
      pairwise_plan    : ds_id -> pairwise plan (see resolve_pairwise), for
                         each usable comparison
      closeness_plan   : (exp_id, obs_id) -> closeness plan (see
                         resolve_closeness), for each usable pair
      no_window_ds     : ds_id -> reason, for each dropped comparison
      reasons          : ds_id -> {window (month tuple): set of tags}, each
                         window Step 3 must compute and why. Tags:
                         '__REQUESTED__' (Base's working window),
                         '__OWN_CLIM__' (comparison's own climatology), or
                         'Base' / another dataset's ID (window shared with it)
    '''
    base_months = ds_months[base_id]
    # Calendar months needed by any requested season, in calendar order
    cal_months = sorted({m for s in seasons for m in SEASON_MONTHS[s]})
    reasons = {ds_id: {} for ds_id in ds_months}
    reasons[base_id][tuple(base_months)] = {'__REQUESTED__'}
    pairwise_plan, closeness_plan, no_window_ds = {}, {}, {}
    no_window = ('No usable window vs Base (insufficient overlap, '
                 'no valid climatology)')

    for label, group in (('Experiment Comparisons', exp_ids),
                         ('Observation Comparisons', obs_ids)):
        print(f'{TAG}  {label}:')
        for i, ds_id in enumerate(group, 1):
            # Experiment comparisons also show their short label (e.g. ExpCmp1)
            suffix = f' ({exp_labels[ds_id]})' if ds_id in exp_labels else ''
            head = f'({i} of {len(group)}) {ds_id}{suffix}'
            plan = resolve_pairwise(head, base_months, ds_months[ds_id],
                                    cal_months)
            if plan is None:
                no_window_ds[ds_id] = no_window
                continue
            pairwise_plan[ds_id] = plan
            # Actual window is needed by Base and the comparison; a Climatology
            # footprint only by the comparison
            window = plan['ds_window']
            if plan['label'] == 'Climatology':
                reasons[ds_id].setdefault(window, set()).add('__OWN_CLIM__')
            else:
                reasons[base_id].setdefault(window, set()).add(ds_id)
                reasons[ds_id].setdefault(window, set()).add('Base')

            # Each usable observation is followed by its closeness triples with
            # every experiment comparison that has a usable window
            if ds_id in exp_labels:
                continue
            for exp_id in exp_ids:
                if exp_id in no_window_ds:
                    continue
                months = [base_months, ds_months[exp_id], ds_months[ds_id]]
                closeness_plan[(exp_id, ds_id)], window = resolve_closeness(
                    exp_labels[exp_id], ds_id, months, pairwise_plan[exp_id],
                    plan, cal_months)
                if window is None:
                    continue
                # Shared window is needed by all three, each for the other two
                reasons[base_id].setdefault(window, set()).update(
                    (exp_id, ds_id))
                reasons[exp_id].setdefault(window, set()).update(
                    ('Base', ds_id))
                reasons[ds_id].setdefault(window, set()).update(
                    ('Base', exp_id))

    exp_ids = [e for e in exp_ids if e not in no_window_ds]
    obs_ids = [o for o in obs_ids if o not in no_window_ds]
    return (exp_ids, obs_ids, pairwise_plan, closeness_plan, no_window_ds,
            reasons)


def resolve_pairwise(head, base_months, months, cal_months):
    '''
    Returns one comparison's pairwise plan vs Base, or None if it has no usable
    data, logging the result after head (e.g. '(1 of 2) exp1 (ExpCmp1)').

    Full-Actual/Partial-Actual: both use resolve_window's shared window.
    Climatology: Base uses base_months; the comparison uses its footprint, its
    months (sorted) in any calendar month in cal_months. None unless the
    footprint has at least 2 of each calendar month in cal_months.

    Plan keys: 'label', 'base_window', 'ds_window' (month tuples).
    '''
    label, window = resolve_window([base_months, months], cal_months)

    if label != 'Climatology':
        if label == 'Partial-Actual':
            print(f'{TAG}    {head} vs Base \u2192 Partial-Actual. Shared '
                  f'window with Base: {window[0]}\u2013{window[-1]} '
                  f'({len(window)} months).')
        else:
            print(f'{TAG}    {head} vs Base \u2192 Full-Actual.')
        return {'label': label, 'base_window': window,
                'ds_window': window}

    footprint = tuple(ym for ym in months if int(ym[4:6]) in cal_months)
    deficient = get_deficient_months(footprint, cal_months, 2)
    if not deficient:
        print(f'{TAG}    {head} vs Base \u2192 Climatology (own record).')
        return {'label': label, 'base_window': tuple(base_months),
                'ds_window': footprint}

    print(f'{TAG}    {head} vs Base \u2192 No usable data.')
    shared = sorted(set(base_months) & set(months))
    if shared:
        print(f'{TAG}        Overlap with Base: {len(shared)} of '
              f'{len(base_months)} months ({shared[0]} to {shared[-1]}), '
              'insufficient for the requested seasons.')
    else:
        print(f'{TAG}        Overlap with Base: none.')
    print(f'{TAG}        No valid own climatology: needs >=2 years each of '
          f'{", ".join(MONTH_ABBR[m] for m in deficient)}.')
    return None


def resolve_closeness(exp_label, obs_id, months, exp_plan, obs_plan,
                      cal_months):
    '''
    Returns (plan, window) for one Base/experiment/observation triple: the
    closeness plan, and its shared window (None for Climatology). Logs the
    result. months is [Base, experiment, observation] months; exp_plan and
    obs_plan are each one's usable pairwise plan vs Base.

    Full-Actual/Partial-Actual: all three use resolve_window's shared window.
    Climatology: each keeps its pairwise plan's window, and Base uses
    obs_plan's Base window.

    Plan keys: 'exp_label', 'obs_label', 'base_window', 'exp_window',
    'obs_window' (month tuples).
    '''
    label, window = resolve_window(months, cal_months)

    if label != 'Climatology':
        if label == 'Partial-Actual':
            print(f'{TAG}      Closeness {exp_label} vs {obs_id} \u2192 '
                  f'Partial-Actual. Mutual shared window with Base: '
                  f'{window[0]}\u2013{window[-1]} ({len(window)} months).')
        else:
            print(f'{TAG}      Closeness {exp_label} vs {obs_id} \u2192 '
                  f'Full-Actual.')
        return {'exp_label': label, 'obs_label': label,
                'base_window': window, 'exp_window': window,
                'obs_window': window}, window

    print(f'{TAG}      Closeness {exp_label} vs {obs_id}: No sufficient 3-way '
          f'overlap \u2192 {exp_label} ({exp_plan["label"]}), '
          f'{obs_id} ({obs_plan["label"]}).')
    return {'exp_label': exp_plan['label'], 'obs_label': obs_plan['label'],
            'base_window': obs_plan['base_window'],
            'exp_window': exp_plan['ds_window'],
            'obs_window': obs_plan['ds_window']}, None


def resolve_window(months_list, cal_months):
    '''
    Returns (label, window) for datasets sharing one averaging window with
    Base. months_list holds each dataset's months, Base first; window is a
    sorted month tuple, or None for Climatology.

    Full-Actual   : every other dataset has all of Base's months; window is
                    Base's months, with no coverage check.
    Partial-Actual: otherwise, if the months shared by all have at least 2 of
                    each calendar month in cal_months; window is those months.
    Climatology   : neither holds; no shared window.
    '''
    base = set(months_list[0])
    shared = base.intersection(*months_list[1:])
    if shared == base:
        return 'Full-Actual', tuple(sorted(base))
    if not get_deficient_months(shared, cal_months, 2):
        return 'Partial-Actual', tuple(sorted(shared))
    return 'Climatology', None


# ==========================================================
# STEP 3: PROCESSING & CACHING
# ==========================================================


def compute_window_cache(base_id, ds_config, ds_files, seasons, reasons,
                         exp_ids, obs_ids, exp_labels, pairwise_plan,
                         closeness_plan):
    '''
    Step 3: computes CHI and PSI on the target levels and grid for each window
    in reasons and each season, for Base, then exp_ids, then obs_ids, via
    cache_dataset. The only step that loads data.

    Base is audited against TARGET_LEVELS, and each comparison against Base's
    resulting levels. A comparison that fails is excluded and nothing is
    cached for it; a Base failure exits.

    Sets 'levels' in pairwise_plan for each comparison that did not fail, and
    in closeness_plan for each pair where neither failed: the levels its two
    pairwise plans share.

    Returns (exp_ids, obs_ids, window_cache, failed_ds):
      exp_ids, obs_ids : comparisons that did not fail, in input order
      window_cache     : (ds_id, window, season) -> {'CHI', 'PSI'}
      failed_ds        : ds_id -> reason, for each failed comparison
    '''
    window_cache, failed_ds = {}, {}
    # Calendar months needed by any requested season, in calendar order
    cal_months = sorted({m for s in seasons for m in SEASON_MONTHS[s]})
    print(f'{TAG}  Base Experiment: {base_id}')
    entries, levels, _ = cache_dataset(
        base_id, ds_config[base_id], ds_files[base_id], reasons[base_id],
        TARGET_LEVELS, seasons, cal_months, exp_labels, True)
    window_cache.update(entries)

    for label, group in (('Experiment Comparisons', exp_ids),
                         ('Observation Comparisons', obs_ids)):
        print(f'{TAG}  {label}:')
        for i, ds_id in enumerate(group, 1):
            # Experiment comparisons also show their short label (e.g. ExpCmp1)
            suffix = f' ({exp_labels[ds_id]})' if ds_id in exp_labels else ''
            print(f'{TAG}    ({i} of {len(group)}) {ds_id}{suffix}')
            entries, ds_levels, failed = cache_dataset(
                ds_id, ds_config[ds_id], ds_files[ds_id], reasons[ds_id],
                levels, seasons, cal_months, exp_labels, False)
            if failed:
                failed_ds[ds_id] = failed
                continue
            window_cache.update(entries)
            pairwise_plan[ds_id]['levels'] = ds_levels

    exp_ids = [e for e in exp_ids if e not in failed_ds]
    obs_ids = [o for o in obs_ids if o not in failed_ds]

    # A closeness plan's levels are those its two pairwise plans share
    for (exp_id, obs_id), plan in closeness_plan.items():
        if exp_id in exp_ids and obs_id in obs_ids:
            plan['levels'] = sorted(set(pairwise_plan[exp_id]['levels'])
                                    & set(pairwise_plan[obs_id]['levels']))

    return exp_ids, obs_ids, window_cache, failed_ds


def cache_dataset(ds_id, config, files_dict, ds_reasons, ref_levels, seasons,
                  cal_months, exp_labels, is_base):
    '''
    Returns (entries, levels, failed) for one dataset. entries maps
    (ds_id, window, season) -> {'CHI', 'PSI'} on the target levels and grid,
    for each window in ds_reasons (window -> tags) and each season; levels are
    those kept by audit_grid against ref_levels; failed is None, or the reason
    the dataset failed (entries and levels are then None).

    Logs each window with why it is needed. Fails if any file fails to load,
    or if any season has a level missing U or V in every cell; Base (is_base)
    exits instead.
    '''
    windows = sorted(ds_reasons)
    window_word = 'window' if len(windows) == 1 else 'windows'
    print(f'{TAG}      Requires {len(windows)} {window_word}:')
    for window in windows:
        # Reason: Base's requested window, else shared with other datasets,
        # else own climatology
        tags = ds_reasons[window]
        shared = sorted(exp_labels.get(t, t) for t in tags
                        if not t.startswith('__'))
        if '__REQUESTED__' in tags:
            reason = 'requested window'
        elif shared:
            reason = f'overlap with {format_name_list(shared)}'
        else:
            reason = 'own climatology'
        print(f'{TAG}        {window[0]}\u2013{window[-1]} ({len(window)} '
              f'months) \u2014 {reason}')

    try:
        means = accumulate_monthly_means(ds_id, config, files_dict, windows,
                                         ref_levels, cal_months)
    except Exception:
        for line in traceback.format_exc().splitlines():
            print(f'{TAG}        {line}')
        if is_base:
            print(f'{TAG}      ERROR: Base Experiment failed to load required '
                  'file(s). File(s) may be corrupt or unreadable. Exiting.')
            sys.exit(1)
        print(f'{TAG}      ERROR: {ds_id} failed to load required file(s). '
              'File(s) may be corrupt or unreadable. Excluding entirely.')
        return None, None, 'Failed to load required file(s)'

    entries = {}
    levels = interp = None
    for window in windows:
        for season in seasons:
            season_ds = compute_weighted_season(means[window], season)

            # A level missing U or V in every cell fails the dataset
            all_nan = (season_ds['U'].isnull()
                       | season_ds['V'].isnull()).all(dim=['lat', 'lon'])
            bad_levels = season_ds.lev.values[all_nan.values]
            if bad_levels.size:
                print(f'{TAG}      ERROR: {ds_id} {window[0]}\u2013'
                      f'{window[-1]} {season} has fully missing level(s) '
                      f'{format_level_list(bad_levels)}. Data may be corrupt.')
                if is_base:
                    print(f'{TAG}      ERROR: Base Experiment has corrupt '
                          f'data. Exiting.')
                    sys.exit(1)
                print(f'{TAG}      ERROR: Excluding {ds_id} entirely.')
                return (None, None,
                        'Fully missing level(s) in a cached window/season')

            # Levels and grid are a property of the dataset, so audited once
            if levels is None:
                levels, interp = audit_grid(season_ds, ref_levels, is_base)

            chi, psi = calc_chi_psi(season_ds)
            del season_ds
            if interp:
                chi = chi.interp(lev=levels, method='linear')
                psi = psi.interp(lev=levels, method='linear')
            else:
                chi = chi.sel(lev=levels)
                psi = psi.sel(lev=levels)
            # Longitude is cyclic: each end is extended by the opposite end's
            # column, so target points near the seam interpolate across it
            chi, psi = (xr.concat(
                [da.isel(lon=[-1]).assign_coords(
                    lon=da.lon.values[-1:] - 360),
                 da,
                 da.isel(lon=[0]).assign_coords(
                    lon=da.lon.values[:1] + 360)], dim='lon')
                for da in (chi, psi))
            chi = chi.interp(lat=TARGET_LAT, lon=TARGET_LON, method='linear')
            psi = psi.interp(lat=TARGET_LAT, lon=TARGET_LON, method='linear')
            entries[(ds_id, window, season)] = {'CHI': chi, 'PSI': psi}

    del means
    gc.collect()
    return entries, levels, None


def audit_grid(season_ds, ref_levels, is_base):
    '''
    Returns (levels, interp) for one dataset, logging its level and horizontal
    grid audit. levels: the ref_levels within the range of season_ds's levels;
    interp: True if any of those is not among season_ds's levels, so must be
    interpolated. Any other ref_levels are out-of-bounds.

    Base (is_base): exits if no levels remain, and logs the reduced level list
    if any are out-of-bounds.
    '''
    found = season_ds.lev.values
    lo, hi = np.min(found), np.max(found)
    levels = [lev for lev in ref_levels if lo <= lev <= hi]
    matched = [lev for lev in levels if lev in found]
    interpolated = [lev for lev in levels if lev not in found]
    out_of_bounds = [lev for lev in ref_levels if lev not in levels]

    parts = [f'{len(matched)}/{len(ref_levels)} matched natively']
    if interpolated:
        parts.append(f'{len(interpolated)} interpolated '
                     f'({format_level_list(interpolated)})')
    if out_of_bounds:
        parts.append(f'{len(out_of_bounds)} out-of-bounds/skipped '
                     f'({format_level_list(out_of_bounds)})')
    print(f'{TAG}      Levels: ' + ', '.join(parts))

    if is_base:
        if not levels:
            print(f'{TAG}      ERROR: Base has no usable pressure levels. '
                  'Exiting.')
            sys.exit(1)
        if out_of_bounds:
            print(f'{TAG}      Effective Levels reduced to {len(levels)}. '
                  'All comparisons will be limited to this list.')

    n_lat, n_lon = season_ds.lat.shape[0], season_ds.lon.shape[0]
    if n_lat == len(TARGET_LAT) and n_lon == len(TARGET_LON):
        print(f'{TAG}      Horizontal Grid: matches target ({n_lat}x{n_lon}). '
              'No interpolation required')
    else:
        print(f'{TAG}      Horizontal Grid: native ({n_lat}x{n_lon}) '
              f'interpolated to target ({len(TARGET_LAT)}x{len(TARGET_LON)})')

    return levels, bool(interpolated)


def format_level_list(levels):
    '''
    Returns non-empty levels as a comma-separated string, each formatted with
    :g (e.g. '500, 0.4').
    '''
    return ', '.join(f'{lev:g}' for lev in levels)


def format_name_list(names):
    '''Returns a list of names as 'A', 'A and B', or 'A, B, and C'.'''
    if len(names) <= 2:
        return ' and '.join(names)
    return ', '.join(names[:-1]) + f', and {names[-1]}'


def accumulate_monthly_means(ds_id, config, files_dict, windows, levels,
                             cal_months):
    '''
    Returns means: window -> {calendar month: Dataset of U and V}, the mean of
    each window's months in that calendar month, for every window and every
    calendar month in cal_months. Raises if any file fails to load.

    Each calendar month's files are loaded once for all windows and masked by
    mask_nonphysical_winds before averaging. Yearly (is_yearly) files are
    loaded whole, once, for each year with a needed month; months not in
    cal_months are dropped before masking.
    '''
    means = {window: {} for window in windows}

    year_ds = None
    if config['is_yearly']:
        years = sorted({ym[:4] for window in windows for ym in window
                        if int(ym[4:6]) in cal_months})
        year_files = {f'{y}{m:02d}': files_dict[f'{y}{m:02d}']
                      for y in years for m in range(1, 13)
                      if f'{y}{m:02d}' in files_dict}
        year_ds = load_dataset(year_files, config, levels).compute()
        keep = [t for t in year_ds.time.values
                if int(str(t)[4:6]) in cal_months]
        year_ds = mask_nonphysical_winds(year_ds.sel(time=keep), ds_id)

    for cal_month in cal_months:
        # Each window's months in this calendar month, and all of them together
        window_yms = {window: [ym for ym in window
                               if int(ym[4:6]) == cal_month]
                      for window in windows}
        yms = sorted({ym for w_yms in window_yms.values() for ym in w_yms})
        if year_ds is not None:
            month_ds = year_ds.sel(time=yms)
        else:
            month_files = {ym: files_dict[ym] for ym in yms}
            month_ds = mask_nonphysical_winds(
                load_dataset(month_files, config, levels).compute(), ds_id)
        for window in windows:
            means[window][cal_month] = month_ds.sel(
                time=window_yms[window]).mean(dim='time', skipna=True)
        del month_ds
        gc.collect()

    del year_ds
    gc.collect()
    return means


def mask_nonphysical_winds(ds, ds_id):
    '''
    Returns ds with U and V set to NaN in every cell where |U| or |V| exceeds
    MAX_PHYSICAL_WIND. ds must already be loaded into memory.

    If any cell is masked, logs a warning with the total count, then one line
    per affected month giving the count at each affected level.
    '''
    bad = ((np.abs(ds['U']) > MAX_PHYSICAL_WIND)
           | (np.abs(ds['V']) > MAX_PHYSICAL_WIND))
    n_bad = int(bad.sum())
    if not n_bad:
        return ds

    counts = bad.sum(dim=['lat', 'lon']).transpose('time', 'lev')
    n_cells = ds.sizes['lat'] * ds.sizes['lon']
    levs = counts.lev.values

    print(f'{TAG}      WARNING: {ds_id} contains {n_bad:,} cell(s) with a '
          f'wind component beyond {MAX_PHYSICAL_WIND:g} m/s - masking as '
          f'missing. Source data may be corrupt.')
    for ym, row in zip(counts.time.values, counts.values):
        hits = [(float(lev), int(c)) for lev, c in zip(levs, row) if c > 0]
        if hits:
            detail = ', '.join(f'{lev:g}hPa={c:,}' for lev, c in hits)
            print(f'{TAG}        {ym}: {detail} (of {n_cells:,} cells/level)')

    return ds.where(~bad)


def compute_weighted_season(means, season):
    '''
    Returns the mean of means (calendar month -> Dataset) over the season's
    calendar months, each weighted by its days in DAYS_IN_MONTH. Every one of
    the season's calendar months must be in means.
    '''
    months = SEASON_MONTHS[season]
    total = means[months[0]] * DAYS_IN_MONTH[months[0]]
    weight = float(DAYS_IN_MONTH[months[0]])
    for m in months[1:]:
        total += means[m] * DAYS_IN_MONTH[m]
        weight += DAYS_IN_MONTH[m]
    return total / weight


def calc_chi_psi(ds):
    '''
    Returns (chi, psi): velocity potential and streamfunction from ds's U and V
    (m/s), on ds's own grid and levels, scaled by 1e-6 (units of 10^6 m^2/s).
    Each level's cosine-of-latitude weighted global mean is subtracted.
    '''
    # NaN winds are set to 0 before the spherical harmonic transform
    u = ds['U'].fillna(0.0)
    v = ds['V'].fillna(0.0)

    vw = VectorWind(u, v)
    chi = vw.velocitypotential() * 1e-6
    psi = vw.streamfunction() * 1e-6

    # Subtract each level's weighted global mean on this grid, before any
    # interpolation to the target grid
    weights = np.cos(np.deg2rad(chi.lat))
    chi = chi - chi.weighted(weights).mean(dim=['lat', 'lon'])
    psi = psi - psi.weighted(weights).mean(dim=['lat', 'lon'])

    return chi, psi


# ==========================================================
# STEP 3: DATA LOADING
# ==========================================================


def load_dataset(files_dict, config, levels):
    '''
    Returns a Dataset (lazy for NetCDF) of U and V from the files in
    files_dict (YYYYMM -> path): time labeled by YYYYMM, lon from -180 to 180
    (sorted), and lev limited to the levels found, in levels order, after any
    level within 0.1% of one is snapped to it. GRIB files are read by
    load_grib_dataset; NetCDF files are standardized per file by
    standardize_coords.

    Raises RuntimeError naming every file if reading NetCDF files fails.
    '''
    if config['format'] == 'grib':
        ds = load_grib_dataset(files_dict, config)
    else:
        # A yearly file supplies several months but is opened once
        paths = list(dict.fromkeys(files_dict[ym]
                                   for ym in sorted(files_dict)))
        try:
            ds = xr.open_mfdataset(
                paths, engine='netcdf4', combine='nested', concat_dim='time',
                data_vars='minimal', coords='minimal', compat='override',
                join='override', chunks='auto',
                preprocess=lambda d: standardize_coords(d, config))
            ds = ds[['U', 'V']]
            ds = ds.drop_vars('time', errors='ignore')
            ds = ds.assign_coords(time=('time', sorted(files_dict)))
        except Exception as e:
            raise RuntimeError(f'Failed processing file(s): {paths}') from e

    # Longitudes above 180 are mapped to -180 to 180, then sorted
    if float(ds.lon.max()) > 180:
        ds = ds.assign_coords(lon=((ds.lon + 180) % 360) - 180)
        ds = ds.sortby('lon')
    return select_levels(ds, levels)


def load_grib_dataset(files_dict, config):
    '''
    Returns a Dataset of U and V from the GRIB files in files_dict (YYYYMM ->
    path), joined along time labeled by YYYYMM, from pressure-level messages
    only. Messages are selected by the GRIB codes in config['ctl'] if set,
    else by short name. A yearly file is read once for each month it supplies.

    Each file's grid comes from its first U message's header: lon from its
    first lon and lon increment (360 / count if absent), lat evenly spaced
    from first to last. A warning is logged if the header's lat increment
    disagrees with that span. The first file's coordinates are used for all.

    Raises KeyError if config['ctl'] has no code for U or V, and RuntimeError
    naming the file if any file fails to read or its V levels differ from its
    U levels.
    '''
    # Select messages by GRIB code from the .ctl if configured, else by name
    if config.get('ctl'):
        codes = parse_ctl_param_codes(config['ctl'])
        u_sel = {'indicatorOfParameter': codes[config['u']]}
        v_sel = {'indicatorOfParameter': codes[config['v']]}
    else:
        u_sel = {'shortName': config['u']}
        v_sel = {'shortName': config['v']}

    parts = []
    for ym, path in sorted(files_dict.items()):
        try:
            grbs = pygrib.open(path)
            try:
                u_msgs = grbs.select(**u_sel, typeOfLevel='isobaricInhPa')
                v_msgs = grbs.select(**v_sel, typeOfLevel='isobaricInhPa')

                u_levs = [m.level for m in u_msgs]
                v_levs = [m.level for m in v_msgs]
                if v_levs != u_levs:
                    raise ValueError(f'V levels {v_levs} differ from '
                                     f'U levels {u_levs}')

                first = u_msgs[0]
                n_lat, n_lon = first['Nj'], first['Ni']
                lat_first = first['latitudeOfFirstGridPointInDegrees']
                lat_last = first['latitudeOfLastGridPointInDegrees']
                lon_first = first['longitudeOfFirstGridPointInDegrees']

                try:
                    dlon = first['iDirectionIncrementInDegrees']
                except Exception:
                    dlon = 360.0 / n_lon
                try:
                    dlat = first['jDirectionIncrementInDegrees']
                except Exception:
                    dlat = None

                u_data = np.stack([m.values for m in u_msgs])
                v_data = np.stack([m.values for m in v_msgs])
            finally:
                grbs.close()

            if dlat is not None:
                expected_span = dlat * (n_lat - 1)
                actual_span = abs(lat_last - lat_first)
                if not np.isclose(expected_span, actual_span, atol=0.01):
                    print(f'{TAG}      WARNING: Latitude span mismatch for '
                          f'{path} - expected {expected_span:.3f}, got '
                          f'{actual_span:.3f}.')

            lon = lon_first + dlon * np.arange(n_lon)
            lat = np.linspace(lat_first, lat_last, n_lat)
            parts.append(xr.Dataset({
                'U': (['lev', 'lat', 'lon'], u_data),
                'V': (['lev', 'lat', 'lon'], v_data)
            }, coords={'time': [ym], 'lev': np.array(u_levs),
                       'lat': lat, 'lon': lon}))
        except Exception as e:
            raise RuntimeError(f'Failed processing file: {path}') from e

    return xr.concat(parts, dim='time', data_vars='minimal',
                     coords='minimal', compat='override')


def parse_ctl_param_codes(ctl_path):
    '''
    Returns {variable name: GRIB code} from the vars section of a GrADS .ctl
    file: each line between 'vars' and 'endvars' (any case), skipping blank
    and '*' comment lines. The name is the line's first token; the code is
    its third token up to the first comma.
    '''
    codes = {}
    in_vars = False
    with open(ctl_path) as f:
        for line in f:
            line = line.strip()
            if not in_vars:
                in_vars = line.lower().startswith('vars')
                continue
            if line.lower().startswith('endvars'):
                break
            if not line or line.startswith('*'):
                continue
            parts = line.split()
            codes[parts[0]] = int(parts[2].split(',')[0])
    return codes


def standardize_coords(ds, config):
    '''
    Returns ds with its winds config['u'] and config['v'] renamed to U and V,
    and any coordinate named latitude/lat, longitude/lon, or
    level/lev/plev/levelist (any case) renamed to lat, lon, or lev.
    '''
    aliases = {'latitude': 'lat', 'lat': 'lat',
               'longitude': 'lon', 'lon': 'lon',
               'level': 'lev', 'lev': 'lev', 'plev': 'lev', 'levelist': 'lev'}
    renames = {config['u']: 'U', config['v']: 'V'}
    for name in ds.coords:
        std = aliases.get(name.lower())
        if std:
            renames[name] = std
    # Names already standard are left alone
    renames = {old: new for old, new in renames.items() if old != new}
    return ds.rename(renames)


def select_levels(ds, levels):
    '''
    Returns ds limited to the levels found, in levels order, after each of
    ds's levels within 0.1% of its nearest level in levels is snapped to it.
    '''
    snapped = []
    for v in ds.lev.values:
        v = float(v)
        nearest = min(levels, key=lambda t: abs(t - v))
        snapped.append(nearest if abs(nearest - v) / nearest <= 0.001 else v)
    ds = ds.assign_coords(lev=snapped)
    return ds.sel(lev=[lev for lev in levels if lev in ds.lev.values])


# ==========================================================
# STEP 4: PLOT GENERATION
# ==========================================================


def plot_pairwise(base_id, cmp_id, plan, window_cache, lev, season,
                  plotsdir):
    '''
    Plots CHI then PSI at lev for Base vs one comparison in one season, from
    the window_cache entries for plan's 'base_window' and 'ds_window'.
    '''
    base = window_cache[(base_id, plan['base_window'], season)]
    cmp = window_cache[(cmp_id, plan['ds_window'], season)]
    base_meta = build_meta(base_id, 'Actual', plan['base_window'], season)
    cmp_meta = build_meta(cmp_id, plan['label'], plan['ds_window'], season)
    for var in ('CHI', 'PSI'):
        plot_chi_psi(var, lev, base[var].sel(lev=lev), cmp[var].sel(lev=lev),
                     base_meta, cmp_meta, plotsdir, season)


def plot_triple(base_id, exp_id, obs_id, plan, window_cache, lev, season,
                plotsdir):
    '''
    Plots closeness CHI then PSI at lev for one Base/experiment/observation
    triple in one season, from the window_cache entries for plan's
    'base_window', 'exp_window', and 'obs_window'.
    '''
    base = window_cache[(base_id, plan['base_window'], season)]
    exp = window_cache[(exp_id, plan['exp_window'], season)]
    obs = window_cache[(obs_id, plan['obs_window'], season)]
    base_meta = build_meta(base_id, 'Actual', plan['base_window'], season)
    exp_meta = build_meta(exp_id, plan['exp_label'], plan['exp_window'],
                          season)
    obs_meta = build_meta(obs_id, plan['obs_label'], plan['obs_window'],
                          season)
    same_window = plan['exp_window'] == plan['obs_window']
    for var in ('CHI', 'PSI'):
        plot_closeness(var, lev, base[var].sel(lev=lev),
                       exp[var].sel(lev=lev), obs[var].sel(lev=lev),
                       base_meta, exp_meta, obs_meta, same_window, plotsdir,
                       season)


def build_meta(ds_id, label, months, season):
    '''
    Returns the title/sidebar info for one dataset's window (months) in one
    season:
      'id'     : ds_id
      'label'  : 'Climatology' if label is 'Climatology', else 'Actual'
      'b_date' : the window's first month not season-filtered, e.g. 'JAN 1980'
      'e_date' : the window's last month, likewise
      'n_seas' : the window's months in the season's calendar months, divided
                 by the season's length, to one decimal with trailing zeros
                 dropped (e.g. '16' or '2.5')
    '''
    cal_months = SEASON_MONTHS[season]
    n_seas = (len([ym for ym in months if int(ym[4:6]) in cal_months])
              / len(cal_months))
    b_date, e_date = (f'{MONTH_ABBR[int(ym[4:6])]} {ym[:4]}'
                      for ym in (months[0], months[-1]))
    return {
        'id': ds_id,
        'label': 'Climatology' if label == 'Climatology' else 'Actual',
        'b_date': b_date,
        'e_date': e_date,
        'n_seas': f'{n_seas:.1f}'.rstrip('0').rstrip('.'),
    }


# ==========================================================
# STEP 4: PLOT ENGINES
# ==========================================================


def plot_chi_psi(var, lev, base_da, cmp_da, base_meta, cmp_meta, plotsdir,
                 season):
    '''
    Plots and saves one pairwise figure for var at lev in one season:
      top    : Base, contoured
      middle : the comparison, contoured with Base's line spacing
      bottom : Base - comparison, filled, with a horizontal colorbar
    Each sidebar gives its panel's dates and area-weighted stats; the bottom
    one says Actual Dates were used only if cmp_meta's label is Actual, else
    warns. Saved as horiz_<cmp id>_<var>_<lev>.<season>.gif in plotsdir.
    '''
    diff_da = base_da - cmp_da
    base_stats = calc_stats(base_da)
    cmp_stats = calc_stats(cmp_da)
    diff_stats = calc_stats(diff_da)

    fig, (ax_b, ax_c, ax_d), cax = create_panel_figure()
    fig.suptitle(f'{lev:g}-mb {VAR_DESCRIPTIONS[var]} (x $10^6$)',
                 fontsize=SUPTITLE_FONTSIZE, x=PANEL_L + PANEL_W / 2,
                 y=SUPTITLE_Y, ha='center')

    # Base and comparison share line spacing from Base's robust max
    spacing_basis = get_robust_max(base_da)
    for ax, da, meta in ((ax_b, base_da, base_meta),
                         (ax_c, cmp_da, cmp_meta)):
        draw_labeled_contours(ax, da, spacing_basis,
                              f'{meta["id"]} {var} {lev:g}mb {season}')
        ax.set_title(f"{meta['id']}   {season} ({meta['label']}, "
                     f"{meta['n_seas']})")
        format_map_axes(ax)

    # Difference scale: its robust max, padded by CONTOUR_LEVEL_PAD
    bounds, cmap, norm = get_symmetric_cmap(
        get_robust_max(diff_da) * CONTOUR_LEVEL_PAD)
    diff_lon, diff_vals = add_cyclic_point(diff_da)
    cf = ax_d.contourf(diff_lon, diff_da.lat, diff_vals, levels=bounds,
                       cmap=cmap, norm=norm, extend='both', transform=DATA_CRS)
    ax_d.set_title(f'{lev:g}-mb Difference (Top\u2013Middle)')
    format_map_axes(ax_d)
    cb = fig.colorbar(cf, cax=cax, orientation='horizontal', ticks=bounds)
    cb.ax.tick_params(labelsize=CBAR_TICK_FONTSIZE)
    relabel_colorbar_ticks(cb, bounds)

    # The comparison's label carries the pairing result; Base's is always
    # Actual
    if cmp_meta['label'] == 'Actual':
        diff_head = 'Comparison using:\nActual Dates'
    else:
        diff_head = 'Warning:\nActual Dates\nNOT Used!'
    sides = (
        (f'EXP Dates:\nBeg: {base_meta["b_date"]}\n'
         f'End: {base_meta["e_date"]}', base_stats),
        (f'CMP Dates:\nBeg: {cmp_meta["b_date"]}\n'
         f'End: {cmp_meta["e_date"]}', cmp_stats),
        (diff_head, diff_stats),
    )
    for i, (head, stats) in enumerate(sides):
        add_sidebar_text(fig, i, f'{head}\n\n{format_stats_block(stats)}')

    add_footer(fig, base_meta['id'])
    save_as_gif(fig, plotsdir,
                f'horiz_{cmp_meta["id"]}_{var.lower()}_{lev:g}.{season}.gif')


def plot_closeness(var, lev, base_da, exp_da, obs_da, base_meta, exp_meta,
                   obs_meta, same_window, plotsdir, season):
    '''
    Plots and saves one closeness figure for var at lev in one season:
      top    : Base - observation
      middle : experiment - observation
      bottom : |top| - |middle| (its stats include the mean)
    Top and middle are filled on one scale from the top field's robust max,
    with a vertical colorbar; bottom on its own scale, with a horizontal one.

    Sidebars: top and middle give Dates Used if obs_meta / exp_meta is
    Actual, else warn. Bottom gives Dates Used if same_window and both are
    Actual, warns of climatologies if both are Climatology, else of
    mismatched windows. Saved as
    horiz_<exp id>_<var>_<lev>_closeness_<obs id>.<season>.gif in plotsdir.
    '''
    top_diff = base_da - obs_da
    mid_diff = exp_da - obs_da
    bot_diff = abs(top_diff) - abs(mid_diff)
    top_stats = calc_stats(top_diff)
    mid_stats = calc_stats(mid_diff)
    bot_stats = calc_stats(bot_diff, include_mean=True)

    fig, (ax_t, ax_m, ax_b), cax_h = create_panel_figure()
    # Vertical colorbar in the right margin, centered on the top and middle
    # panels and spanning VCBAR_SPAN_FRAC of their extent
    extent = (PANEL_Y[0] + PANEL_H) - PANEL_Y[1]
    vcbar_h = extent * VCBAR_SPAN_FRAC
    cax_v = fig.add_axes([PANEL_L + PANEL_W + VCBAR_GAP,
                          PANEL_Y[1] + (extent - vcbar_h) / 2,
                          VCBAR_W, vcbar_h])
    fig.suptitle(f'{lev:g}-mb {VAR_DESCRIPTIONS[var]} (x $10^6$)   {season}',
                 fontsize=SUPTITLE_FONTSIZE, x=PANEL_L + PANEL_W / 2,
                 y=SUPTITLE_Y, ha='center')

    # Top and middle share a scale from the top field's robust max, padded by
    # CONTOUR_LEVEL_PAD; the bottom uses its own
    bounds_v, cmap_v, norm_v = get_symmetric_cmap(
        get_robust_max(top_diff) * CONTOUR_LEVEL_PAD)
    # The top panel's contours feed the vertical colorbar
    for ax, da in ((ax_t, top_diff), (ax_m, mid_diff)):
        lon, vals = add_cyclic_point(da)
        cf = ax.contourf(lon, da.lat, vals, levels=bounds_v, cmap=cmap_v,
                         norm=norm_v, extend='both', transform=DATA_CRS)
        if ax is ax_t:
            cf_t = cf
    bounds_h, cmap_h, norm_h = get_symmetric_cmap(
        get_robust_max(bot_diff) * CONTOUR_LEVEL_PAD)
    bot_lon, bot_vals = add_cyclic_point(bot_diff)
    cf_b = ax_b.contourf(bot_lon, bot_diff.lat, bot_vals, levels=bounds_h,
                         cmap=cmap_h, norm=norm_h, extend='both',
                         transform=DATA_CRS)

    obs_tag = (f"{obs_meta['id']} ({obs_meta['label']}, "
               f"{obs_meta['n_seas']})")
    for ax, meta in ((ax_t, base_meta), (ax_m, exp_meta)):
        ax.set_title(f"{meta['id']} ({meta['label']}, {meta['n_seas']}) "
                     f"\u2013 {obs_tag}")
    ax_b.set_title(f"Closeness to {obs_meta['id']}: "
                   "ABS(Top) \u2013 ABS(Middle)")
    for ax in (ax_t, ax_m, ax_b):
        format_map_axes(ax)

    cb_v = fig.colorbar(cf_t, cax=cax_v, orientation='vertical',
                        ticks=bounds_v)
    cb_v.ax.tick_params(labelsize=CBAR_TICK_FONTSIZE)
    relabel_colorbar_ticks(cb_v, bounds_v, allow_skip=False)
    cb_h = fig.colorbar(cf_b, cax=cax_h, orientation='horizontal',
                        ticks=bounds_h)
    cb_h.ax.tick_params(labelsize=CBAR_TICK_FONTSIZE)
    relabel_colorbar_ticks(cb_h, bounds_h)

    # Top uses obs_meta (Base is always Actual); middle uses exp_meta
    heads = []
    for meta in (obs_meta, exp_meta):
        if meta['label'] == 'Actual':
            heads.append(f'Dates Used:\nBeg: {meta["b_date"]}\n'
                         f'End: {meta["e_date"]}')
        else:
            heads.append('Warning:\nActual Dates\nNOT Used!')
    if (same_window and exp_meta['label'] == 'Actual'
            and obs_meta['label'] == 'Actual'):
        heads.append(f'Dates Used:\nBeg: {obs_meta["b_date"]}\n'
                     f'End: {obs_meta["e_date"]}')
    elif (exp_meta['label'] == 'Climatology'
          and obs_meta['label'] == 'Climatology'):
        heads.append('Warning:\nCloseness\nCalculated From\nClimatologies!')
    else:
        heads.append('Warning:\nCloseness\nCalculated From\nMismatched\n'
                     'Windows\n(see above)!')
    for i, (head, stats) in enumerate(zip(heads, (top_stats, mid_stats,
                                                  bot_stats))):
        add_sidebar_text(fig, i, f'{head}\n\n{format_stats_block(stats)}')

    add_footer(fig, base_meta['id'])
    save_as_gif(fig, plotsdir,
                f'horiz_{exp_meta["id"]}_{var.lower()}_{lev:g}_closeness_'
                f'{obs_meta["id"]}.{season}.gif')


# ==========================================================
# STEP 4: MAP & COLORBAR HELPERS
# ==========================================================


def create_panel_figure():
    '''
    Returns (fig, [top, middle, bottom], cax): a FIGSIZE figure with three map
    axes in PROJECTION at PANEL_Y (left PANEL_L, width PANEL_W, height
    PANEL_H), and a horizontal colorbar axis below them at CBAR_Y.
    '''
    fig = plt.figure(figsize=FIGSIZE)
    axes = [fig.add_axes([PANEL_L, y, PANEL_W, PANEL_H],
                         projection=PROJECTION) for y in PANEL_Y]
    cax = fig.add_axes([PANEL_L, CBAR_Y, PANEL_W, CBAR_H])
    return fig, axes, cax


def get_robust_max(da):
    '''
    Returns the 99th percentile of |da|, ignoring NaN; if below 1e-6, the max
    of |da| instead; never below 1e-6. Raises ValueError if da is all NaN.
    '''
    vals = np.abs(da.values)
    if np.all(np.isnan(vals)):
        raise ValueError(f'entire field is NaN ({vals.size} cells)')
    robust = float(np.nanpercentile(vals, 99.0))
    if robust < 1e-6:
        robust = float(np.nanmax(vals))
    return max(robust, 1e-6)


def draw_labeled_contours(ax, data, spacing_basis, field_desc):
    '''
    Draws data on ax: grey shading below zero, and black contour lines
    (negative dashed) spaced spacing_basis / 9, rounded up by
    round_up_to_nice. Lines reach data's robust max x CONTOUR_LEVEL_PAD, with
    at least 9 and at most MAX_CONTOUR_LEVELS each side of zero; a warning
    naming field_desc is logged if the cap is hit. Every third line outward
    from zero is labeled.
    '''
    extent = get_robust_max(data) * CONTOUR_LEVEL_PAD
    lat = data.lat
    lon, data = add_cyclic_point(data)

    # 9: divisor for line spacing, and minimum lines each side of zero
    spacing = round_up_to_nice(spacing_basis / 9)
    needed = int(np.ceil(extent / spacing))
    n_lines = max(9, min(needed, MAX_CONTOUR_LEVELS))
    if needed > MAX_CONTOUR_LEVELS:
        print(f'{TAG}    WARNING: {field_desc} robust extent ({extent:.3g}) '
              f'far exceeds contour spacing basis ({spacing_basis:.3g}) - '
              f'would need {needed:,} levels, capped at '
              f'{MAX_CONTOUR_LEVELS}. Field may be non-physical.')
    lines = spacing * np.arange(-n_lines, n_lines + 1)

    ax.contourf(lon, lat, data, levels=[-np.inf, 0], colors=['lightgrey'],
                alpha=0.9, transform=DATA_CRS)
    cs = ax.contour(lon, lat, data, levels=lines, colors='k', linewidths=1,
                    transform=DATA_CRS)

    mid = len(lines) // 2
    labeled = sorted(set(lines[mid::3]) | set(lines[mid::-3]))
    for txt in ax.clabel(cs, levels=labeled, inline=True,
                         fmt=lambda x: f'{x:g}', inline_spacing=15,
                         use_clabeltext=True):
        txt.set_bbox(dict(facecolor='white', alpha=0.8, edgecolor='none',
                          pad=1))


def add_cyclic_point(da):
    '''
    Returns (lon, vals): da's lon with lon[0] + 360 appended, and da's values
    with their first lon column appended, so contours span the map's seam.
    '''
    lon = np.append(da.lon.values, da.lon.values[0] + 360)
    vals = np.concatenate([da.values, da.values[..., :1]], axis=-1)
    return lon, vals


def get_symmetric_cmap(vmax):
    '''
    Returns (bounds, cmap, norm) for 15 bins centered on zero: bounds are the
    odd multiples of h = round_up_to_nice(vmax / 15) from -15h to 15h, so the
    middle bin spans -h to h. Colors are 17 even samples of RdBu_r: the first
    and last for under/over arrows, the middle bin transparent.
    '''
    h = round_up_to_nice(vmax / 15)
    bounds = h * np.arange(-15, 17, 2)
    samples = plt.get_cmap('RdBu_r')(np.linspace(0, 1, len(bounds) + 1))
    colors = samples[1:-1]
    colors[(len(bounds) - 1) // 2] = [1.0, 1.0, 1.0, 0.0]
    cmap = mcolors.ListedColormap(colors)
    cmap.set_over(samples[-1])
    cmap.set_under(samples[0])
    return bounds, cmap, mcolors.BoundaryNorm(bounds, cmap.N)


def round_up_to_nice(x):
    '''Returns the smallest 1, 2, or 5 x 10^n (n from -8 to 7) at least x.'''
    nice = np.concatenate([np.array([1., 2., 5.]) * (10 ** n)
                           for n in range(-8, 8)])
    return nice[nice >= x][0]


def relabel_colorbar_ticks(cbar, bounds, allow_skip=True):
    '''
    Labels cbar's ticks with bounds formatted by :g, on the x axis if cbar is
    horizontal, else the y axis. If allow_skip and any label is over 3
    characters with its decimal point removed (a '-' counts), labels are
    blanked in alternating pairs outward from zero, starting with the pair
    either side of it; the outermost labels are always kept.
    '''
    labels = [f'{b:g}' for b in bounds]
    if allow_skip and max(len(lab.replace('.', '')) for lab in labels) > 3:
        right = len(bounds) // 2
        left = right - 1
        for i in range(len(bounds)):
            if min(abs(i - left), abs(i - right)) % 2 == 0:
                labels[i] = ''
    if cbar.orientation == 'horizontal':
        cbar.ax.set_xticklabels(labels)
    else:
        cbar.ax.set_yticklabels(labels)


def format_map_axes(ax):
    '''
    Sets ax to global extent with black coastlines, x ticks every 60 degrees
    (0, 60E, ..., 60W, 0) and y ticks every 30 (90S to 90N) labeled at
    fontsize 9 with no tick marks, and grey dashed unlabeled gridlines at the
    same positions.
    '''
    ax.set_global()
    ax.coastlines(color='black', linewidth=1)

    # Tick positions are in the map's projected coordinates
    xticks = np.arange(-180, 181, 60)
    yticks = np.arange(-90, 91, 30)
    ax.set_xticks(xticks)
    ax.set_xticklabels(['0', '60E', '120E', '180', '120W', '60W', '0'],
                       fontsize=9)
    ax.set_yticks(yticks)
    ax.set_yticklabels(['90S', '60S', '30S', '0', '30N', '60N', '90N'],
                       fontsize=9)
    ax.tick_params(axis='both', length=0)
    ax.gridlines(xlocs=xticks, ylocs=yticks, draw_labels=False,
                 color='gray', alpha=0.5, linestyle='--', linewidth=0.5)


# ==========================================================
# STEP 4: SIDEBAR, FOOTER & SAVING
# ==========================================================


def calc_stats(da, include_mean=False):
    '''
    Returns {'max', 'min', 'std'} for a lat/lon field, plus 'mean' if
    include_mean. max and min are unweighted; std and mean are weighted by
    cos(latitude) over lat and lon. NaN cells are skipped throughout.
    '''
    w = da.weighted(np.cos(np.deg2rad(da.lat)))
    stats = {'max': float(da.max().values),
             'min': float(da.min().values),
             'std': float(w.std(dim=['lat', 'lon']).values)}
    if include_mean:
        stats['mean'] = float(w.mean(dim=['lat', 'lon']).values)
    return stats


def format_stats_block(stats):
    '''
    Returns the sidebar stats text: Max and Min, a blank line, then Mean (if
    in stats) and Std, each label padded to 5 characters.
    '''
    top = [f'Max: {format_stat_num(stats["max"])}',
           f'Min: {format_stat_num(stats["min"])}']
    bottom = [f'Std: {format_stat_num(stats["std"])}']
    if 'mean' in stats:
        bottom.insert(0, f'Mean:{format_stat_num(stats["mean"])}')
    return '\n'.join(top) + '\n\n' + '\n'.join(bottom)


def format_stat_num(val):
    '''
    Returns val with at most 5 digits (sign, decimal point, and 'e' not
    counted): fixed-point if it keeps at least as many significant figures as
    scientific notation, else scientific. Trailing zeros are kept, and a
    leading space stands in for '-' on positive values. If rounding adds a
    digit, one fewer decimal is shown, or scientific if none remain.
    '''
    if val == 0:
        return ' 0'
    sign = '-' if val < 0 else ' '
    av = abs(float(val))
    exponent = int(np.floor(np.log10(av)))

    # Fixed-point: significant figures and decimals that fit in 5 digits
    if exponent >= 0:
        int_digits = exponent + 1
        if int_digits > 5:
            fixed_sig, decimals = None, 0
        else:
            fixed_sig, decimals = 5, 5 - int_digits
    else:
        leading_zeros = -exponent - 1
        remaining = 4 - leading_zeros
        if remaining <= 0:
            fixed_sig, decimals = None, 0
        else:
            fixed_sig, decimals = remaining, leading_zeros + remaining

    # Scientific: significant figures that fit beside the exponent's digits
    sci_sig = max(5 - len(str(abs(exponent))), 1)

    if fixed_sig is not None and fixed_sig >= sci_sig:
        s = f'{av:.{decimals}f}'
        if exponent < 0 or float(s) < 10 ** (exponent + 1):
            return sign + s
        # Rounding reached the next power of 10, adding a digit
        if decimals > 0:
            return sign + f'{av:.{decimals - 1}f}'

    s = f'{av / 10 ** exponent:.{sci_sig - 1}f}'
    if float(s) >= 10:
        # Rounding pushed the mantissa to 10: bump the exponent
        exponent += 1
        s = f'{av / 10 ** exponent:.{sci_sig - 1}f}'
    return f'{sign}{s}e{exponent}'


def add_sidebar_text(fig, i, text):
    '''
    Places text in the left margin at SIDEBAR_X, left-aligned in MONO_FONT
    at SIDEBAR_FONTSIZE, with its top SIDEBAR_TOP_GAP below the top edge of
    panel i (0 = top, 1 = middle, 2 = bottom).
    '''
    y = PANEL_Y[i] + PANEL_H - SIDEBAR_TOP_GAP
    fig.text(SIDEBAR_X, y, text, va='top', ha='left',
             fontsize=SIDEBAR_FONTSIZE, fontfamily=MONO_FONT)


def add_footer(fig, base_id):
    '''Writes '(EXPID: base_id)' at the bottom left, in MONO_FONT.'''
    fig.text(FOOTER_X, FOOTER_Y, f'(EXPID: {base_id})',
             fontsize=FOOTER_FONTSIZE, ha='left', va='center',
             fontfamily=MONO_FONT)


def save_as_gif(fig, plotsdir, name):
    '''
    Saves fig to plotsdir/name as PNG data at 300 dpi (name ends in .gif,
    as the website requires), then closes it.
    '''
    fig.savefig(os.path.join(plotsdir, name), dpi=300, format='png')
    plt.close(fig)


# ==========================================================
# MAIN EXECUTION
# ==========================================================


def main():
    '''Runs Steps 1-4 for the Base experiment and every comparison.'''
    # Parse arguments
    parser = argparse.ArgumentParser(
        description='Velocity Potential and Streamfunction Pipeline')
    parser.add_argument('-source', required=True,
                        help='Root directory for the base experiment')
    parser.add_argument('-expid', required=True,
                        help='Base experiment identifier')
    parser.add_argument('-plotsdir', required=True,
                        help='Output directory for generated plots')
    parser.add_argument('-begdate', required=True,
                        help='Start date YYYYMM, or NULL')
    parser.add_argument('-enddate', required=True,
                        help='End date YYYYMM, or NULL')
    parser.add_argument('-season', nargs='+', required=True,
                        choices=list(SEASON_MONTHS.keys()),
                        help='One or more space-separated seasons')
    parser.add_argument('-cmpexp', nargs='*', default=[],
                        help=('Comparison dataset root directories, '
                              'space-separated (optionally colon-suffixed)'))
    args = parser.parse_args()

    # Build lists of comparison exps (numbered) and observation datasets.
    base_id = args.expid
    ds_config = build_dataset_config(args.source, base_id, args.cmpexp)
    all_ds_ids = list(ds_config.keys())
    obs_all = [k for k in all_ds_ids if k != base_id and (
        k in VERIF_CONFIG or 'MERRA' in k.upper() or 'ERA' in k.upper())]
    exp_all = [k for k in all_ds_ids if k != base_id and k not in obs_all]
    exp_labels = {
        exp_id: f'ExpCmp{i}' for i, exp_id in enumerate(exp_all, 1)}

    # Print opening summary with base exp, season/window, levels, and cmps
    print(f'\n{TAG}{"=" * 70}')
    print(f'{TAG} CHI/PSI PLOTTING PIPELINE')
    print(f'{TAG}{"=" * 70}')
    print(f'{TAG}  {"Base Experiment:":<18}{base_id}')
    print(f'{TAG}  {"Target Seasons:":<18}{", ".join(args.season)}')
    window_str = f'{args.begdate} to {args.enddate}' if (
        args.begdate != 'NULL' and args.enddate != 'NULL') else 'Full Record'
    print(f'{TAG}  {"Target Window:":<18}{window_str}')
    print(f'{TAG}  {"Levels:":<18}{len(TARGET_LEVELS)} '
          f'({format_level_list(TARGET_LEVELS)})')
    print(f'{TAG}  {"Comparisons:":<18}{len(exp_all)} Experiments, '
          f'{len(obs_all)} Observations')
    print(f'{TAG}{"-" * 70}')

    # STEP 1: discover available files for each dataset and resolve the working
    # window for base: explicit date range if requested, full record
    # (climatology) otherwise, dropping any requested season for which base is
    # missing a component month
    print(f'\n{TAG}STEP 1: Checking File Availability...')
    (ds_files, ds_months, exp_ids, obs_ids, skipped_ds, seasons
     ) = discover_datasets(args, ds_config, exp_all, obs_all, exp_labels)

    # STEP 2: resolve the window to use for each pairwise (base vs cmp) and
    # closeness (base & cmp vs obs) combo
    # PAIRWISE: use the overlap between base and cmp (actual) if that window
    # has sufficient coverage; otherwise keep base's set working window and use
    # cmp's full record (climatology) if it has sufficient coverage on its own,
    # dropping the cmp dataset if it does not
    # CLOSENESS: use the overlap among base, cmp, and obs together (actual)
    # if that window has sufficient coverage; otherwise fall back separately
    # to each of cmp's and obs's own already-resolved pairwise window with base
    # SUFFICIENT COVERAGE: defined by covering at least 2 years of every
    # calendar month needed by the requested seasons
    print(f'\n{TAG}STEP 2: Resolving Comparison Windows...')
    (exp_ids, obs_ids, pairwise_plan, closeness_plan, no_window_ds, reasons
     ) = build_window_plan(
         base_id, seasons, ds_months, exp_ids, obs_ids, exp_labels)

    # STEP 3: compute and cache each distinct dataset/season/window combo,
    # dropping any cmp dataset with a load fail (and any pair/triple it is in)
    print(f'\n{TAG}STEP 3: Processing Datasets...')
    print(f'{TAG}    - Calculate seasonal averages of U and V for each window')
    print(f'{TAG}    - Calculate chi and psi via Python windspharm')
    print(f'{TAG}    - Align datasets to fixed levels and horizontal grid')
    (exp_ids, obs_ids, window_cache, failed_ds) = compute_window_cache(
        base_id, ds_config, ds_files, seasons, reasons, exp_ids, obs_ids,
        exp_labels, pairwise_plan, closeness_plan)
    closeness_windows = {k: v for k, v in closeness_plan.items() if v is
                         not None and k[0] in exp_ids and k[1] in obs_ids}

    # STEP 4: generate plots for each season, pairwise/closeness, and level
    print(f'\n{TAG}STEP 4: Generating Plots...')
    print(f'{TAG}  {"Experiment Comparisons:":<25}'
          f'{", ".join(exp_ids) if exp_ids else "None"}')
    print(f'{TAG}  {"Observation Comparisons:":<25}'
          f'{", ".join(obs_ids) if obs_ids else "None"}')
    if failed_ds:
        print(f'{TAG}  {"Failed / Skipped CMPs:":<25}{", ".join(failed_ds)}')

    # Calculate and report number of expected plots for tracking
    season_plots = 2 * (sum(len(pairwise_plan[ds_id]['levels'])
                            for ds_id in exp_ids + obs_ids)
                        + sum(len(plan['levels'])
                              for plan in closeness_windows.values()))
    total_plots = season_plots * len(seasons)
    print(f'{TAG}  {"Expected plot total:":<25}{total_plots:,} plots over '
          f'{len(seasons)} seasons')

    # Loop through seasons, pairs/triples, and levels, tracking plots made
    total_made = 0
    for season in seasons:
        print(f'\n{TAG}  Plotting Season: {season}')
        season_made = 0
        # Comparison plots: base vs each comparison dataset
        for cmp_id in exp_ids + obs_ids:
            plan = pairwise_plan[cmp_id]
            for lev in plan['levels']:
                plot_pairwise(base_id, cmp_id, plan, window_cache, lev, season,
                              args.plotsdir)
                season_made += 2
        # Closeness plots: each base/experiment/observation triple
        for (exp_id, obs_id), plan in closeness_windows.items():
            for lev in plan['levels']:
                plot_triple(base_id, exp_id, obs_id, plan, window_cache, lev,
                            season, args.plotsdir)
                season_made += 2
        total_made += season_made
        print(f'{TAG}  Season {season} Complete: {season_made}/{season_plots} '
              f'made \u2192 Total: {total_made}/{total_plots}')

    # Collect every dropped dataset into one combined exclusion summary
    all_excluded = {**skipped_ds, **no_window_ds, **failed_ds}

    print(f'\n{TAG}{"=" * 70}')
    if all_excluded:
        print(f'{TAG}  Datasets Excluded ({len(all_excluded)}):')
        for ds_id, reason in all_excluded.items():
            print(f'{TAG}    {ds_id}: {reason}')
    print(f'{TAG} DONE. Step 4 generated {total_made:,} plots.')
    print(f'{TAG}{"=" * 70}\n')


if __name__ == '__main__':
    main()
