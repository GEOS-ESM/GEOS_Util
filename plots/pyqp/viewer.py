"""Static copy of the quickplot web pages (the PHP viewer of the GMAO intranet) for an experiment.

Layout under <out>/<EXPID>/ (the same as on the web server, so the links of the plots are the same):
    index.html                                  the experiment page
    pages/<Page>.html                           the default view of a page
    pages/<Page>.<Year>.<SEASON>.<CMP>.html     every view (the dropdowns go to these files)
    check.jpg                                   the check mark
    <Year|CLIM>/<SEASON>/*.gif                  the plots (links to the PNG files)

A page is a table of check marks that link to the plots that exist and blank cells where a plot does not exist,
as the PHP pages do.  The files are written by Python, so there is no PHP and no JavaScript beyond the
dropdowns that move between the files.  Run write_viewer again after plots were made.
"""
import json
import os

LEVELS = [1000, 975, 950, 925, 900, 850, 800, 750, 700, 650, 600, 550, 500, 450, 400, 350, 300, 250, 200, 150,
          100, 70, 50, 30, 20, 10, 7, 5, 3, 1]
MONTH_NAMES = dict(JAN='January', FEB='February', MAR='March', APR='April', MAY='May', JUN='June', JUL='July',
                   AUG='August', SEP='September', OCT='October', NOV='November', DEC='December',
                   DJF='DJF', MAM='MAM', JJA='JJA', SON='SON', ANN='Annual')

IAU_FIELDS = [
    dict(label='SLP', export=None),
    dict(label='U-Wind', export='DUDT_ANA', gc='AGCM', zonal=['z', 'zlog30', 'zlog0.1']),
    dict(label='V-Wind', export='DVDT_ANA', gc='AGCM', zonal=['z', 'zlog30', 'zlog0.1']),
    dict(label='Temperature', export='DTDT_ANA', gc='AGCM', zonal=['z', 'zlog30', 'zlog0.1']),
    dict(label='Specific Humidity', export='DQVDT_ANA', gc='AGCM', zonal=['z']),
]
PAGES = {
    'IAU_Error_Analysis': dict(
        title='IAU Error Analysis',
        levels=LEVELS,
        blocks=[dict(stat='BIAS', label='BIAS Error'), dict(stat='STD', label='STD Error'), dict(stat='RMS', label='RMS Error')],
        fields=IAU_FIELDS,
        pattern='hdiag_{stat}_{cmp}_{export}.{gc}_{lev}.{season}.gif'),
}
# entries of the experiment page: (text, page, made by pyqp)
INDEX_LEFT = [
    ('Prognostics', None, [('Zonal Mean Plots', 'zonal', False), ('Horizontal Plots', 'horiz', False), ('Quadratics Plots', 'quads', False)]),
    ('Aerosols (2d)', 'aerosols_2d', False), ('Aerosols (3d)', 'aerosols_3d', False), ('Time-Series', 'tseries', False),
    ('Forecast Statistics', 'stats', False), ('RC Files', 'rc', False),
]
INDEX_RIGHT = [('Tendencies', 'tendency', False), ('Moist Processes', 'moist', False), ('Radiation', 'radiation', False),
               ('Gravity-Wave Drag', 'gwd', False), ('Turbulence', 'turbulence', False), ('Clouds', 'clouds', False),
               ('Surface/2-D', 'surf', False), ('Energetics', 'energy', False), ('Taylor Diagrams', 'taylor', False),
               ('Miscellaneous', 'misc', False)]
INDEX_RIGHT_TOP = [('IAU Error Analysis', 'IAU_Error_Analysis', True), ('3CH Error Analysis', '3CH_Error_Analysis', False)]


def scan(root):
    """{year: {season: [file names]}} of the *.gif files under root/<Year>/<SEASON>/"""
    man = {}
    for y in sorted(os.listdir(root)):
        yd = os.path.join(root, y)
        if not os.path.isdir(yd) or y == 'pages':
            continue
        for s in sorted(os.listdir(yd)):
            sd = os.path.join(yd, s)
            if os.path.isdir(sd):
                names = sorted(f for f in os.listdir(sd) if f.endswith('.gif'))
                if names:
                    man.setdefault(y, {})[s] = names
    return man


def comparisons(names, spec=None):
    """comparison names in the files hdiag_[BIAS_|STD_|RMS_]<CMP>_<EXPORT>.<GC>_<LEVEL>.<SEASON>.gif of the page
    (the export names of the page tell where the comparison name ends)"""
    exports = [(f['export'], f['gc']) for f in (spec or PAGES['IAU_Error_Analysis'])['fields'] if f['export']]
    out = []
    for f in names:
        if not f.startswith('hdiag_'):
            continue
        r = f[6:]
        for p in ('BIAS_', 'STD_', 'RMS_'):
            if r.startswith(p):
                r = r[len(p):]
                break
        for ex, gc in exports:
            k = r.find('_%s.%s_' % (ex, gc))
            if k > 0:
                if r[:k] not in out:
                    out.append(r[:k])
                break
    return out


def make_check_icon(path):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (18, 18), 'white')
    d = ImageDraw.Draw(im)
    d.line([(3, 9), (7, 14), (15, 3)], fill=(0, 140, 0), width=3)
    im.save(path, quality=95)


def index_html(expid, expdsc, man, live=()):
    years = sorted(man)
    year = years[-1] if years else 'CLIM'
    seasons = list(man.get(year, {}))
    season = seasons[-1] if seasons else 'DJF'

    def link(text, page, ok):
        if ok or page in live:
            return '<a href="pages/%s.html"> <font color=darkblue> %s </font> </a>' % (page, text)
        return '<font color=#808080> %s </font>' % text
    left = ''
    for item in INDEX_LEFT:
        if item[1] is None:
            left += '<li>  %s  </li> <ul></ul>\n' % item[0]
            for t, p, ok in item[2]:
                left += '          <di> &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; %s </di> <br>\n' % link(t, p, ok)
            left += '<ul> </ul>\n'
        else:
            left += '     <li> %s </li>\n<ul> </ul>\n' % link(*item)
    right = '<li>  AGCM Diagnostics </li>\n          <ul>\n'
    for t, p, ok in INDEX_RIGHT:
        right += '          <li> %s </li>\n' % link(t, p, ok)
    right += '     </ul>\n'
    for t, p, ok in INDEX_RIGHT_TOP:
        right += '     <li> %s </li>\n     <ul> </ul>\n' % link(t, p, ok)
    return """<html><head><title>%(expid)s</title></head><body>
<H1 align=center >
<font color=darkred>
GMAO Experiment: %(expid)s
</font>
</H1>
 <P>
      <b> Description:   </b> %(expdsc)s
 <br> <b> Plots:         </b> made by pyqp (Python replacement of the GrADS quickplot); entries in grey are not made yet
 <br> <b> Regression:    </b> NA
</P>
<center>
<table cellspacing=10 cellpadding=10 border=10 bordercolor=#2d73b9>
<tr>
   <td> <b> <font color=darkblue>
%(left)s
   </font> </b> </td>
   <td> <b> <font color=darkblue>
%(right)s
   </font> </b> </td>
</tr>
</table>
<br><br>
</center>
</body></html>
""" % dict(expid=expid, expdsc=expdsc or '', left=left, right=right)


def _bg(i):
    return '#dddddd' if i % 2 == 0 else ''


def render_plot_table(spec, files, year, season, cmp):
    """the table of the page: rows = field x statistic, columns = zonal cross sections and levels"""
    L = spec['levels']
    h = ['<table cellspacing=1 cellpadding=8 border=12 bordercolor=#497fbf width=85%>\n<tr>\n']
    h.append('   <th align=center                  > Field                </th>\n')
    h.append('   <th align=center bgcolor = #dddddd> Zonal <br> X-Section </th>')
    for i, l in enumerate(L):
        h.append('   <th align=center bgcolor = %s> %s mb </th>' % (_bg(i + 1), l))
    h.append(' </tr>\n')

    def fname(stat, f, lev):
        return spec['pattern'].format(stat=stat, cmp=cmp, export=f['export'], gc=f['gc'], lev=lev, season=season)

    def cell(file, i, img_only=True):
        if file in files:
            return '<td align=center bgcolor = %s >\n   <a href=../%s/%s/%s target=\'\'><img src=../check.jpg border=0> </a>\n  </td>' % (_bg(i), year, season, file)
        return '<td align=center bgcolor = %s >\n   &nbsp;\n  </td>' % _bg(i)

    for b in spec['blocks']:
        for f in spec['fields']:
            h.append('<tr>\n   <th align=center > <font color=darkblue> %s <br> %s </font> </th>' % (f['label'], b['label']))
            # zonal cross sections (several links in one cell)
            z = []
            if f['export']:
                for zn in f.get('zonal', []):
                    fn = fname(b['stat'], f, zn)
                    z.append("<a href=../%s/%s/%s target='' style='text-decoration:none;'> <img src=../check.jpg border=0> </a>" % (year, season, fn)
                             if fn in files else '&nbsp;')
            zc = '&nbsp;' if not any(x != '&nbsp;' for x in z) else ' &nbsp;/&nbsp; '.join(z)
            h.append('      <td align=center bgcolor = #dddddd >\n     %s\n    </td>' % zc)
            for i, l in enumerate(L):
                if f['export']:
                    h.append('   ' + cell(fname(b['stat'], f, l), i + 1))
                else:
                    h.append('   ' + cell('', i + 1))
            h.append('\n')
        h.append('<tr> </tr>\n')
    h.append('</table>\n')
    return ''.join(h)


def render_page(expid, name, spec, man, year, season, cmp):
    files = set(man.get(year, {}).get(season, []))
    nav = {y: {s: comparisons(fl) or ['none'] for s, fl in ss.items()} for y, ss in man.items()}
    years = sorted(man)
    seasons = list(man[year])
    cmps = nav[year][season]

    def opts(items, cur):
        return ''.join('<option %svalue=%s > %s </option>' % ('selected ' if v == cur else '', v, t) for v, t in items)
    sel = """<table cellspacing=1 cellpadding=3 border=2 bordercolor=#497fbf width=60%%>
<font color=darkblue>
<br><tr>
   <th align=center bgcolor = #edf6ff> Year                 </th>
   <th align=center bgcolor = #edf6ff> Season               </th>
   <th align=center bgcolor = #edf6ff> <font color=darkred> Comparison </font> <img src=../check.jpg border=0> </th>
</tr>
</font><tr><th><select name="year" onChange="leapto(this.form)">%s</select></th><th><select name="season" onChange="leapto(this.form)">%s</select></th><th><select name="cmpexp" onChange="leapto(this.form)">%s</select></tr>
</table>""" % (opts([(y, y) for y in years], year), opts([(s, MONTH_NAMES.get(s, s)) for s in seasons], season),
               opts([(c, c) for c in cmps], cmp))
    script = """<script language="javascript">
var NAV = %s;
function leapto(form)
     {  var y = form.year.options[form.year.selectedIndex].value;
        var s = form.season.options[form.season.selectedIndex].value;
        var c = form.cmpexp.options[form.cmpexp.selectedIndex].value;
        if (!NAV[y][s]) s = Object.keys(NAV[y])[0];
        if (NAV[y][s].indexOf(c) < 0) c = NAV[y][s][0];
        window.location = "%s." + y + "." + s + "." + c + ".html"; }
</script>""" % (json.dumps(nav), name)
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
%(table)s<br>
<br><br> <br>
 <li> <a href="../index.html"> <b><font color=darkred>Home</font></a> (Experiment %(expid)s) </b> </li>
</ul>
</center>

</form>
</body></html>
""" % dict(expid=expid, title=spec['title'], script=script, sel=sel, table=render_plot_table(spec, files, year, season, cmp))


def write_viewer(root, expid, expdsc=''):
    """(re)write the pages of the experiment in root (= <out>/<EXPID>) from the plots that are there"""
    pdir = os.path.join(root, 'pages')
    os.makedirs(pdir, exist_ok=True)
    man = scan(root)
    make_check_icon(os.path.join(root, 'check.jpg'))
    from .listview import write_list_pages
    from .matrixview import write_matrix_pages
    from .cellview import write_cell_pages
    mlive = write_matrix_pages(root, expid, man) | write_cell_pages(root, expid, man)
    live = write_list_pages(root, expid, man, mlive) | mlive
    with open(os.path.join(root, 'index.html'), 'w') as f:
        f.write(index_html(expid, expdsc, man, live))
    for name, spec in PAGES.items():
        default = None
        for y in sorted(man):
            for s in man[y]:
                for c in comparisons(man[y][s]) or ['none']:
                    html = render_page(expid, name, spec, man, y, s, c)
                    with open(os.path.join(pdir, '%s.%s.%s.%s.html' % (name, y, s, c)), 'w') as f:
                        f.write(html)
                    if default is None or (y == sorted(man)[-1] and c == 'MERRA-2'):
                        default = html
        if default:
            with open(os.path.join(pdir, name + '.html'), 'w') as f:
                f.write(default)
    return man
