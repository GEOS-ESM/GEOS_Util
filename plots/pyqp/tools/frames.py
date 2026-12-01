"""Where are the panel frames of a GrADS plot?  Prints the pixel columns and rows of long dark lines, to place the matplotlib
axes (inches = pixel / (1200/11) across and (903 - pixel) / (903/8.5) up for the landscape pages, /88.6 for the portrait ones).
usage: frames.py plot.gif"""
import sys

import numpy as np
from PIL import Image

im = np.asarray(Image.open(sys.argv[1]).convert('RGB')).astype(int)
dark = im.sum(axis=2) < 150
H, W = dark.shape


def groups(v):
    out = []
    for a in v:
        if out and a - out[-1][-1] <= 1:
            out[-1].append(a)
        else:
            out.append([a])
    return [(g[0], g[-1]) for g in out]


print(W, H)
print('cols', groups([x for x in range(W) if dark[:, x].sum() > 250]))
print('rows', groups([y for y in range(H) if dark[y, :].sum() > 250]))
