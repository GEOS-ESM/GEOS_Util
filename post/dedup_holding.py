#!/usr/bin/env python3
"""
dedup_holding.py EXPDIR [-c COLL ...] [--verify] [--link | --remove]

Finds the second copies that the old gcmpost.script left in EXPDIR/holding: the monthly, diurnal and
TEM_Diag files (and the model's own monthly files) that exist both in holding/<coll>/YYYYMM/ and, as a
separate copy, in EXPDIR/<coll>/ (or EXPDIR/<coll>/diurnal/, EXPDIR/TEM_Diag/).  The 6-hourly (etc.) input
files in holding are NOT touched.

  (default)   dry run: list what would be done and the space it frees
  --verify    compare the two files byte by byte before they are counted/changed (slow for large files)
  --link      replace the holding copy by a hard link to the experiment-directory file (frees the space,
              both paths keep working)
  --remove    delete the holding copy

Files that are symbolic links, that are already the same file (same inode), or that differ in size are skipped.
Nothing is ever changed in EXPDIR/<coll>.
"""
import filecmp
import os
import sys


def pairs(exp, colls):
    hold = os.path.join(exp, 'holding')
    for c in sorted(os.listdir(hold)) if not colls else colls:
        cdir = os.path.join(hold, c)
        if not os.path.isdir(cdir):
            continue
        for d in sorted(os.listdir(cdir)):
            ddir = os.path.join(cdir, d)
            if not (os.path.isdir(ddir) and d.isdigit() and len(d) == 6):
                continue
            for f in sorted(os.listdir(ddir)):
                src = os.path.join(ddir, f)
                if not f.endswith('.nc4') or os.path.islink(src):
                    continue
                if '.TEM_Diag.monthly.' in f:
                    yield c, d, src, os.path.join(exp, 'TEM_Diag', f)
                elif '.diurnal.' in f:
                    yield c, d, src, os.path.join(exp, c, 'diurnal', f)
                elif '.monthly.' in f:
                    yield c, d, src, os.path.join(exp, c, f)
                else:
                    # the model's own monthly file  <id>.<coll>.YYYYMM01_0000z.nc4  -> <id>.<coll>.monthly.YYYYMM.nc4
                    parts = f.split('.')
                    if len(parts) >= 4 and parts[-2].endswith('01_0000z') and parts[-2][:6] == d and parts[-3] == c:
                        name = '.'.join(parts[:-2] + ['monthly', d, parts[-1]])
                        yield c, d, src, os.path.join(exp, c, name)


def main(argv):
    if not argv or argv[0].startswith('-'):
        print(__doc__)
        return 1
    exp = argv[0]
    colls, verify, action = [], False, None
    i = 1
    while i < len(argv):
        if argv[i] == '-c':
            i += 1
            while i < len(argv) and not argv[i].startswith('-'):
                colls.append(argv[i]); i += 1
            continue
        if argv[i] == '--verify': verify = True
        elif argv[i] == '--link': action = 'link'
        elif argv[i] == '--remove': action = 'remove'
        i += 1

    tot = n = 0
    per = {}
    for c, d, src, dst in pairs(exp, colls):
        if not os.path.isfile(dst) or os.path.islink(dst):
            continue
        a, b = os.stat(src), os.stat(dst)
        if (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino) or a.st_size != b.st_size:
            continue
        if verify and not filecmp.cmp(src, dst, shallow=False):
            print('DIFFERENT, skipped: %s' % src)
            continue
        n += 1
        tot += a.st_size
        per[c] = per.get(c, 0) + a.st_size
        if action == 'link':
            tmp = src + '.dedup_tmp'
            try:
                os.link(dst, tmp)
                os.replace(tmp, src)
            except OSError as e:
                print('cannot link %s: %s' % (src, e))
                if os.path.exists(tmp):
                    os.remove(tmp)
        elif action == 'remove':
            os.remove(src)
    for c in sorted(per):
        print('%-28s %8.1f GB' % (c, per[c] / 1e9))
    print('%d duplicate files, %.1f GB %s' % (n, tot / 1e9,
          {None: 'would be freed (dry run)', 'link': 'freed (replaced by hard links)', 'remove': 'freed (removed)'}[action]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
