"""HTML for the matrix pages (rows = fields, columns = zonal mean and pressure levels): moist matrices, tendencies,
turbulence, gravity-wave drag.  Rows and columns come from pagespec.py; a cell is a check mark when the plot exists."""
import json
import os

from .listview import MONTH_NAMES
from .pagespec import SPEC

CMP_CANDIDATES = ['MERRA-2', 'ERA5']
MATRIX_PAGES = [n for n, s in SPEC.items() if s['kind'] == 'matrix']


def _bg(i):
    return '#dddddd' if i % 2 == 0 else ''


def _file(base, cmp_, suffix):
    """hdiag_<EXPORT>.<GC> + _<suffix>; with a comparison hdiag_<CMP>_<EXPORT>.<GC>; horiz_{c}_<pname> + _<suffix>"""
    if '{b}' in suffix:                       # the column gives the whole name (quadratic fields: zonal_{c}_{b}_100 ...)
        return suffix.format(c=cmp_ if cmp_ and cmp_ != 'none' else 'MERRA-2', b=base)
    if '{c}' in base:
        return base.format(c=cmp_ if cmp_ and cmp_ != 'none' else 'MERRA-2') + '_' + suffix
    if cmp_ and cmp_ != 'none':
        base = 'hdiag_%s_%s' % (cmp_, base[len('hdiag_'):])
    return base + '_' + suffix


def _with_c(spec):
    return any('{c}' in (r[1] or '') for b in spec['blocks'] for r in b['rows']) or \
        any('{c}' in s for b in spec['blocks'] for col in b['columns'] for s in col[1])


def cmp_options(spec, files):
    horiz = _with_c(spec)
    out = [] if horiz else ['none']
    for c in (CMP_CANDIDATES + ['ecinterim', 'merra', 'ncep', 'gdas1', 'ecops'] if horiz else CMP_CANDIDATES):
        if any(_file(r[1], c, s) in files for b in spec['blocks'] for r in b['rows'] if r[1] for col in b['columns'] for s in col[1]):
            out.append(c)
    return out or ['MERRA-2']


def has_content(spec, files):
    return any(r[1] and _file(r[1], 'MERRA-2' if _with_c(spec) else 'none', s) in files for b in spec['blocks'] for r in b['rows'] for col in b['columns'] for s in col[1])


def render(expid, name, spec, year, season, cmp_, nav, files):
    tables = ''
    for b in spec['blocks']:
        h = ['<h3>%s</h3>\n' % b['title'] if b.get('title') else '', '<table cellspacing=1 cellpadding=8 border=12 bordercolor=#497fbf width=85%>\n<tr>\n   <th align=center                  > Field                  </th>\n']
        for i, (head, _) in enumerate(b['columns']):
            h.append('   <th align=center bgcolor = %s> %s </th>' % (_bg(i), head.replace('Zonal Linear/Log', 'Zonal <br> Linear/Log')))
        h.append(' </tr>\n')
        for label, base in b['rows']:
            if not base:
                continue
            cells, any_ = [], False
            for i, (head, sfx) in enumerate(b['columns']):
                links = []
                for s in sfx:
                    f = _file(base, cmp_, s)
                    if f in files:
                        any_ = True
                        links.append("<a href=../%s/%s/%s.%s.gif target=''><img src=../check.jpg border=0> </a>" % (year, season, f, season))
                cells.append('<td align=center bgcolor = %s >\n   %s\n  </td>' % (_bg(i), ' &nbsp;/&nbsp; '.join(links) if links else '&nbsp;'))
            if any_:
                h.append('<tr>\n   <th align=center > <font color=darkblue> %s </font> </th>   %s\n' % (label, '   '.join(cells)))
        h.append('</table>\n<br>\n')
        tables += ''.join(h)

    def opts(items, cur):
        return ''.join('<option %svalue=%s > %s </option>' % ('selected ' if v == cur else '', v, t) for v, t in items)
    ys = sorted(nav['years'])
    sel = """<table cellspacing=1 cellpadding=3 border=2 bordercolor=#497fbf width=60%%>
<font color=darkblue>
<br><tr>
   <th align=center bgcolor = #edf6ff> Year                 </th>
   <th align=center bgcolor = #edf6ff> Season               </th>
   <th align=center bgcolor = #edf6ff> <font color=darkred> Comparison </font> <img src=../check.jpg border=0> </th>
</tr>
</font><tr><th><select name="year" onChange="leapto(this.form)">%s</select></th><th><select name="season" onChange="leapto(this.form)">%s</select></th><th><select name="cmpexp" onChange="leapto(this.form)">%s</select></th></tr>
</table>""" % (opts([(y, y) for y in ys], year), opts([(s, MONTH_NAMES.get(s, s)) for s in nav['years'][year]], season),
               opts([(c, c) for c in nav['cmp'][year][season]], cmp_))
    script = """<script language="javascript">
var NAV = %s;
function leapto(form)
     {  var y = form.year.options[form.year.selectedIndex].value;
        var s = form.season.options[form.season.selectedIndex].value;
        var c = form.cmpexp.options[form.cmpexp.selectedIndex].value;
        if (!NAV[y][s]) s = Object.keys(NAV[y])[0];
        if (NAV[y][s].indexOf(c) < 0) c = NAV[y][s][0];
        window.location = "%s." + y + "." + s + "." + c + ".html"; }
</script>""" % (json.dumps(nav['cmp']), name)
    return """<html><head><title>%(expid)s</title></head><body>
<H1 align=center >
<font color=darkred>
EXPID: &nbsp; <a href="../index.html" style="text-decoration: none"> <font color=darkred> %(expid)s </font> </a> <br>
%(title)s
</font> </H1><form name="myform">
%(script)s<center>
%(sel)s
</center>
<br><center>
%(tables)s
<br> <br>
 <li> <a href="../index.html"> <b><font color=darkred>Home</font></a> (Experiment %(expid)s) </b> </li>
</center>
</form>
</body></html>
""" % dict(expid=expid, title=spec['title'], script=script, sel=sel, tables=tables)


def write_matrix_pages(root, expid, man):
    pdir = os.path.join(root, 'pages')
    files = {y: {s: set(f[:-len('.%s.gif' % s)] for f in fl if f.endswith('.%s.gif' % s)) for s, fl in ss.items()} for y, ss in man.items()}
    live = set()
    for name in MATRIX_PAGES:
        spec = SPEC[name]
        if not any(has_content(spec, fl) for ss in files.values() for fl in ss.values()):
            continue
        live.add(name)
        nav = {'years': {y: list(ss) for y, ss in files.items()},
               'cmp': {y: {s: cmp_options(spec, fl) for s, fl in ss.items()} for y, ss in files.items()}}
        default = None
        for y, ss in files.items():
            for s, fl in ss.items():
                for c in nav['cmp'][y][s]:
                    html = render(expid, name, spec, y, s, c, nav, fl)
                    with open(os.path.join(pdir, '%s.%s.%s.%s.html' % (name, y, s, c)), 'w') as f:
                        f.write(html)
                    if default is None:
                        default = html
        with open(os.path.join(pdir, name + '.html'), 'w') as f:
            f.write(default)
    return live
