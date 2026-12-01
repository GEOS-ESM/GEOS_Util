# pyqp: the Python quickplot

(Developers: read `plots/HANDOFF.md` first: design, status, what is missing, how to test.)

A Python replacement for the GrADS quickplot of GEOS_Util (`plots/quickplot`, `landscape.script`, `portrait.script`).
It keeps the pages (layout, texts, statistics, colours) and the file names of the plots, so the web pages and
`moveplot` keep working.  Every plot is written as a palette PNG with a relative `.gif` link next to it.

## Use

    plots/quickplot.py all -source EXPDIR -season DJF JJA -out EXPDIR/plots_CLIM -flat \
                       -begdate YYYYMM -enddate YYYYMM [-cmpexp EXPDIR ...] [-cintdiff ON] [-ncpus N]
    plots/quickplot.py {iau,obs,template,horiz} ...       one family
    plots/quickplot.py viewer -source EXPDIR -out OUT/EXPID   static copy of the web pages (no PHP) for the plots in OUT/EXPID/<Year>/<SEASON>/

In the post job: set `PLOT_ENGINE: python` in `plot/plot.rc`.  `gcmpost.script` then submits ONE batch job
(`gcm_pyplot_<seasons>.<date>.j`, the header of `plot/gcm_plot.tmpl`) that runs `quickplot.py all` and, if
`PLOT_MOVE: ON`, the move job.  `moveplot` uses `rsync -L` so that the `.gif` links are copied as files.
Python needs numpy, netCDF4, h5py, matplotlib, PIL and cartopy (`post/find_python plots` looks for one;
`POST_PYTHON` in `post/post.rc` overrides).  Workers: half of the cores of the node (at most 32), `-j` / `-ncpus` to change.

## Families and names

| family | module | files | made from |
|---|---|---|---|
| IAU error maps | `iau.py`, `gencmp.py` | `hdiag_<STAT>_<CMP>_<EXPORT>.<GC>_<LEV>.<SEASON>` | DUDT/DVDT/DTDT/DQVDT_ANA vs MERRA-2 |
| IAU zonal sections | `iauz.py` | `..._z`, `_zlog30`, `_zlog0.1` | genpltz |
| genplot (model vs MERRA-2, ERA5, observations, other experiments) | `genplot.py`, `obsplots.py`, `obs.py` | `<NAME>_<TAG>.<SEASON>` | the `run genplot` lines of portrait.script, VERIFICATION.*.rc, modform/obsform |
| closeness | `closeness.py` | `<NAME>_<CMP>_closeness_<REF>.<SEASON>` | with `-cmpexp` |
| template (mean maps and zonal means of every field) | `template.py`, `tplplots.py` | `hdiag_<EXPORT>.<GC>_<LEV|z|zlog10>.<SEASON>` | the `run template` lines of landscape.script |
| prognostic horizontal | `hcmp.py`, `hcmpplots.py` | `horiz_<TAG>_<pname>_<LEV>.<SEASON>` | hcmp2 + hplt (configuration read from hplt by `gsrun.py`) |
| prognostic zonal | `zcmp.py` | `horiz_<TAG>_<pname>_z<PTOP>`, `_zlog<PTOP>` | progz + zplt |
| variances / covariances | `quad.py`, `quadplots.py` | `horiz_<TAG>_<Var_X\|Cov_X_Y><p\|s>_<LEV>`, `zonal_<TAG>_<Var_X\|Cov_X_Y>_<100\|1\|vint>` | quad/hquad, zquad |
| gravity-wave drag | `gwd.py` | `gwdudtz_1/2`, `gwdvdtz_1`, `gwdtdtz_1`, `gwds1-3` | gwd/ |
| precipitation | `precip.py` | `precip2`, `precipz_<OBS>` | precip/ |
| radiation zonal, ozone | `rad.py` | `radz`, `radz2`, `ozone` | rad/ |
| TOA zonal | `toa.py` | `toa_radz[_cc5]_<OBS>` | olr/olr_z |
| zonal-mean line plots | `lcmp.py` | `line_<EXPORT>_z`, `line_<EXPORT>_lats` (ecops, ecinterim, gdas1, MERRA2) | lcmp/ |
| QBO | `qbo.py` | `QBO_<TAG>` (year level) | zcmp1/qbo |
| residual circulation | `res/process_and_plot_residual.py` (already Python) | `EP_Flux_*`, `WSTAR_*` | run by `runall` |
| time series | `tseries.py` | `PS_TIME_SERIES`, `RAD_TIME_SERIES`, `RAD_TIME_SERIES_CLIM` (year level) | tseries/ |

The configuration of the plots (titles, factors, levels, colours) is read from the GrADS side: `grads_util/plot.rc`,
`<NAME>/plot.rc`, `rgbset.gs`, `modform.gs`, `formulas/*.gs` and the configuration blocks of hplt/zplt, so the
python plots follow the scripts.

## Checks against GrADS

The numbers printed on the plots were compared with the GrADS plots on the intranet server (AMIP v11.12.0-rc1 JJA
1980-1994 and E102 January 2026).  See `/discover/nobackup/projects/gmao/g6dev/pub/quickplot_py/index.html` (the plan
page, with the sample pairs) for the results and the log.

## Not made yet

CHI and PSI (velocity potential, stream function), the closeness of the hdiag pages, `Taylor`, `time series`, `quads`,
the line plots of lcmp, QBO, vortex, EP flux and residual, diurnal, the GWD / precipitation / radiation special scripts,
the aerosol comparisons of genplot_2G.
