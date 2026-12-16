# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Updates for MAPL3]

### Changed

- Migrate `use MAPL_ConstantsMod` to `use MAPL_Constants` in 18 source files for MAPL3 compatibility (fixes #191)
- Modified interfaces for variables gFTL container to be V2.  Changes include
  - `%key()` becomes `%first()`
  - `%value()` becomes `%second()`
  - `begin()` and `end()` become `ftn_begin()` and `ftn_end()` respectively.
  - `iter%next()` goes to top of loop instead of bottom.
  - any other `iter%next()` for a `cycle` statement should be deleted.

## [Unreleased]

### Added
- Added agent-oriented architecture documentation (`AGENTS.md`, `docs/ARCHITECTURE.md`, `docs/decisions.md`, one `ARCHITECTURE.md` per tool directory)
- Added plots for EDMF
- Added new column and cloud variables and fixed bugs.

- Added `ruff.toml` for `pre/remap_restart`
- Added a GitHub Action (`python-lint.yml`) that runs `ruff` and `ty` on `pre/remap_restart`
- Added Python ignores (`__pycache__/`, `.ruff_cache/`, `.pytest_cache/`, `.venv/`) to the root `.gitignore`
- `remap_restarts` now extracts archived restart tarballs named `<expid>.rst.YYYYMMDD_HHz.tar` into `<out_dir>/rst_tmp_<ymdh>/` when no unpacked `fvcore_internal` restart is present in the input directory
- Added new python chi and psi plots and formula for EDMF_MFC.

### Changed

- Updated plot seasons in plot.rc
- Remove old node specifications in `g5fcst_stats.pl`
- Cleaned up `pre/remap_restart` Python code per ruff: explicit imports in place of star imports, context managers for file handling, `sys.exit()` in place of `exit()`, and other style fixes
- `remap_restarts` now makes v14 the default BCs version in the interactive questions; v12 remains in the main menu, and v11, v13 and v15_BETA remain under "Other"
- `remap_restarts` now removes its scratch directories (`InData/`, `OutData/`, `upper_data/`, `ana_data/`) after a successful remap
- Subprocess failures in `remap_restarts` now raise an error instead of being ignored
- `remap_params.yaml` is now written without line wrapping

### Fixed
- Fixed stats_v2/stats.py to handle infinite values (like D2m over Antarctica)
- Updated CMakeLists for plots_v2 directory under install

- Fixed `shutil.remove` calls (now `os.remove`) in `remap_other_restarts.py`
- Fixed a `TypeError` in `remap_utils.py` when `bc_version` is missing
- Fixed a trailing space after `bc_base:` in the generated `remap_params.yaml`
- `get_resolutions` in `remap_utils.py` now raises a clear error if `agrid` or `ogrid` is missing
- Fixed `KeyError: 'input:shared:stretch'` in `remap_utils.py` when `fvcore_info()` did not populate `input:shared:stretch`, and exit with a clear error if no `fvcore_internal` restart or matching `.rst.YYYYMMDD_HHz.tar` tarball is found

### Removed

### Deprecated

## [3.0.4] - 2026-10-05

### Changed

- Updated vortex/zonal-mean comparison plots to handle NH vs SH separately and improve seasonal climatology
- Changed post-processing workflow in `post/gcmpost.script` so climatology files are now batched as background jobs instead of running inline
- Set plotting status to `OFF` in `post/plot.rc` to disable automatic spawning of plot jobs
- Changed post-processing workflow further to correct bugs, utilize parallel processing, and make subject to a flag in plot.rc.
- Updated ISCCP plotting to use newer dataset and removed ERA interim for plotting.

### Fixed

- Minor fixes and generalizations to `pchem_species_generation` scripts

## [3.0.3] - 2026-09-23

### Added

- Added new pchem tendency and nccn plots

### Changed

- Copy route and issm restarts when remapping

## [3.0.2] - 2026-09-03

### Added

- Added new diurnal precip plots and python residual plots and optimized plot order. - #259

### Changed

- Made names of restarts like lake, landice, route more specific to lake_internal, landice_internal and route_internal

### Fixed

- Fixed typo "ROUE", it should be "ROUTE"
- Edited plot.rc to apply a -1 factor and correct titles to aerosol scavenging (*SV) export plots and corrected genplot.gs to avoid qname_not_found in plot titles.

## [3.0.1] - 2026-07-16

### Changed

- Added choices for remapping restart files for o720 (1/2-deg tripolar) and o2880 (1/8-deg tripolar) in MOM6 coupled exps

### Added

- Added new geosgcm_prog exports to plots
- Added IMERG precip plots
- Added Milan nodes to fcst_stats

### Fixed

- Corrected plotting to treat HadCRU temperature as T2M not tskin; fixed qname_not_found titles when closeness was called from gencmp.gs; corrected SPEED/UU10M verification RCs.
- Update `moveplot` and `movestat` for use on polar which is now `noexec`
- Updated stats.py to accept multi-timestep analysis files and calculate Q2m from D2m and PS.
- Updated stats.py and yaml templates to accept any datetime tag or shift (including minutes and seconds) and an expid tag. Padded time/memory limits in stats.run based on experience.
- Updated stats/plots scripts to fix log axes for corcmp zonal plots, add an additional_pairs option for corcmp comparison plots, add a check for pre-existing valid stats files, and fix dataset search to iterate through matches
- Updated stats.py to allow for for non-datetime forecast lead hour tags in templates and correct a bug preventing saving of stats files.

## [3.0.0] - 2026-05-28

### Added

- Added choice 'blank' for qos in remap_restart python pacakage
- Added hydrostatic question in remap_restart python pacakage
- Added function to remap from stretched restarts to stretched restarts
- Added remapping for GEOS-IT restarts
- Added new res C1120
- NOTE: If running on SLES15 remap tests will not be zero diff for GOCART RST but are zero diff for all other
- Add support for v14 BCs
- Add SLURM/PBS job submission capability to lake-landice remapping, bringing it in line with upper-air and catch remapping (batch queues on both NAS and NCCS)
- Add `reservation` field to `remap_params.tpl` and all test YAML files
- Add `split_saltwater` field to `remap_params.tpl` and all test YAML files

### Changed

- Migrate `post/` files (`AI_prs2eta.F`, `gg2fv.F`, `era5_prs2eta.F`, `ec_prs2eta.F`, `gg2eta.F`, `mpi_util.F`, `ec_eta2fv.F`) from `use MAPL_BaseMod, only: MAPL_UNDEF` to `use MAPL_Constants, only: MAPL_UNDEF` (MAPL#4857)
- Update `movestat` to allow for multiple seasons
- Update `remap_restarts.py` to first ask about remapping from GEOS-IT, then ask about MERRA-2. Add detection of MERRA-2 path as well
- Comprehensively updated aerosol plotting with added plots and features
- Restrict SLURM `--constraint` to `mil` (milan) only at NCCS in `remap_catchANDcn.py`, `remap_lake_landice_saltwater.py`, and `remap_upper.py`
- Updated wind and velocity surface plots with bugfix
- Comprehensively updated moist plotting with added plots and features
- Added convective mass flux plotting with bug fixes for exports with aliases that include underscores
- Added additional aerosol exports to plots

### Fixed

- Fixed a bug in gcmpost.script that prevented MAPL monthlies from being copied out of holding when a segment ended on the last day of a month.
- Corrected an issue where tags like ":V" after cmp exps were resulting in "ctag" showing up in filenames and labels for some plots
- Due to GRADS variable name character limits, the actual or climatology labels for some plots were being inaccurately overwritten if models names began with the same characters before punctuation (or crashed due to long exp names if 8 characters or longer without punctuation); these variable names now utilize expid numbers instead of model names
- Corrected LWP plot command in portrait.script to only include LWP not CCWP
- Edited gcmpost.script to move up the location of $SOURCE/plot/.quickplotrc to restore missing plots from landscape.list for some users.
- Edited makplotz.gs to prevent blank or fake zonal line plots from being created
- Fix `{Bin}` unexpanded string in `remap_lake_landice_saltwater.py` by substituting the resolved `bindir` variable before constructing `esma_mpirun` command strings
- Remove forced `-f` flag from `nccmp` comparison in `test_remap_restarts.py`
- Removed duplicates from portrait.script that were created as a result of merging previous pull requests
- Updated moveplot to not crash with filenames included double colons
- Updated plotting scripts to ignore comments in HISTORY.rc
- Updated gencmpz to handle export names which include double colons (like genplot_2G does)


## [2.1.17] - 2026-05-20

### Added
- stats_v2 directory with scripts to process forecast stats and create stats plots and scorecards
- support for v14 bcs

### Changed
- updated topo path

### Fixed
- corrected fatal capitalization issue in plots/configure

## [2.1.16] - 2026-05-07

### Added
- Initial commit of `stats_v2` directory with scripts to process forecast stats and create stats plots and scorecards.

### Changed
- Updated plotting scripts for bug fixes and additional exports.

### Fixed
- Fixed rename of "lake_landice_saltwater" to "other_restarts" in remap_restarts test script.

## [2.1.15] - 2026-04-15

### Added

- Handling of river routing restarts.

### Changed

- Reduce the default number of PLOT_JOBS

## [2.1.14] - 2026-04-09

### Fixed

- Update `binarytile.F90` to open the text tile files as read-only and allow longer paths
- Edited gcmpost.script to move up the location of $SOURCE/plot/.quickplotrc to restore missing plots from landscape.list for some users.
- Corrected LWP plot command in portrait.script to only include LWP not CCWP
- Corrected an issue where tags like ":V" after cmp exps were resulting in "ctag" showing up in filenames and labels for some plots
- Fixed incorrect labeling of model data as actual or climatological in some plots
- Updated makplotz to prevent blank or fake zonal line plots from being created
- Updated `test_remap_cases.yaml` to point to baselines consistent with v11
- Updated plotting scripts for bug fixes and additional exports

## [2.1.13] - 2026-03-19

### Added

- BLEND-OSTIA-REYNOLDS.pl - script to control real-time update of BCS(SST)

### Changed

- update blend_bcs.pl to accommodate handling of slurm contraint.

- Update `remap_restarts.py` to first ask about remapping from GEOS-IT, then ask about MERRA-2. Add detection of MERRA-2 path as well
- Restrict SLURM `--constraint` to `mil` (milan) only at NCCS in `remap_catchANDcn.py`, `remap_lake_landice_saltwater.py`, and `remap_upper.py`

### Fixed

- Corrected an issue where tags like ":V" after cmp exps were resulting in "ctag" showing up in filenames and labels for some plots
- Due to GRADS variable name character limits, the actual or climatology labels for some plots were being inaccurately overwritten if models names began with the same 8 characters; these variable names now utilize expid numbers instead of model names
- Corrected LWP plot command in portrait.script to only include LWP not CCWP
- Edited gcmpost.script to move up the location of $SOURCE/plot/.quickplotrc to restore missing plots from landscape.list for some users.

## [2.1.12] - 2026-01-07

### Fixed

- Add a message to `remap_restarts` indicating the removal of MERRA-2 restarts from `/archive`
- Update `TEM` to be an object library in `CMake`.
- Make `TEM.F90` a module to try and avoid build race conditions and build as object library in CMake to avoid Intel parallel build issues.

## [2.1.11] - 2025-09-16

### Fixed

- Fix for All-Times Transport Diagnostics
- Fixed issues keeping zonal mean plots from working when experiments had different levels/times
- Update `movestat` to extract seasons in files with dots in the name


## [2.1.10] - 2025-08-29

### Added

- Added cnclm51 remapping

### Changed

- Expand user home path '~' in remap python scripts
- Moved from `f2py2` to `f2py3` to enable removal of Python 2 support

### Fixed

- Fixed issue with SLES15 in remapping
- Fix for All-Times Transport Diagnostics
- Update `movestat` to extract seasons in files with dots in the name
- Provide default "zoom" value for remap_restarts yaml file

### Removed

- Remove `regrid.pl`
- Removed detection of OS at NCCS as it is all SLES15 now


## [2.1.9] - 2025-06-25

### Fixed

- Fixed issue with saltwater splitting

## [2.1.8] - 2025-05-15

### Changed

- remap_restarts package: bug fix and minor change to accommodate GEOSldas requirements (#137)

## [2.1.7] - 2025-04-23

### Changed

- Remapping seaicetherom_import_rst and saltwater_import_rst if they are in the restart directory

### Fixed

- Fixed issue with `movestat` which only allowed single-month seasons

### Removed

- Removed detection of OS at NCCS as it is all SLES15 now

## [2.1.6] - 2025-01-23

### Fixed

- Patch to fix EXPIDs containing underscores

## [2.1.5] - 2024-12-05

### Changed

- Updates for TEM_Diag to include ALL Times

## [2.1.4] - 2024-12-05

### Changed

- Update GitHub Actions

### Fixed

- Correct bug in `remap_restarts.py` where `N2O` was added as `N20`

## [2.1.3] - 2024-10-08

### Added

- Added remapping for GEOS-IT restarts
- Added new res C1120
- NOTE: If running on SLES15 remap tests will not be zero diff for GOCART RST but are zero diff for all other

### Changed

- Update ESMF CMake target to `ESMF::ESMF`

### Fixed

- Plots package bug fixes for EXPID names containing periods and TEM diagnostics

## [2.1.2] - 2024-07-30

### Changed

- Added MASKFILE for time-discontinuous data in TEM diagnostics

## [2.1.1] - 2024-07-30

### Added

- MOM6 C90 ogrid option to `remap_utils.py`

### Fixed

- Fix quote-v-comma issue in `time_ave.rc` that ESMF 8.6.1 was triggered by.

## [2.1.0] - 2024-06-10

### Added

- Added new BCS version v12
- Updates for TEM diagnostics

### Removed

- Removed mask from `read_reynolds.F90`

## [2.0.8] - 2024-03-29

### Fixed

- Fixed threshold ice concentration (boundary condition), so it is bounded in [0, 1] for atmospheric forecasting with anomaly persistence.
- Fix SLES15 detection in `remap_utils.py` to look for `TRUE` rather than the absence of `TRUE`. This will allow a fix in `ESMA_cmake`
  for correcting other scripting

## [2.0.7] - 2024-02-21

### Changed

- Update of transport plots.

### Fixed

- Fixed `q gxout` bug affecting the stats montage plots.

## [2.0.6] - 2024-02-21

### Added

- Do not remap groups of restarts when it is not necessary, make copies instead.
- Addition of SST and FRACI forecast (ocean) boundary conditions generation capability in `pre/prepare_ocnExtData`
- Added EASE grid option for remapping of land restarts in remap_restarts.py package (facilitates use of package in GEOSldas setup script)
- Added support for SLES15, NAS site and log for remap_lake_landice_saltwater in remap_restarts.py package
- Added "land_only" option for remapping of restarts

### Changed

- Update CMakeLists.txt so it is ready for sparse checkout
- Update CI to v2 orb
- Move to use `cp` and `tar` at NAS rather than the deprecated `mcp` and `mtar`

## [2.0.5] - 2023-12-11

### Fixed

- Fix issue in `remap_bin2nc.py` for remapping MERRA2 restarts to levels other than 72

## [2.0.4] - 2023-11-17

### Added

- Add CI step to make PR to MAPL3 on push to `main`

### Changed

- Add/update command_line options: more items such as label and altbcs were added to `remap_params.tpl`
- Updated paths to the legacy bcs data by pointing to the new "bcs_shared" directory in the GMAO project space.
- Support for new boundary conditions package output layout

### Removed

- Use of haswell nodes on NCCS machines for `cube_BCs.pl`

## [2.0.3] - 2023-08-24

### Changed

- Update CI to use Baselibs default from CircleCI orb

### Fixed

- Eliminate accidental post-processing of *.nc4-partial files
- fixed the cmpz plots for rms and anomaly correlation

## [2.0.2] - 2023-06-28


### Fixed

- Updates to fix dates for comparison plots. Updates for plot levels.

## [2.0.1] - 2023-06-22

### Changed

- Update CI to use Baselibs 7.13.0

### Fixed

- Get number of land tiles from input catch restart file if input bcs path is not available (as in GEOSldas).
- Speed up remap_restarts.py package by adding more processes to catch tiles for fine resolutions.

## [2.0.0] - 2023-05-17

### Fixed

- Fixed issue with `remap_upper.py` where nc4 files were being linked instead of binary files which FV routines require
- Speedup remap_restarts.py package by adding more processes to catch tiles for fine resolutions.

### Changed

- Moved to pass in stretched grid factors to `interp_restarts.x` rather than using a namelist file
- Updates paths to the legacy bcs data by pointing to the new "bcs_shared" directory in the GMAO project space.
- Support for new boundary conditions package output layout


## [1.1.1] - 2023-03-29

### Fixed

- Fixed bad indentation in remap_restarts.py

## [1.1.0] - 2023-03-10

- Plot updates for MOIST variables.
- Add stretched grid to regrid and remap_restarts

### Fixed

- Plot updates to fix QBO labeling.

## [1.0.2] - 2023-03-07

### Added

- Plot updates for MOIST variables.

### Changed

- 3CH and Quickplot Updates: 3CH reads Grads Template file rather than list of actual files used. Quickplot updates allows count.gs utility to skip UNDEF periods.
- Moved `regrid.pl` and the Python `remap_*` scripts from `post/` to `pre/`

### Fixed

- Plot updates to fix QBO labeling.

## [1.0.1] - 2023-01-20

### Fixed

- Fixed a Readme file in coupled diagnostics/geospy to point to GEOS_Util repo instead of GEOS_Shared.

## [1.0.0] - 2023-01-20

### Added

- Initial release of GEOS_Util based on GEOS_Util code from GMAO_Shared v1.6.5
