# Handoff: the Python quickplot (pyqp) and the Python post-processing

Status as of 1 December 2026.  Written by Bill Putman (with an AI coding assistant) for Michelle, who takes over development.
Read `plots/PYQP.md` for how to use it; this file is about how it is built, what was checked, what is missing and what to do next.

## 1. What this is

The GrADS `quickplot` of GEOS_Util (`plots/quickplot`, `landscape.script`, `portrait.script` and the ~70 GrADS scripts below them) and the
GrADS-era post-processing (`time_ave.x`, `gcmpost.script`, `gcmclim.script`) are slow and expensive.  This branch replaces them with
Python code that keeps **the look of the pages, their texts and numbers, and the file names**, so that `moveplot` and the intranet web
pages (PHP, they live only on the server) keep working unchanged.

Measured (E102, January, same experiment/partition, `sacct`; details and caveats in the plan page):

| | GrADS | Python |
|---|---|---|
| plots for one month | 10 jobs, 54.8 node-hours, 6 h 36 min wall, 8,076 GIFs | 1 job, 0.37 node-hours, 22 min, 5,135 plots |
| post of one month (10 collections) | 256 core-hours in 10 jobs | `time_ave.py` 9-17x faster per collection, one job per month |

The GrADS count is larger because some families are not ported yet (section 6).

## 2. Where everything is

| what | where |
|---|---|
| repo (git worktree of GEOS_Util) | `/gpfsm/dnb08/projects/p38/GIT/GEOS_Util_pyqp` |
| branch / remote | `feature/wputman/pyqp` / `origin` = `git@github.com:GEOS-ESM/GEOS_Util.git` (branch point: `main` at the time, `main` has moved on by ~26 commits) |
| python code | `plots/pyqp/*.py` (about 8,000 lines, 36 modules), command `plots/quickplot.py` |
| post code | `post/time_ave.py`, `post/tem.py`, `post/dedup_holding.py`, `post/find_python`, `post/compare_nc.py`, `post/compare_tem.py`, edits of `post/gcmpost.script`, `post/post.rc`, `post/plot.rc`, `plots/moveplot` |
| helper scripts | `plots/pyqp/tools/` (scratch experiment for gcmpost tests, batch job for families, reference download, frame measuring) |
| plan / log / performance page | `/discover/nobackup/projects/gmao/g6dev/pub/quickplot_py/index.html` (keep the Performance and How-to sections current; newest log entry first) |
| sample site (static copy of the web pages, made by `quickplot.py viewer`) | https://portal.nccs.nasa.gov/datashare/g6dev/quickplot_py/DEV_v12_L072_C360_RFCST-FP_E102/index.html  (on disk: same path under `pub/quickplot_py/`) |
| test experiment | `/gpfsm/dnb08/projects/p38/REPLAY/DEV_v12_L072_C360_RFCST-FP_E102` (E102, Dec 2025 and Jan 2026 monthly files).  **Never modify it.**  Do not write into it. |
| comparison datasets | `/discover/nobackup/projects/gmao/share/gmao_ops/verification/` (MERRA2_MEANS, ERA5_Monthly, CERES, ..., `lwmask`) |
| python used for all tests | `/usr/local/other/GEOSpyD/26.7.2-0/2026-10-16/envs/py3.14/bin/python3` (numpy, netCDF4, h5py, matplotlib, PIL, cartopy, xarray, scipy) |
| GrADS originals (the specification) | `plots/<family>/` in this repo (same files as the install), plus `plots/grads_util/` (`plot.rc`, `rgbset.gs`, `genplot.gs`, `makplot.gs`, `closeness.gs`, `hplot`, `zplot`, `template`, ...) |
| real GrADS plots to compare with | `https://polar.gsfc.nasa.gov/intranet/research/modeling/agcm/geos5/<EXPID>/<Year>/<SEASON>/<name>.<SEASON>.gif` (PNG data in a .gif name; AMIP `v11.12.0-rc1_L072_C90_AMIP` and E102 are there) |

## 3. How it is built (read this before changing anything)

1. **The GrADS scripts are the specification, and they are read, not retyped.**  Plot lists come from the `run ...` lines of
   `portrait.script` / `landscape.script`; titles, factors, levels, colours from `grads_util/plot.rc`, `<NAME>/plot.rc`, `rgbset.gs`,
   `modform.gs`/`obsform.gs`, `formulas/*.gs`, `VERIFICATION*.rc`, and the configuration blocks of `hplt`/`zplt`/`hplot`/`zplot` which a
   small GrADS-script interpreter (`gsrun.py`) runs.  If a GrADS script changes, the python follows.  Page rows/columns of the web pages
   were scraped once from the real PHP pages into `pagespec.py` (matrix, list and cell pages).
2. **Output**: every plot is a palette PNG plus a relative `.gif` symlink beside it (`page.Page.save`).  Portrait 753x1000, landscape
   1200x903.  `moveplot` uses `rsync -L` so the links arrive as files.  Layout: `-flat` writes `<name>.gif` into `plots_CLIM` / `plots_Y<year>`
   as GrADS did; `-year Y2026` writes `OUT/Y2026/<SEASON>/` for the static viewer (`layout.plotdir`).  Year-level plots (QBO, time series)
   go to `OUT` or `OUT/<year>/`.
3. **Data access**: `gencmp.Source` = an experiment or a verification set with a `HISTORY.rc`; `Source.locate(export, gc)` returns
   (collection, alias, scale); `series.MonthlySeries` (netCDF monthly files) and `obs.ObsSeries` (GrADS binary descriptors: big/little
   endian, `yrev`, `zrev`, `zdef`, sequential, templates) give months; `genplot.seasonal()` and `template.seasonal_zonal()` make seasonal
   means exactly as the GrADS `seasonal` does (mean over calendar months of per-calendar-month means; Actual vs Climatology via
   `series.Season`).  GrADS variable names are case-insensitive: use `series.find_var`.
4. **Pages** are drawn with matplotlib in inches of the virtual GrADS page (`page.py`: panels, colour bars as `cbarn.gs`, 256-colour
   PNG).  Positions were measured on real plots with `tools/frames.py`.
5. **Parallelism**: one family module = `*plots.py` runner with a fork `Pool`; `runall.run()` calls the families; `quickplot.py all`.
   Default workers: half of the cores (max 32).  Milan nodes: 126 usable cores, 512 GB.
6. **Families that were already Python** (`res/process_and_plot_residual.py`, `diurnal/plot_diurnal_imerg_amp_phs.py`) are run by
   `runall._script_family` as subprocesses.

GrADS quirks that are reproduced on purpose (do not "fix" them without checking the real plots): `maskout` keeps zeros; IAU `_z` panels
saturate because rc CLEVS are applied after the field scaling; `qn=-2` scaling in genpltz; hplt grey shading with colours 84/85 =
(204,204,204)/(137,137,137); colours not defined by `rgbset.gs` are drawn grey; `set black` suppresses contours within +-0.99 cint (zero
line); `1mon` time steps; hatched colours from `rgbset.gs` tiles; statistics use cos(lat) weights on the grid of the field (`grid.aave`,
`aave_native`).

## 4. Module map (family -> module -> GrADS source -> file names)

| family | modules | GrADS source | files |
|---|---|---|---|
| IAU error maps / sections | `iau.py`, `gencmp.py`, `iauz.py` | gencmp, gencmpz, genpltz | `hdiag_{STD,RMS,BIAS}_<CMP>_<EXPORT>.<GC>_<LEV>`, `_z`, `_zlog30`, `_zlog0.1` |
| obs / reanalysis comparisons (genplot) | `genplot.py`, `obsplots.py`, `obs.py` | genplot.gs, genplt, makplot, `modform`/`obsform`, VERIFICATION rc | `<NAME>[_LOG]_<TAG>`, `_LAND`, `_cc5` |
| closeness | `closeness.py` (called by `obsplots`) | closeness.gs | `<NAME>_<CMP>_closeness_<REF>` (needs `-cmpexp`) |
| template maps / zonal means | `template.py`, `tplplots.py` | template, hplot, zplot | `hdiag_<EXPORT>.<GC>_<LEV|z|zlog10>` |
| prognostic horizontal / zonal | `hcmp.py`, `hcmpplots.py`, `zcmp.py`, `gsrun.py` | hcmp/, zcmp/ | `horiz_<TAG>_<pname>_<LEV>`, `_z<PTOP>`, `_zlog<PTOP>` |
| variances / covariances | `quad.py`, `quadplots.py` | quad/ | `horiz_<TAG>_<Var_X|Cov_X_Y><p|s>_<LEV>`, `zonal_<TAG>_<..>_<100|1|vint>` |
| gravity-wave drag | `gwd.py` | gwd/ | `gwdudtz_1/2`, `gwdvdtz_1`, `gwdtdtz_1`, `gwds1-3` |
| precipitation | `precip.py` | precip/ | `precip2`, `precipz_<OBS>` |
| radiation zonal / ozone / TOA zonal | `rad.py`, `toa.py` | rad/, olr/olr_z | `radz`, `radz2`, `ozone`, `toa_radz[_cc5]_<OBS>` |
| zonal line plots | `lcmp.py` | lcmp/ | `line_<EXPORT>_z`, `line_<EXPORT>_lats` |
| QBO | `qbo.py` | zcmp1/qbo | `QBO_<TAG>` (year level) |
| residual circulation, diurnal | `runall._script_family` | res/, diurnal/ | `EP_Flux_*`, `WSTAR_*`, diurnal |
| time series | `tseries.py` | tseries/ps, rad | `PS_TIME_SERIES`, `RAD_TIME_SERIES`, `RAD_TIME_SERIES_CLIM` |
| web pages | `viewer.py`, `listview.py`, `listpages.py`, `matrixview.py`, `cellview.py`, `pagespec.py` | the PHP pages (not in the repo) | `index.html`, `pages/*.html` |

`quickplot.py all -family ...` selects families; the default is all of them.  The post hook is in `post/gcmpost.script` (section
"Python quickplot", `PLOT_ENGINE: python` in `plot/plot.rc`): one batch job (header from the experiment's `gcm_plot.tmpl`) runs
`quickplot.py all` and then the move job.

## 5. Post-processing (done earlier in this branch, all verified)

* `post/time_ave.py`: drop-in for `time_ave.x` (same flags, names, attributes), parallel reads, compressed output (deflate 1 + shuffle).
  `TIME_AVE_ENGINE: python|fortran` in `post.rc`; if the python engine fails the script falls back to `time_ave.x`.  Verified against the
  Fortran output (bit-identical primary fields, `Var_` within float32 rounding; `post/compare_nc.py`).  `post/tem.py` ports `TEM.F90`
  (TEM_Diag within 1.7e-4 of the field maximum; `compare_tem.py`).
* `gcmpost.script`: one post job per month for all collections (instead of one per collection), no archive submit (archive stays off),
  duplicate monthly/diurnal files are linked instead of copied; `post/dedup_holding.py` lists/links/removes second copies in `holding/`
  (39.6 GB were removed from E102 with it).  Diurnal default behaviour unchanged.
* Not done: the seasonal climatology cache that would replace `gcmclim.script` (plan item P3; needed for very long AMIP runs).

## 6. What is not done (priority order) and how to start

1. **Taylor diagrams** (68 plots, `taylor_<NAME>_{1,2}`): held on request.  GrADS: `plots/taylor/taylor_*.gs` (9 scripts), `grads_util/taylor.gs`
   (statistics: regrid to 1x1, mask where either is undefined, normalized std and correlation), `taylor_plt.gs` + `taylor.graph1/2` (page,
   five seasons, markers), stored results of other runs in `verification/taylor/<EXPID>_taylor_<NAME>.data` (read by `taylor_read.gs`) and
   written by `taylor_write.gs` for the current run.  Real plots: `Y2026/taylor_*.gif`.  Plan: `taylor.py` that computes the five
   seasonal (std, corr) pairs per variable and draws the diagram; the data files are plain text, two numbers per season in the order
   djf jja mam son ann.
2. **Comparison time series** `RAD_TIME_SERIES.<OBS>`, `PME_TIME_SERIES.<OBS>`, `TPW_TIME_SERIES.<OBS>`, KE and aerosol time series
   (`tseries/pme*, tpw*, ke*, aeroplot`).  The real E102 versions are empty (the observations do not overlap the 2-month run), so test on a
   longer experiment (AMIP `v11.12.0-rc1_L072_C90_AMIP`, plots on polar).
3. **hdiag closeness** (gencmp with `-cmpexp`) and the `closeness` family check on more fields (only OLR vs CERES_EBAF-4 was compared, AMIP JJA).
4. **CHI / PSI** (velocity potential, stream function; 44 plots in the `horiz` page): needs a Poisson solver on the sphere (`hcmp/` uses
   GrADS `hcurl`/`hdivg`+ `psi/chi` scripts).
5. **Vortex** (`zcmp1/vortex`, not linked on the real E102 page), **Meridional streamfunction / residual circulation old pages**,
   `zonal_<TAG>_<pname>` cross sections (`zcmp/zcmp`, shown grey on the real E102 page too).
6. **lcmp**: MERRA-1 (files not on disk) and NCEP-R2 (GRIB; needs `cfgrib`/`pygrib`) curves are not drawn; the real page has them.
7. **Viewer**: the `quads` page lacks the real type dropdown (Transient/Stationary are two tables instead); the JavaScript dropdowns of
   all viewer pages have **never been run in a browser** (no browser on the machines used).  Check them first.
8. **Known small differences** (not bugs to chase first): fonts and stroke widths, 256-colour PNG, the `rbrange` rainbow of `radz`/`radz2`
   is approximated (`rad.STOPS`), `gwds1` colours are more saturated than GrADS, vector density of `gwds2`, matplotlib contour label
   placement, `precipz` legends, the `time_ave`-style means of the time series differ in the 4th-5th digit (GrADS 246.038, python 246.039 for
   the E102 TOA budget; not explained).
9. **P3**: the seasonal climatology cache (write `clim.Mxx`/season files from the calendar-month sums so `gcmclim.script` can go).
10. **Diurnal** needs months that overlap IMERG; it is skipped on E102 (message `No overlapping months`).

## 7. How to test (there are no unit tests yet; this is how everything was checked)

* **Numbers on the pages**: every GrADS page prints Mean/Std/Max/Min and scale factors.  Download the real plot
  (`plots/pyqp/tools/fetch_reference.sh`), run the python family for the same experiment and window, compare the printed numbers
  (4-5 digits agree for all ported families) and look at both images.
* **Link sets of web pages**: compare the file names that a real saved page links to with the plots the viewer links
  (tendency 1078/1078, turbulence 198, moist matrices, aerosols 422 and 26, quads, ...).  Real pages: `.../pages/<name>.php?...`.
* **Production test of the post hook** (what was done on `geosgms`):
  `plots/pyqp/tools/setup_scratch_experiment.sh SRC SCRATCH PART ACCT python`, then `GEOSUTIL=<snapshot of the repo> gcmpost.script -source SCRATCH -plots JAN -begdate YYYYMM -enddate YYYYMM`.
  **Run it from a frozen copy** (`git archive HEAD plots post | tar -x -C snap`): editing the repo while the job runs breaks workers
  (that happened once).  The same recipe with ENGINE `grads` and a GEOSUTIL install (e.g. `GEOSgcm/install-Aggressive`) gives the GrADS timing.
* **Families on a compute node**: `plots/pyqp/tools/run_families.sbatch`.  Use `HDF5_USE_FILE_LOCKING=FALSE`.
* Suggested next step for quality: turn the checks above into a regression test that stores the printed statistics of a few reference
  pages and fails when they move (pytest, small test experiment).

## 8. Practical notes and gotchas

* The shell on Discover is tcsh: use `bash -c` or script files; no heredocs in one-line commands.
* Never read `/css` from compute nodes (hangs).  All data used here are on `/discover/nobackup`.
* Memory: the family job peaks at ~50 GB; 126-core `geosgms`/`gmaodev` nodes are enough.  `gmaodev` was fully allocated for hours; `geosgms` (account g0620) worked.
* The queue/accounting: `squeue -u` does not list `geosgms` jobs here; use `sacct -j`.
* `Season` decides Actual/Climatology: a comparison dataset that covers the model window is "Actual", otherwise all its months are used.
* Closeness exists only with a user `-cmpexp`; E102 has none.
* `viewer` pages are static copies named `pages/<name>.<year>.<SEASON>.<selectors>.html`; the real site is PHP and is not in this repo.
* `plots/CMakeLists.txt` installs every sub directory of `plots/` (including `pyqp/` and its `data/` coast lines) and `quickplot.py`;
  nothing else is needed for the install.  `plots/pyqp/data/ne_110m_coastline.*` is Natural Earth public-domain data; `PYQP_COASTLINE` overrides it.
* The history has several commits with the same message ("gravity-wave drag pages"): they were made by a repeated commit script.  Squash
  them (and the other small ones) when you open the pull request.

## 9. Suggested pull request

Open a PR from `feature/wputman/pyqp` to `main` after merging/rebasing `main` (26 commits ahead).  Suggested split: (a) `post/` (time_ave.py,
tem.py, gcmpost changes, dedup), (b) `plots/pyqp` core + families, (c) viewer.  Switch `PLOT_ENGINE` default to `python` only after a
production month has been compared by the users of the plots and the Taylor family (item 1) is done; the GrADS path is kept as the `else`
branch and as `PLOT_ENGINE: grads` (the default now).
