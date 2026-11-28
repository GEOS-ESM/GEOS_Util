"""Where the plots go: <out>/<year>/<SEASON>/ for the static viewer, or flat in <out> (year = '') as the GrADS quickplot
wrote them into plots_CLIM / plots_Y<year> (the season is part of every file name)."""
import os


def plotdir(out, year, season):
    return out if not year else os.path.join(out, year, season)
