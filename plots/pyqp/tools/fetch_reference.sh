#!/bin/bash
# Download plots of the existing (GrADS) intranet web site to compare with the python plots.
#   fetch_reference.sh EXPID YEAR SEASON NAME [NAME ...]        (names without .SEASON.gif; use SEASON=- for year-level plots)
# The files are PNG data in a .gif name: a copy named *.png can be opened by image viewers.
# Needs access to polar.gsfc.nasa.gov (intranet).
EXPID=$1; YEAR=$2; SEASON=$3; shift 3
B=https://polar.gsfc.nasa.gov/intranet/research/modeling/agcm/geos5/$EXPID/$YEAR
for n in "$@"; do
  if [ "$SEASON" = "-" ]; then u=$B/$n.gif; o=$n; else u=$B/$SEASON/$n.$SEASON.gif; o=$n.$SEASON; fi
  curl -s -m 60 -o "$o.gif" "$u" && cp "$o.gif" "ref_$o.png" && echo "ref_$o.png"
done
