"""HTML for the pages made of titled tables of cells (aerosols): a name that links to the map, and a link to the zonal mean."""
import json
import os

from .listview import MONTH_NAMES
from .pagespec import SPEC

CELL_PAGES = [n for n, s in SPEC.items() if s['kind'] == 'cells']
TITLES = {'aerosols_2d': 'Aerosols (2D)', 'aerosols_3d': 'Aerosols (3D)'}


def _math(base, math):
    """hdiag_PM_0 -> hdiag_PM_LOG_0 for the LOG pages (hplot and zplot put 'LOG_' in front of the level)"""
    if math != 'LOG' or not base:
        return base
    head, _, tail = base.rpartition('_')
    return '%s_LOG_%s' % (head, tail)


def has_content(spec, files):
    return any(c[1] in files or (c[2] and c[2] in files) for _, items in spec['sections'] for c in items if c[1])


def render(expid, name, spec, year, season, math, nav, files, ncol=4):
    body = ''
    for title, items in spec['sections']:
        body += '<center>\n<br>\n<H3 align=center >\n<font> %s </font> </H3>\n' % title
        body += '<table cellspacing=1 cellpadding=8 border=12 bordercolor=#497fbf >'
        k = 0
        for nme, main, zon, zl in items:
            bg = '#dddddd' if k % 2 else ''
            m, z = _math(main, math), _math(zon, math)
            cell = '     <td align=right bgcolor="%s" width=140 >\n     ' % bg
            if main and m in files:
                cell += "<a href=../%s/%s/%s.%s.gif target=''> <font color=blue> %s </a> " % (year, season, m, season, nme)
            else:
                cell += '<font color=grey> %s </font> ' % (nme or ' ')
            if zon and z in files:
                cell += "<a href=../%s/%s/%s.%s.gif target=''> <font color=darkred> (%s) </font> </a>" % (year, season, z, season, (zl or 'z').strip('()'))
            elif zon:
                cell += '<font color=grey> (%s) </font>' % (zl or 'z').strip('()')
            cell += '\n    </td>'
            body += cell
            k += 1
            if k % ncol == 0:
                body += '</tr> <tr>'
        body += '</tr>\n</table>\n'

    def opts(items, cur):
        return ''.join('<option %svalue=%s > %s </option>' % ('selected ' if v == cur else '', v, t) for v, t in items)
    ys = sorted(nav['years'])
    sel = """<table cellspacing=1 cellpadding=3 border=2 bordercolor=#497fbf width=60%%>
<font color=darkblue>
<br><tr>
   <th align=center bgcolor = #edf6ff> Year </th>
   <th align=center bgcolor = #edf6ff> Season </th>
   <th align=center bgcolor = #edf6ff> Type </th>
</tr>
</font><tr><th><select name="year" onChange="leapto(this.form)">%s</select></th><th><select name="season" onChange="leapto(this.form)">%s</select></th><th><select name="math" onChange="leapto(this.form)">%s</select></th></tr>
</table>""" % (opts([(y, y) for y in ys], year), opts([(s, MONTH_NAMES.get(s, s)) for s in nav['years'][year]], season),
               opts([(m, m) for m in nav['math'][year][season]], math))
    script = """<script language="javascript">
var NAV = %s;
function leapto(form)
     {  var y = form.year.options[form.year.selectedIndex].value;
        var s = form.season.options[form.season.selectedIndex].value;
        var m = form.math.options[form.math.selectedIndex].value;
        if (!NAV[y][s]) s = Object.keys(NAV[y])[0];
        if (NAV[y][s].indexOf(m) < 0) m = NAV[y][s][0];
        window.location = "%s." + y + "." + s + "." + m + ".html"; }
</script>""" % (json.dumps(nav['math']), name)
    return """<html><head><title>%(expid)s</title></head><body>
<H1 align=center >
<font color=darkred>
EXPID: &nbsp; <a href="../index.html" style="text-decoration: none"> <font color=darkred> %(expid)s </font> </a> <br>
%(title)s
</font> </H1><form name="myform">
%(script)s<center>
%(sel)s
</center>
%(body)s
<br> <br>
 <li> <a href="../index.html"> <b><font color=darkred>Home</font></a> (Experiment %(expid)s) </b> </li>
</center>
</form>
</body></html>
""" % dict(expid=expid, title=TITLES.get(name, name), script=script, sel=sel, body=body)


def write_cell_pages(root, expid, man):
    pdir = os.path.join(root, 'pages')
    files = {y: {s: set(f[:-len('.%s.gif' % s)] for f in fl if f.endswith('.%s.gif' % s)) for s, fl in ss.items()} for y, ss in man.items()}
    live = set()
    for name in CELL_PAGES:
        spec = SPEC[name]
        if not any(has_content(spec, fl) for ss in files.values() for fl in ss.values()):
            continue
        live.add(name)

        def maths(fl):
            out = ['LINEAR']
            if any(_math(c[1], 'LOG') in fl for _, items in spec['sections'] for c in items if c[1]):
                out.append('LOG')
            return out
        nav = {'years': {y: list(ss) for y, ss in files.items()}, 'math': {y: {s: maths(fl) for s, fl in ss.items()} for y, ss in files.items()}}
        default = None
        for y, ss in files.items():
            for s, fl in ss.items():
                for mth in nav['math'][y][s]:
                    html = render(expid, name, spec, y, s, mth, nav, fl)
                    with open(os.path.join(pdir, '%s.%s.%s.%s.html' % (name, y, s, mth)), 'w') as f:
                        f.write(html)
                    default = default or html
        with open(os.path.join(pdir, name + '.html'), 'w') as f:
            f.write(default)
    return live
