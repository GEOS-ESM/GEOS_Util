"""A small interpreter for the plain-language part of GrADS scripts (variables, if/else/endif, while, string and number
expressions, getresource): the plot configuration of hplt, zplt, progz ... is kept in the GrADS scripts themselves and
is evaluated here, so the python plots follow the scripts when the scripts change.

Only the statements of that kind are run.  A GrADS command (a line that starts with a quote) is evaluated as a string and
handed to a function in `commands`; 'getresource FILE KEY' and 'd NUMBER' are known, everything else is ignored.
"""
import re


class GSError(Exception):
    pass


def _num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def fmt(v):
    if isinstance(v, str):
        return v
    if v == int(v) and abs(v) < 1e15:
        return str(int(v))
    return '%.7g' % v


class GS:
    def __init__(self, variables=None, plotrc=None, max_loops=10000):
        self.v = dict(variables or {})
        self.v.setdefault('result', '')
        self.rc = plotrc
        self.max_loops = max_loops

    # ------------------------------------------------------------------ expressions
    def tokenize(self, s):
        toks, i, n = [], 0, len(s)
        while i < n:
            c = s[i]
            if c in ' \t':
                i += 1
            elif c in '"\'':
                j = s.find(c, i + 1)
                if j < 0:
                    j = n
                toks.append(('str', s[i + 1:j]))
                i = j + 1
            elif c.isdigit() or (c == '.' and i + 1 < n and s[i + 1].isdigit()):
                m = re.match(r'(\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?)', s[i:])
                toks.append(('num', m.group(1)))
                i += len(m.group(1))
            elif c.isalpha() or c == '_':
                m = re.match(r'[A-Za-z_][A-Za-z_0-9.]*', s[i:])
                toks.append(('id', m.group(0)))
                i += len(m.group(0))
            elif s[i:i + 2] in ('!=', '<=', '>=', '=='):
                toks.append(('op', s[i:i + 2]))
                i += 2
            else:
                toks.append(('op', c))
                i += 1
        return toks

    def eval(self, s):
        self.t = self.tokenize(s)
        self.p = 0
        v = self._or()
        return v

    def peek(self):
        return self.t[self.p] if self.p < len(self.t) else (None, None)

    def _or(self):
        a = self._and()
        while self.peek() == ('op', '|'):
            self.p += 1
            b = self._and()
            a = 1 if (self._truth(a) or self._truth(b)) else 0
        return a

    def _and(self):
        a = self._cmp()
        while self.peek() == ('op', '&'):
            self.p += 1
            b = self._cmp()
            a = 1 if (self._truth(a) and self._truth(b)) else 0
        return a

    @staticmethod
    def _truth(v):
        return bool(_num(v)) if _num(v) is not None else bool(v)

    def _cmp(self):
        a = self._add()
        k, o = self.peek()
        if k == 'op' and o in ('=', '==', '!=', '<', '>', '<=', '>='):
            self.p += 1
            b = self._add()
            x, y = _num(a), _num(b)
            if x is not None and y is not None:
                a, b = x, y
            else:
                a, b = str(a).strip(), str(b).strip()
            return int({'=': a == b, '==': a == b, '!=': a != b, '<': a < b, '>': a > b, '<=': a <= b, '>=': a >= b}[o])
        return a

    def _add(self):
        a = self._mul()
        while True:
            k, o = self.peek()
            if k == 'op' and o in '+-' and o != '':
                self.p += 1
                b = self._mul()
                x, y = _num(a), _num(b)
                if x is None or y is None:
                    raise GSError('not a number: %r %s %r' % (a, o, b))
                a = x + y if o == '+' else x - y
            else:
                return a

    def _mul(self):
        a = self._cat()
        while True:
            k, o = self.peek()
            if k == 'op' and o in ('*', '/'):
                self.p += 1
                b = self._cat()
                x, y = _num(a), _num(b)
                if x is None or y is None:
                    raise GSError('not a number: %r %s %r' % (a, o, b))
                a = x * y if o == '*' else (x / y if y else 0.0)
            else:
                return a

    def _cat(self):
        a = self._atom()
        while True:
            k, o = self.peek()
            if k in ('str', 'num', 'id') or (k == 'op' and o == '('):
                b = self._atom()
                a = fmt(a) + fmt(b)
            else:
                return a

    def _atom(self):
        k, o = self.peek()
        if k is None:
            return ''
        self.p += 1
        if k == 'str':
            return o
        if k == 'num':
            return float(o) if ('.' in o or 'e' in o.lower()) else int(o)
        if k == 'op' and o == '(':
            v = self._or()
            if self.peek() == ('op', ')'):
                self.p += 1
            return v
        if k == 'op' and o == '-':
            v = self._atom()
            x = _num(v)
            return -x if x is not None else v
        if k == 'op' and o == '+':
            return self._atom()
        if k == 'id':
            if self.peek() == ('op', '('):
                self.p += 1
                args = []
                while self.peek() != ('op', ')') and self.peek()[0] is not None:
                    args.append(self._or())
                    if self.peek() == ('op', ','):
                        self.p += 1
                if self.peek() == ('op', ')'):
                    self.p += 1
                return self._call(o, args)
            return self.v.get(o, o)
        return ''

    def _call(self, name, a):
        if name == 'subwrd':
            w = fmt(a[0]).split()
            n = int(float(a[1]))
            return w[n - 1] if 1 <= n <= len(w) else ''
        if name == 'substr':
            s, i, n = fmt(a[0]), int(float(a[1])), int(float(a[2]))
            return s[i - 1:i - 1 + n]
        if name in ('getlength', 'strlen'):
            return len(fmt(a[0]))
        if name == 'math_abs':
            return abs(float(a[0]))
        raise GSError('function %s' % name)

    # ------------------------------------------------------------------ statements
    @staticmethod
    def _split_semicolons(line):
        out, cur, q = [], '', None
        for ch in line:
            if q:
                cur += ch
                if ch == q:
                    q = None
            elif ch in '"\'':
                q = ch
                cur += ch
            elif ch == ';':
                out.append(cur)
                cur = ''
            else:
                cur += ch
        out.append(cur)
        return [x.strip() for x in out if x.strip()]

    def parse(self, lines):
        stmts = []
        for line in lines:
            s = line.strip()
            if not s or s.startswith('*'):
                continue
            stmts += self._split_semicolons(s)
        return self._block(stmts, 0)[0]

    def _block(self, stmts, i, stop=()):
        out = []
        while i < len(stmts):
            s = stmts[i]
            low = s.lower()
            if low.split('(')[0].strip() in stop or low in stop:
                return out, i
            m = re.match(r'if\s*\((.*)\)\s*(then)?\s*$', s, re.I | re.S)
            if m:
                cond = m.group(1)
                body, i = self._block(stmts, i + 1, ('else', 'endif'))
                els = []
                if i < len(stmts) and stmts[i].lower() == 'else':
                    els, i = self._block(stmts, i + 1, ('endif',))
                out.append(('if', cond, body, els))
                i += 1
                continue
            m = re.match(r'while\s*\((.*)\)\s*$', s, re.I | re.S)
            if m:
                body, i = self._block(stmts, i + 1, ('endwhile',))
                out.append(('while', m.group(1), body))
                i += 1
                continue
            out.append(('stmt', s))
            i += 1
        return out, i

    def run_lines(self, lines):
        self.exec(self.parse(lines))

    def exec(self, block):
        for st in block:
            if st[0] == 'if':
                if self._truth(self.eval(st[1])):
                    self.exec(st[2])
                else:
                    self.exec(st[3])
            elif st[0] == 'while':
                n = 0
                while self._truth(self.eval(st[1])):
                    self.exec(st[2])
                    n += 1
                    if n > self.max_loops:
                        raise GSError('loop')
            else:
                self._stmt(st[1])

    def _stmt(self, s):
        if s[0] in '\'"':
            cmd = fmt(self.eval(s)).strip()
            self._command(cmd)
            return
        m = re.match(r'([A-Za-z_][A-Za-z_0-9.]*)\s*=\s*(.*)$', s, re.S)
        if m:
            self.v[m.group(1)] = self.eval(m.group(2))
            return
        # 'say', 'pull', 'return' ... are not needed here

    def _command(self, cmd):
        w = cmd.split()
        if not w:
            return
        if w[0] == 'getresource' and len(w) >= 3:
            val = self.rc.get(w[2]) if self.rc is not None else None
            self.v['result'] = val if val is not None else 'NULL'
        elif w[0] == 'd' and len(w) >= 2:
            x = _num(' '.join(w[1:]))
            if x is None:
                try:
                    x = _num(fmt(GS(self.v).eval(' '.join(w[1:]))))
                except Exception:
                    x = None
            if x is not None:
                self.v['result'] = 'Result value = %s' % fmt(x)
        elif w[0] == 'getint' or (len(w) >= 2 and w[0] == "'getint"):
            x = _num(w[1]) if len(w) > 1 else None
            if x is not None:
                self.v['result'] = str(int(x))


def run_region(path, start_pat, end_pat, variables, plotrc, skip=()):
    """run the lines of the script between the first line that matches start_pat and the next line that matches end_pat
    (the start line is run, the end line is not)"""
    lines = open(path).read().splitlines()
    i0 = next(i for i, l in enumerate(lines) if re.search(start_pat, l))
    i1 = next(i for i in range(i0 + 1, len(lines)) if re.search(end_pat, lines[i]))
    gs = GS(variables, plotrc)
    gs.run_lines([l for l in lines[i0:i1] if not any(re.search(p, l) for p in skip)])
    return gs.v
