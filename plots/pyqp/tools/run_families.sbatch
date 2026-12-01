#!/bin/bash
# Run some families of the python quickplot for one experiment on one node and rebuild the static viewer.
#   sbatch --account=ACCT --partition=PART --export=ALL,SRC=EXPDIR,OUT=OUTDIR,BEG=YYYYMM,END=YYYYMM,SEAS="JAN DEC",FAMS="lcmp qbo" run_families.sbatch
# FAMS: any of  iau obs template horiz quad gwd precip rad lcmp res diurnal qbo tseries   (default: all)
#SBATCH --job-name=pyqp_fam
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=126
#SBATCH --time=2:00:00
#SBATCH --output=pyqp_fam.%j.out
: ${GEOSUTIL:?set GEOSUTIL to a checkout or install that has plots/quickplot.py}
PY=${PYQP_PYTHON:-python3}
export HDF5_USE_FILE_LOCKING=FALSE
ID=$(grep -m1 '^EXPID:' "$SRC/HISTORY.rc" | awk '{print $2}')
date
$PY $GEOSUTIL/plots/quickplot.py all -source "$SRC" -season ${SEAS:-JAN} -out "$OUT" -year ${YEAR:-Y$(echo ${END:-0000} | cut -c1-4)} \
    -begdate $BEG -enddate $END -j ${NJ:-60} ${FAMS:+-family $FAMS}
date
$PY $GEOSUTIL/plots/quickplot.py viewer -source "$SRC" -out "$OUT" | tail -1
