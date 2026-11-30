"""HTML for the list pages (radiation, moist, clouds, surface, ...) of the static copy of the quickplot web site."""
import itertools
import json
import os

from .listpages import LIST_PAGES, PRECIP_OBS, TPW_OBS, VERIF

SEL_NAMES = {'v': 'verification', 'p': 'precip_obs', 't': 'tpw_obs'}
SEL_TITLES = {'v': 'Comparison', 'p': 'Precipitation Obs', 't': 'TPW Obs'}
MONTH_NAMES = dict(JAN='January', FEB='February', MAR='March', APR='April', MAY='May', JUN='June', JUL='July', AUG='August',
                   SEP='September', OCT='October', NOV='November', DEC='December', DJF='DJF', MAM='MAM', JJA='JJA', SON='SON', ANN='Annual')
SEL_TEXT = dict(VERIF)
SEL_TEXT.update(ssmi='SSMI', GSSTF='GSSTF')


def _entries(spec):
    for e in spec.get('sections', []):
        if isinstance(e, tuple):
            yield e


def _fill(pattern, sel):
    return pattern.format(**{'v': sel.get('v', ''), 'p': sel.get('p', ''), 't': sel.get('t', ''), 'expid': sel.get('expid', '')})


def options(spec, sel_name, files):
    """menu values of one selector for which a plot of the page exists"""
    cand = {'p': PRECIP_OBS, 't': TPW_OBS}.get(sel_name) or spec.get('v_options') or [v for v, _ in VERIF]
    out = []
    for c in cand:
        for e in _entries(spec):
            if '{%s}' % sel_name in e[1] and _fill(e[1], {sel_name: c}) in files:
                out.append(c)
                break
    return out


def has_content(spec, files_by_season):
    if spec.get('special'):
        return False
    if not spec.get('sels', ['v']):
        return any(e[1] in fl or 'Y:' + e[1] in fl or (len(e) > 2 and (e[2] in fl or 'Y:' + e[2] in fl)) for fl in files_by_season.values() for e in _entries(spec))
    return any(options(spec, sel, files) for files in files_by_season.values() for sel in spec['sels'])


def render(expid, name, spec, year, season, sel, nav, files):
    """one view of a list page: sel = {'v': value, ...}"""
    def link(f):
        if f in files:
            return '../%s/%s/%s.%s.gif' % (year, season, f, season)
        if 'Y:' + f in files:
            return '../%s/%s.gif' % (year, f)
        return None

    def mk(pattern, text, zpattern=None, zlabel='(z)'):
        zl = '<font color=#808080> <u> %s </u> </font>' % zlabel
        if zpattern:
            zf = _fill(zpattern, sel)
            if link(zf):
                zl = '<a href=%s target=\'\'> <font color=darkred> %s </font> </a>' % (link(zf), zlabel)
        f = _fill(pattern, sel)
        label = _fill(text, sel)
        if link(f):
            return '     <li> %s          <a href=%s target=\'\'> <font color=blue>     %s      </font> </a> </li>\n' % (zl, link(f), label)
        return '     <li> %s          <font color=#808080> <u> %s </u> </font>      </li>\n' % (zl, label)

    body = ''
    if spec.get('special') == 'radiation':
        v = sel.get('v', '')
        body += '   <ul>\n'
        for text, pat in [('TOA Zonal Mean Summary', 'toa_radz_{v}')]:
            body += mk(pat, text)
        body += '   </ul>\n    <ul>\n'
        for text, pat in [('Shortwave & Longwave Radiative Heating', 'radz'), ('Net Radiative Heating', 'radz2'), ('Ozone', 'ozone')]:
            body += mk(pat, text)
        body += '   </ul>\n    <ul>\n'
        for text, page in [('TOA &nbsp; &nbsp; &nbsp; Radiative Fluxes', 'rad_toa'), ('Surface Radiative Fluxes', 'rad_surf'),
                           ('Aerosol Radiative Forcing', 'rad_aerosol')]:
            if page in nav['pages']:
                v2 = 'CERES_EBAF-4' if page == 'rad_toa' else 'SRB'
                body += '     <li> <a href="%s.%s.%s.%s.html"> <b> %s</b> </a> </li>\n' % (page, year, season, v2, text)
            else:
                body += '     <li> <font color=#808080> <b> %s</b> </font> </li>\n' % text
        body += '   </ul>\n'
    else:
        body += '<ul>\n'
        for e in spec['sections']:
            if e is None:
                body += '<br>\n'
            elif isinstance(e, str):
                body += '</ul>\n<li> <font color=black> <B> %s </B> </li>\n<ul>\n' % e
            else:
                body += mk(e[1], e[0], e[2] if len(e) > 2 else None, e[3] if len(e) > 3 else '(z)')
        body += '</ul>\n'
        if spec.get('links'):
            body += '<ul>\n'
            for text, page in spec['links']:
                tgt = nav['targets'].get(page)
                if tgt:
                    body += '     <li> <a href="%s.%s.%s.%s"> <b> %s </b> </a> </li>\n' % (page, year, season, tgt, text)
                else:
                    body += '     <li> <font color=#808080> <b> %s </b> </font> </li>\n' % text
            body += '</ul>\n'

    # menus
    sels = spec.get('sels', ['v'])
    cells_h, cells = '   <th align=center bgcolor = #edf6ff> Year                 </th>\n   <th align=center bgcolor = #edf6ff> Season               </th>\n', ''
    ys = sorted(nav['years'])

    def opts(items, cur):
        return ''.join('<option %svalue=%s > %s </option>' % ('selected ' if v == cur else '', v, t) for v, t in items)
    cells += '<th><select name="year" onChange="leapto(this.form)">%s</select></th>' % opts([(y, y) for y in ys], year)
    cells += '<th><select name="season" onChange="leapto(this.form)">%s</select></th>' % opts(
        [(s, MONTH_NAMES.get(s, s)) for s in nav['years'][year]], season)
    for sn in sels:
        cells_h += '   <th align=center bgcolor = #edf6ff> %s </th>\n' % SEL_TITLES[sn]
        vals = nav['opts'][year][season].get(sn, [])
        cells += '<th><select name="%s" onChange="leapto(this.form)">%s</select></th>' % (SEL_NAMES[sn], opts([(v, SEL_TEXT.get(v, v)) for v in vals], sel.get(sn)))
    selnames = [SEL_NAMES[s] for s in sels]
    script = """<script language="javascript">
var NAV = %s;
function leapto(form)
     {  var y = form.year.options[form.year.selectedIndex].value;
        var s = form.season.options[form.season.selectedIndex].value;
        if (!NAV[y][s]) s = Object.keys(NAV[y])[0];
        var parts = [];
        var names = %s;
        for (var i = 0; i < names.length; i++) {
            var cur = form[names[i]].options[form[names[i]].selectedIndex].value;
            var ok = NAV[y][s][i];
            if (ok.indexOf(cur) < 0) cur = ok[0];
            parts.push(cur); }
        window.location = "%s." + y + "." + s + (parts.length ? "." + parts.join(".") : "") + ".html"; }
</script>""" % (json.dumps({y: {s: [nav['opts'][y][s].get(sn, []) for sn in sels] for s in nav['opts'][y]} for y in nav['opts']}),
                json.dumps(selnames), name)
    return """<html><head><title>%(expid)s</title></head><body>
<H1 align=center >
<font color=darkred>
EXPID: &nbsp; <a href="../index.html" style="text-decoration: none"> <font color=darkred> %(expid)s </font> </a> <br>
%(title)s
</font> </H1><form name="myform">
%(script)s<center>
<table cellspacing=1 cellpadding=3 border=2 bordercolor=#497fbf width=60%%>
<font color=darkblue>
<br><tr>
%(h)s</tr>
</font><tr>%(cells)s</tr>
</table>
</center>
<br>
<center>
<br>
<table cellspacing=1 cellpadding=08 border=12 bordercolor=#2d73b9>
<tr>
   <td align=left> %(body)s
   </td>
</tr>
</table>
<br> <br>
 <li> <a href="../index.html"> <b><font color=darkred>Home</font></a> (Experiment %(expid)s) </b> </li>
</center>
</form>
</body></html>
""" % dict(expid=expid, title=spec['title'], script=script, h=cells_h, cells=cells, body=body)


def write_list_pages(root, expid, man, extra_live=()):
    """writes pages/<name>.<year>.<SEASON>.<sel>[.<sel>].html; returns the names of the pages that have plots"""
    pdir = os.path.join(root, 'pages')
    files = {y: {s: set(f[:-len('.%s.gif' % s)] for f in fl if f.endswith('.%s.gif' % s)) for s, fl in ss.items()} for y, ss in man.items()}
    for y in files:                                        # plots of the whole year (time series, QBO)
        ydir = os.path.join(root, y)
        yf = {'Y:' + f[:-4] for f in os.listdir(ydir) if f.endswith('.gif') and os.path.isfile(os.path.join(ydir, f))} if os.path.isdir(ydir) else set()
        for s in files[y]:
            files[y][s] |= yf
    live = set()
    for name, spec in LIST_PAGES.items():
        if has_content(spec, {(y, s): fl for y, ss in files.items() for s, fl in ss.items()}):
            live.add(name)
    if 'rad_toa' in live or 'rad_surf' in live:
        live.add('radiation')
    for name, spec in LIST_PAGES.items():                 # a page whose sub-pages exist is shown as well
        if name not in live and any(p in extra_live for _, p in spec.get("links", [])):
            live.add(name)
    targets = {p: 'none.html' for p in extra_live}
    targets.update({p: 'html' for p, s in LIST_PAGES.items() if p in live and not s.get('sels', ['v']) and not s.get('special')})
    for name, spec in LIST_PAGES.items():
        if name not in live:
            continue
        sels = spec.get('sels', ['v'])
        nav = {'years': {y: list(ss) for y, ss in files.items()}, 'pages': live, 'targets': targets,
               'opts': {y: {s: {sn: (options(spec, sn, fl) or ['none']) if not spec.get('special') else
                                (['cc5_CERES_EBAF-4', 'CERES_EBAF-4', 'CERES_EBAF', 'ERBE', 'MERRA-2', 'ERA5'] if sn == 'v' else [])
                                for sn in sels} for s, fl in ss.items()} for y, ss in files.items()}}
        if spec.get('special'):
            sels = ['v']
            nav['opts'] = {y: {s: {'v': [v for v in ['CERES_EBAF-4', 'CERES_EBAF', 'ERBE', 'SRB', 'MERRA-2', 'ERA5']
                                         if any(('olr_%s' % v) in fl or ('lwgnet_%s' % v) in fl for _ in [0])] or ['CERES_EBAF-4']}
                               for s, fl in ss.items()} for y, ss in files.items()}
        default = None
        for y, ss in files.items():
            for s, fl in ss.items():
                combos = itertools.product(*[nav['opts'][y][s][sn] for sn in sels])
                for combo in combos:
                    sel = dict(zip(sels, combo))
                    sel['expid'] = expid
                    html = render(expid, name, spec, y, s, sel, nav, fl)
                    fname = '%s.%s.%s%s.html' % (name, y, s, ('.' + '.'.join(combo)) if combo else '')
                    with open(os.path.join(pdir, fname), 'w') as f:
                        f.write(html)
                    if default is None:
                        default = html
        if default:
            with open(os.path.join(pdir, name + '.html'), 'w') as f:
                f.write(default)
    return live
