#!/bin/bash
# Scratch experiment for testing gcmpost.script (python plots or GrADS plots) without touching the real experiment.
# The collection directories are links to the real experiment (read only use), HISTORY.rc, plot.rc and the plot job
# header are copies.
#
# usage:  setup_scratch_experiment.sh SRC_EXPDIR SCRATCH_DIR PARTITION ACCOUNT ENGINE [SEASONS]
#         ENGINE: python | grads        SEASONS: default JAN
# then:   export GEOSUTIL=<a checkout or an install with post/ and plots/>
#         cd SCRATCH_DIR && $GEOSUTIL/post/gcmpost.script -source $PWD -plots JAN -begdate YYYYMM -enddate YYYYMM
SRC=${1:?source experiment directory}
PT=${2:?scratch directory}
PART=${3:-geosgms}
ACCT=${4:?account}
ENGINE=${5:-python}
SEAS=${6:-JAN}
rm -rf "$PT"
mkdir -p "$PT/plot"
cp "$SRC/HISTORY.rc" "$PT/"
echo "$PT" > "$PT/.HOMDIR"
for d in "$SRC"/geosgcm_* "$SRC"/inst* "$SRC"/tavg* "$SRC"/TEM_Diag; do
  [ -d "$d" ] && ln -s "$d" "$PT/$(basename "$d")"
done
cp "$SRC/plot/gcm_plot.tmpl" "$SRC/plot/gcm_moveplot.j" "$SRC/plot/gcm_quickplot.csh" "$PT/plot/"
HOM=$(cat "$SRC/.HOMDIR")
sed -i "s#$SRC#$PT#g; s#$HOM#$PT#g" "$PT"/plot/*
sed -i "s#--account=[A-Za-z0-9]*#--account=$ACCT#" "$PT/plot/gcm_plot.tmpl"
sed -i "s#^\#SBATCH --job-name=.*#\#SBATCH --job-name=SCRATCH_PLT\n\#SBATCH --partition=$PART#" "$PT/plot/gcm_plot.tmpl"
cat > "$PT/plot/plot.rc" <<EOF
   PLOT_STATUS: ON
  PLOT_SEASONS: $SEAS
PLOT_FREQUENCY: CLIM
  PLOT_OPTIONS: -cintdiff ON
   PLOT_CMPEXP:
     PLOT_MISC: MISC
     PLOT_MOVE: OFF
     PLOT_JOBS: 10
   PLOT_ENGINE: $ENGINE
EOF
echo "$PT ready (engine $ENGINE)"
