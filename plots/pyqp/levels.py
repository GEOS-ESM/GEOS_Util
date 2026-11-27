"""Contour levels and colours: ports of grads_util/shades.gs and of the scaling logic of genplt.gs / gencmp.gs.

GrADS 'getint' cuts a number at the decimal point (truncation toward zero); int() does the same.
"""
import math

FIELD_CCOLS = [0, 50, 42, 44, 46, 48, 39, 37, 36, 34, 32, 31, 21, 22, 24, 25, 26, 27, 28, 29]            # 'shades FIELD 0'
DIFF_CCOLS = [59, 57, 55, 47, 44, 37, 36, 34, 33, 0, 21, 22, 23, 24, 25, 26, 27, 28, 29]                  # 'shades CINT'


def shades_field(vmin, vmax, cntval=None):
    """'shades <field> 0': 19 levels MIN + n*CINT with CINT = (MAX-MIN)/19 made to have a non-zero integer part"""
    dq = (vmax - vmin) / 19.0
    test = int(dq)
    if test == 0 and dq != 0:
        n = 0
        while test == 0:
            n += 1
            dq *= 10.0
            test = int(dq)
        cint = test / 10.0 ** n if cntval is None else cntval
    else:
        cint = dq if cntval is None else cntval
    return [vmin + n * cint for n in range(1, 20)], list(FIELD_CCOLS), cint


def shades_diff(cint):
    """'shades <cint>': +/- 9 levels n*CINT (without 0), 19 colours"""
    return [n * cint for n in range(-9, 10) if n != 0], list(DIFF_CCOLS), cint


def field_scale_exponent(qmax):
    """m of genplt.gs: the field is divided by 10**m (m<0: multiplied) when the plot has no fixed levels"""
    m = math.log10(qmax) if qmax > 0 else 0
    if m < 0:
        m = m - 2
    m = int(m)
    if m > 0:
        m = 0 if m <= 2 else m - 2
    return m


def diff_levels(stddif, qmax_scaled, dpct=0.1, fixpltfact=None, fixpltcint=None):
    """difference panel: returns (cint, n, dqrel) with the difference shown as (top-middle)/10**n

    stddif       area-weighted std of the difference (after the field scaling by m)
    qmax_scaled  maximum absolute value of the top field in the same scaling
    """
    dqmax = stddif / 3.0
    dqrel = dqmax / qmax_scaled * 100 * 100 if qmax_scaled else 0.0
    dqrel = int(dqrel) / 100.0
    if dqrel < dpct:
        dqrel = dpct
    dqmax = dqrel * qmax_scaled / 100.0
    n = math.log10(dqmax) if dqmax > 0 else 0
    if n < 0:
        n = n - 2
    n = int(n)
    if n > 0:
        n = 0 if n <= 2 else n + 2
    if fixpltfact is not None:
        n = int(float(fixpltfact))
    cint = float(fixpltcint) if fixpltcint is not None else dqmax / 10.0 ** n
    return cint, n, dqrel


def gnum(v, sig=6):
    """number as GrADS 'draw string' prints it (6 significant digits)"""
    s = '%.*g' % (sig, v)
    if 'e' in s:
        s = '%.*f' % (max(0, sig - 1 - int(math.floor(math.log10(abs(v))))), v) if v else '0'
    return s


def colorbar_label(v):
    """labels of the colour bars: 3 significant digits, '161.' for integers above 100"""
    if v == 0:
        return '0'
    a = abs(v)
    if a >= 100:
        s = '%d.' % round(v)
    elif a >= 10:
        s = '%.1f' % v
    elif a >= 1:
        s = '%.2f' % v
    else:
        s = '%.3g' % v
        if 'e' in s:
            s = '%.4f' % v
    if '.' in s and not s.endswith('.'):
        s = s.rstrip('0').rstrip('.') if abs(v) < 1 or True else s
    return s
