#!/usr/bin/env python3
"""An exact calculator, and claims about numbers that anyone can work out again.

  calc.py "31/39"                     prints the line a report can hold:  calc: 31/39 = 0.794872
  calc.py "31/39 = 79.5%"             true (exit 0), false (1, with the right value) or cannot tell (4)
  calc.py -f FILE                     the expression is in FILE: for a shell that changes %, *, ^ or quotes
  calc.py check FILE...               works out every `calc:` line of the files again
  --root DIR                          the checkout whose files the claims name (default: the one you stand in)

Numbers are exact: 0.1 is one tenth, and 1/3*3 is 1. Write 74000 or 74_000, 1.5e6, 79.5%, 10pp (percentage points),
and times as 3h20m, 90s, 1.5h, 2d, 250ms.

  + - * / ** ( )                      ^ is a power too
  pct(a, b)                           a as a percentage of b
  change(a, b)                        from a to b, in percent of a
  points(40%, 50%)                    from one percentage to another, in percentage points
  sum mean median min max             of the numbers given, or of values(...)
  abs round(x, digits) floor ceil sqrt ln log10 exp pi
  count("F.json", key="v")            how many rows of F match; no key counts every row
  total("F.json", "key", other="v")   the sum of one key; values(...) gives them to mean, median, min, max
  lines("F")                          how many lines F has

F is a path from the checkout's top, JSON (a list) or one JSON value a line; "F.json#a.b" is the list inside it.

A claim is a line of its own in a report. A list mark before it is fine, and `# words` may end it:

  calc: 31/39 = 79.5%                 true when the value rounds to the digits written. A plain whole number is exact
  calc: 1240/7 ~ 177                  rounds to it, a whole number too
  calc: 74000/120000 ~ 0.6 +- 0.05    within the margin
  calc: 31/39 > 3/4                   also < <= >=

Exit: 0 worked out, or every claim true. 1 a claim is false. 2 something cannot be read. 4 cannot tell.
"""
import decimal
import json
import re
import sys
from fractions import Fraction as F
from math import ceil, floor, isqrt
from pathlib import Path

import foundry_profile as fp

TEXT, DEPTH, BITS, EXPONENT, FILE_MB, CLAIMS = 2000, 40, 40_000, 1000, 50, 500
CTX = decimal.Context(prec=50, Emax=999_999, Emin=-999_999)
UNITS = {"d": F(86400), "h": F(3600), "m": F(60), "s": F(1), "ms": F(1, 1000)}
NUMBER = r"(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)"
TIME = re.compile(rf"(?:{NUMBER}(?:ms|[dhms]))+(?![A-Za-z0-9_.])")
NUM = re.compile(rf"({NUMBER})(?:[eE]([+-]?\d+))?(%|pp(?![A-Za-z0-9_]))?")
NAME = re.compile(r"[A-Za-z_][\w.]*")
OPS = ("**", "+-", "<=", ">=", "==", "!=", "+", "-", "*", "/", "(", ")", ",", "=", "~", "<", ">")
PLAIN = str.maketrans({"−": "-", "–": "-", "×": "*", "·": "*", "÷": "/", "^": "**", "≈": "~", "“": '"', "”": '"',
                       "≤": "<=", "≥": ">=", "±": "+-", "\u00a0": " ", "\u202f": " "})
KINDS = {"num": "a plain number", "pct": "a percentage", "pp": "percentage points", "time": "a time"}


class Bad(Exception):
    """The text cannot be read or worked out."""


class Unsure(Exception):
    """It was worked out, and not closely enough to say."""


class V:
    """A value that lies in [lo, hi], both fractions; lo == hi when it is exact. `kind` is a key of KINDS."""
    __slots__ = ("lo", "hi", "kind")

    def __init__(self, lo, hi=None, kind="num"):
        self.lo, self.hi, self.kind = F(lo), F(lo if hi is None else hi), kind
        if max(abs(x).bit_length() for q in (self.lo, self.hi) for x in (q.numerator, q.denominator)) > BITS:
            raise Bad("the number is too long to work with")

    @property
    def exact(self):
        return self.lo == self.hi

    def as_kind(self, kind):
        return V(self.lo, self.hi, kind)


# ------------------------------------------------------------------------------------------------- reading

def number(text, exp=None):
    """(value, the size of its last digit) of a literal."""
    if text.endswith("_") or "__" in text or "_." in text or "._" in text:
        raise Bad(f"{text}: a _ stands between two digits")
    e = int(exp) if exp and len(exp) < 8 else 0 if not exp else EXPONENT + 1
    if abs(e) > EXPONENT:
        raise Bad(f"an exponent of more than {EXPONENT} is refused")
    whole, _, frac = text.replace("_", "").partition(".")
    step = F(10) ** (e - len(frac))
    return int((whole or "0") + frac) * step, step


def note_at(text):
    """Where the note (`# words`) of a text begins, or its end. A # in quotes is part of a file's name."""
    m = re.match(r"""(?:"[^"]*"|'[^']*'|[^#])*""", text)
    return m.end()


def tokens(text):
    """[(kind, value, where)]: lit, str, name or op."""
    out, i = [], 0
    while i < len(text):
        c = text[i]
        if c.isspace():
            i += 1
        elif c == "#":  # a note
            break
        elif c in "\"'":
            j = text.find(c, i + 1)
            if j < 0:
                raise Bad("a quote is not closed")
            out.append(("str", text[i + 1:j], i))
            i = j + 1
        elif c in "0123456789" or (c == "." and text[i + 1:i + 2].isdigit()):
            m = TIME.match(text, i)
            if m:
                total, step, last = F(0), None, None
                for n, u in re.findall(rf"({NUMBER})(ms|[dhms])", m[0]):
                    if last and UNITS[u] >= last:
                        raise Bad(f"{m[0]}: the units of a time go from large to small")
                    v, s = number(n)
                    total, step, last = total + v * UNITS[u], s * UNITS[u], UNITS[u]
                out.append(("lit", (V(total, kind="time"), step, False), i))
            else:
                m = NUM.match(text, i)
                v, step = number(m[1], m[2])
                kind = {"%": "pct", "pp": "pp"}.get(m[3], "num")
                part = 1 if kind == "num" else F(1, 100)
                out.append(("lit", (V(v * part, kind=kind), step * part, kind == "num" and "." not in m[1] and not m[2]), i))
            i = m.end()
        elif NAME.match(text, i):
            m = NAME.match(text, i)
            out.append(("name", m[0], i))
            i = m.end()
        else:
            op = next((o for o in OPS if text.startswith(o, i)), None)
            if not op:
                raise Bad(f"{c!r} is not read here" + (" (% follows its number: 5%; there is no remainder)" if c == "%" else ""))
            out.append(("op", op, i))
            i += len(op)
    return out


class Reader:
    """Reads tokens into a tree of ("lit", V, step, whole) | ("neg", x) | ("bin", op, a, b) | ("call", name, args, keys)."""

    def __init__(self, text):
        if len(text) > TEXT:
            raise Bad(f"longer than {TEXT} characters")
        self.toks, self.i, self.depth = tokens(text.translate(PLAIN)), 0, 0

    def op(self, *want):
        if self.i < len(self.toks) and self.toks[self.i][0] == "op" and self.toks[self.i][1] in want:
            self.i += 1
            return self.toks[self.i - 1][1]
        return None

    def need(self, op):
        if not self.op(op):
            raise Bad(f"expected {op!r} {self.near()}")

    def near(self):
        if self.i >= len(self.toks):
            return "at the end"
        k, v, _ = self.toks[self.i]
        return f"before {show(v[0]) if k == 'lit' else repr(v)}"

    def sum(self):
        self.depth += 1
        if self.depth > DEPTH:
            raise Bad("nested too deep")
        x = self.product()
        while o := self.op("+", "-"):
            x = ("bin", o, x, self.product())
        self.depth -= 1
        return x

    def product(self):
        x = self.signed()
        while o := self.op("*", "/"):
            x = ("bin", o, x, self.signed())
        return x

    def signed(self):
        minus = False
        while o := self.op("-", "+", "+-"):
            minus ^= o != "+"
        x = self.power()
        return ("neg", x) if minus else x

    def power(self):
        x = self.atom()
        if self.op("**"):
            self.depth += 1
            if self.depth > DEPTH:
                raise Bad("nested too deep")
            x = ("bin", "**", x, self.signed())
            self.depth -= 1
        return x

    def atom(self):
        if self.op("("):
            x = self.sum()
            self.need(")")
            return x
        if self.i >= len(self.toks) or self.toks[self.i][0] == "op":
            raise Bad(f"expected a number {self.near()}")
        kind, v, _ = self.toks[self.i]
        self.i += 1
        if kind == "lit":
            return ("lit", *v)
        if kind == "str":
            raise Bad(f"{v!r}: a text stands only in count, total, values and lines")
        if v == "pi":
            return ("pi",)
        if v not in CALLS:
            raise Bad(f"{v!r} is not known here (known: {', '.join(sorted(CALLS))}, pi)")
        self.need("(")
        args, keys = [], {}
        while not self.op(")"):
            if args or keys:
                if not self.op(","):
                    raise Bad(f"expected ',' or ')' {self.near()}")
            tok = self.toks[self.i] if self.i < len(self.toks) else ("end", None, 0)
            after = self.toks[self.i + 1] if self.i + 1 < len(self.toks) else ("end", None, 0)
            if tok[0] in ("name", "str") and after[:2] in (("op", "="), ("op", "==")):
                self.i += 2
                keys[tok[1]] = self.given()
            elif tok[0] == "str":
                self.i += 1
                args.append(("str", tok[1]))
            else:
                args.append(self.sum())
        return ("call", v, args, keys)

    def given(self):
        """The value a row's key must have: a text, a number, true, false or null."""
        minus = bool(self.op("-"))
        kind, v, _ = self.toks[self.i] if self.i < len(self.toks) else ("end", None, 0)
        self.i += 1
        if kind == "str" and not minus:
            return v
        if kind == "lit" and v[0].kind == "num":
            return -v[0].lo if minus else v[0].lo
        if kind == "name" and not minus:  # severity=high reads as severity="high"
            return {"true": True, "false": False, "null": None}.get(v.lower(), v)
        raise Bad("a key is compared with a text, a number, true, false or null")


# ------------------------------------------------------------------------------------------------- files

class Files:
    """The files the claims name, read once each, only inside `root`."""

    def __init__(self, root):
        self.root, self.kept, self.named = Path(root).resolve(), {}, []

    def path(self, name):
        rel = name.replace("\\", "/")
        if not rel.strip() or rel.startswith("/") or ":" in rel or "\0" in rel:
            raise Bad(f"{name!r}: a path from the checkout's top")
        p = (self.root / rel).resolve()
        if not p.is_relative_to(self.root):
            raise Bad(f"{name!r} is outside the checkout")
        if not p.is_file():
            raise Bad(f"{name!r}: no such file in {self.root.as_posix()}")
        if p.stat().st_size > FILE_MB * 1_000_000:
            raise Bad(f"{name!r} is over {FILE_MB} MB")
        rel = p.relative_to(self.root).as_posix()
        if rel not in self.named:
            self.named.append(rel)
        return p

    def text(self, name):
        try:
            return self.path(name).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as e:
            raise Bad(f"{name!r} cannot be read ({type(e).__name__})") from None

    def rows(self, name):
        if name in self.kept:
            return self.kept[name]
        file, _, inside = name.partition("#")
        text = self.text(file)
        try:
            doc = load(text)
        except ValueError:
            try:
                doc = [load(x) for x in text.split("\n") if x.strip()]
            except (ValueError, RecursionError):
                raise Bad(f"{file!r} is neither JSON nor one JSON value a line") from None
        except RecursionError:
            raise Bad(f"{file!r} is nested too deep") from None
        for key in [k for k in inside.split(".") if k]:
            if not isinstance(doc, dict) or key not in doc:
                raise Bad(f"{file!r} has no {inside!r}")
            doc = doc[key]
        if not isinstance(doc, list):
            lists = [k for k, v in doc.items() if isinstance(v, list)] if isinstance(doc, dict) else []
            raise Bad(f"{name!r} is not a list" + (f"; it holds the list(s) {', '.join(lists[:6])}: name one as "
                                                  f"\"{file}#{(inside + '.') if inside else ''}{lists[0]}\"" if lists else ""))
        self.kept[name] = doc
        return doc


def load(text):
    def real(x):
        m = re.fullmatch(r"(-?)([\d.]+)(?:[eE]([+-]?\d+))?", x)
        return number(m[2], m[3])[0] * (-1 if m[1] else 1)

    def const(x):
        raise ValueError(x)
    try:
        return json.loads(text, parse_float=real, parse_constant=const)
    except Bad as e:
        raise ValueError(str(e)) from None


MISSING = object()


def at(row, key):
    for k in [key] if isinstance(row, dict) and key in row else key.split("."):
        if not isinstance(row, dict) or k not in row:
            return MISSING
        row = row[k]
    return row


def same(a, b):
    if a is MISSING:
        return False
    number_like = [isinstance(x, (int, F)) and not isinstance(x, bool) for x in (a, b)]
    return a == b if all(number_like) else type(a) is type(b) and a == b


def matching(files, name, keys):
    rows = files.rows(name)
    for k in keys:
        if rows and all(at(r, k) is MISSING for r in rows):
            raise Bad(f"no row of {name!r} has the key {k!r}")
    return [r for r in rows if all(same(at(r, k), v) for k, v in keys.items())]


# ------------------------------------------------------------------------------------------------- working out

def add(a, b, sign=1):
    kinds = {a.kind, b.kind}
    if len(kinds) == 1:
        kind = "pp" if a.kind == "pct" and sign < 0 else a.kind
    elif kinds == {"pct", "pp"}:
        kind = "pct"
    elif "time" not in kinds and any(x.exact and x.lo == 1 and x.kind == "num" for x in (a, b)):
        kind = "num"  # 1 + 5% is 1.05 however it is read
    else:
        why = (": 100 + 5% can mean 105 or 100.05. Write 100 * (1 + 5%), or 100 + 0.05" if "time" not in kinds else "")
        raise Bad(f"{KINDS[a.kind]} and {KINDS[b.kind]} cannot be {'added' if sign > 0 else 'subtracted'}{why}")
    return V(a.lo + b.lo, a.hi + b.hi, kind) if sign > 0 else V(a.lo - b.hi, a.hi - b.lo, kind)


def neg(a):
    return V(-a.hi, -a.lo, a.kind)


def mul(a, b):
    kinds = [a.kind, b.kind]
    if kinds == ["time", "time"]:
        raise Bad("a time times a time is not a time")
    kind = "time" if "time" in kinds else a.kind if a.kind == b.kind else "pp" if "pp" in kinds else "num"
    ends = [x * y for x in {a.lo, a.hi} for y in {b.lo, b.hi}]
    return V(min(ends), max(ends), kind)


def div(a, b):
    if b.exact and b.lo == 0:
        raise Bad("division by zero")
    if b.lo <= 0 <= b.hi:
        raise Unsure("the divisor is too close to zero to tell")
    if b.kind == "time" and a.kind != "time":
        raise Bad(f"{KINDS[a.kind]} divided by a time has no kind here: divide by the hours, as in x / (3h20m / 1h)")
    kind = "num" if a.kind == b.kind or {a.kind, b.kind} == {"pct", "pp"} else a.kind
    ends = [x / y for x in {a.lo, a.hi} for y in {b.lo, b.hi}]
    return V(min(ends), max(ends), kind)


def through(f, a):
    """A rising function of decimals, over the interval, one unit of the 50th digit wider each way."""
    ends = []
    for x, way, far in ((a.lo, decimal.ROUND_FLOOR, -1), (a.hi, decimal.ROUND_CEILING, 1)):
        ctx = CTX.copy()
        ctx.rounding = way
        y = F(f(ctx.divide(decimal.Decimal(x.numerator), decimal.Decimal(x.denominator)), ctx))
        ends.append(y + far * abs(y) / 10 ** 48)
    return V(*ends)


def plain(a, what):
    if a.kind == "time":
        raise Bad(f"{what} of a time: divide it by a unit first, as in 3h20m / 1h")
    return a


def sqrt(a):
    plain(a, "the root")
    if a.hi < 0:
        raise Bad("the square root of a negative number")
    if a.lo < 0:
        raise Unsure("the number under the root is too close to zero to tell")
    if a.exact:
        n, d = isqrt(a.lo.numerator), isqrt(a.lo.denominator)
        if n * n == a.lo.numerator and d * d == a.lo.denominator:
            return V(F(n, d))
    return through(lambda x, c: c.sqrt(x), a)


def log(a, name):
    plain(a, "the logarithm")
    if a.hi <= 0:
        raise Bad("the logarithm of a number that is not above zero")
    if a.lo <= 0:
        raise Unsure("the number is too close to zero for its logarithm")
    if name == "log10" and a.exact:
        n = len(digits(max(a.lo.numerator, a.lo.denominator))) - 1
        if a.lo in (F(10) ** n, F(10) ** -n):
            return V(n if a.lo >= 1 else -n)
    return V(0) if a.exact and a.lo == 1 else through(lambda x, c: getattr(c, name)(x), a)


def exp(a):
    plain(a, "the exponential")
    if max(abs(a.lo), abs(a.hi)) > 10_000:
        raise Bad("exp of a number over 10000 is refused")
    return V(1) if a.exact and a.lo == 0 else through(lambda x, c: c.exp(x), a)


def power(a, b):
    plain(b, "the power")
    if a.kind == "time":
        raise Bad("a power of a time is not a time")
    if not b.exact or b.lo.denominator != 1:
        if b.exact and b.lo == F(1, 2):
            return sqrt(a)
        if a.exact and a.lo == 0 and b.lo > 0:
            return V(0)
        return exp(mul(b.as_kind("num"), log(a, "ln")))
    n = int(b.lo)
    size = max(x.bit_length() for q in (a.lo, a.hi) for x in (q.numerator, q.denominator))
    if size * abs(n) > BITS and (a.lo, a.hi) not in ((0, 0), (1, 1), (-1, -1)):
        raise Bad("the power is too large to work out")
    if n < 0:
        return div(V(1), power(a, V(-n)))
    ends = [a.lo ** (n if size > 1 or a.lo not in (1, -1) else n % 2), a.hi ** (n if size > 1 or a.hi not in (1, -1) else n % 2)]
    if n and n % 2 == 0 and a.lo < 0 < a.hi:
        ends.append(F(0))
    return V(min(ends), max(ends))


def digits(n):
    """The decimal digits of a whole number, long ones too (Python refuses str() past 4300)."""
    n = abs(n)
    if n.bit_length() < 10_000:
        return str(n)
    half = n.bit_length() * 3 // 20
    top, low = divmod(n, 10 ** half)
    return digits(top) + digits(low).rjust(half, "0")


def to_whole(a, places, how):
    """Round, floor or ceil at a number of decimals; a percentage at its own (79.5% has one)."""
    unit = F(10) ** -places * (F(1, 100) if a.kind in ("pct", "pp") else 1)

    def one(x):
        q = x / unit
        return {"floor": floor, "ceil": ceil}[how](q) if how != "round" else (floor(abs(q) + F(1, 2)) * (1 if q >= 0 else -1))
    lo, hi = one(a.lo), one(a.hi)
    if lo != hi:
        raise Unsure(f"{how}: the value is too close to where it turns")
    return V(lo * unit, kind=a.kind)


def flat(args, name):
    out = []
    for a in args:
        out += a if isinstance(a, list) else [a]
    if not out:
        raise Bad(f"{name} of no numbers")
    return out


def total(vs):
    """The sum. Pairs of pairs, so that a hundred thousand fractions stay quick."""
    if all(v.kind == "num" and v.exact for v in vs):
        ds = {v.lo.denominator for v in vs}
        if len(ds) == 1:
            return V(F(sum(v.lo.numerator for v in vs), ds.pop()))
    while len(vs) > 1:
        vs = [add(vs[i], vs[i + 1]) if i + 1 < len(vs) else vs[i] for i in range(0, len(vs), 2)]
    return vs[0]


def ordered(vs, name):
    if len({v.kind for v in vs}) > 1:
        raise Bad(f"{name} of numbers of different kinds ({', '.join(sorted({KINDS[v.kind] for v in vs}))})")
    return sorted(vs, key=lambda v: (v.lo, v.hi))


def c_median(vs):
    lows, highs = ordered(vs, "median"), sorted(vs, key=lambda v: (v.hi, v.lo))
    m, n = len(vs) // 2, len(vs)
    pick = lambda s, end: getattr(s[m], end) if n % 2 else (getattr(s[m - 1], end) + getattr(s[m], end)) / 2  # noqa: E731
    return V(pick(lows, "lo"), pick(highs, "hi"), vs[0].kind)


def c_change(a, b):
    if a.lo <= 0:
        raise Bad("change: a change in percent starts from a number above zero")
    d = V(b.lo - a.hi, b.hi - a.lo, a.kind) if a.kind == b.kind else add(b, a, -1)
    return div(d, a).as_kind("pct")


def c_pct(a, b):
    if (a.kind == "time") != (b.kind == "time"):
        raise Bad("pct: one of the two is a time")
    return div(a, b).as_kind("pct")


def c_points(a, b):
    if not {a.kind, b.kind} <= {"pct", "pp"}:
        raise Bad("points: both are percentages, as in points(40%, 50%)")
    return V(b.lo - a.hi, b.hi - a.lo, "pp")


def c_round(a, n=None):
    if n is not None and not (n.kind == "num" and n.exact and n.lo.denominator == 1 and abs(n.lo) <= 100):
        raise Bad("round: the digits are a whole number up to 100")
    return to_whole(a, int(n.lo) if n else 0, "round")


# name: (function, fewest, most numbers); None: any number of them, or values(...)
CALLS = {
    "pct": (c_pct, 2, 2), "change": (c_change, 2, 2), "points": (c_points, 2, 2),
    "abs": (lambda a: V(0 if a.lo <= 0 <= a.hi else min(abs(a.lo), abs(a.hi)), max(abs(a.lo), abs(a.hi)), a.kind), 1, 1),
    "round": (c_round, 1, 2), "floor": (lambda a: to_whole(a, 0, "floor"), 1, 1), "ceil": (lambda a: to_whole(a, 0, "ceil"), 1, 1),
    "sqrt": (sqrt, 1, 1), "ln": (lambda a: log(a, "ln"), 1, 1), "log10": (lambda a: log(a, "log10"), 1, 1), "exp": (exp, 1, 1),
    "sum": (total, None, None), "mean": (lambda vs: div(total(vs), V(len(vs))), None, None), "median": (c_median, None, None),
    "min": (lambda vs: V(ordered(vs, "min")[0].lo, min(v.hi for v in vs), vs[0].kind), None, None),
    "max": (lambda vs: V(max(v.lo for v in vs), max(v.hi for v in ordered(vs, "max")), vs[0].kind), None, None),
    "count": (None, 1, 1), "total": (None, 2, 2), "values": (None, 2, 2), "lines": (None, 1, 1),
}


def from_file(name, args, keys, files):
    if len(args) != CALLS[name][1] or any(a[0] != "str" for a in args):
        raise Bad({"count": 'count("F.json", key="v"): the file, then what a row must have',
                   "lines": 'lines("F"): the file'}.get(name, f'{name}("F.json", "key"): the file, then the key'))
    if files is None:
        raise Bad(f"{name}: no files can be read here")
    file = args[0][1]
    if name == "lines":
        if keys:
            raise Bad("lines takes the file only")
        t = files.text(file)
        return V(t.count("\n") + (bool(t) and not t.endswith("\n")))
    rows = matching(files, file, keys)
    if name == "count":
        return V(len(rows))
    key = args[1][1]
    got = [at(r, key) for r in rows]
    wrong = sum(not isinstance(v, (int, F)) or isinstance(v, bool) for v in got)
    if wrong:
        raise Bad(f"{wrong} of the {len(got)} row(s) of {file!r} have no number at {key!r}")
    if name == "values":
        return [V(v) for v in got]
    return total([V(v) for v in got]) if got else V(0)


def work_out(tree, files):
    kind = tree[0]
    if kind == "lit":
        return tree[1]
    if kind == "pi":
        p = F("3.14159265358979323846264338327950288419716939937510")
        return V(p, p + F(1, 10 ** 50))
    if kind == "neg":
        return neg(work_out(tree[1], files))
    if kind == "bin":
        a, b = one(work_out(tree[2], files)), one(work_out(tree[3], files))
        return {"+": add, "-": lambda a, b: add(a, b, -1), "*": mul, "/": div, "**": power}[tree[1]](a, b)
    _, name, args, keys = tree
    f, least, most = CALLS[name]
    if f is None:
        return from_file(name, args, keys, files)
    if keys or any(a[0] == "str" for a in args):
        raise Bad(f"{name} takes numbers only")
    vals = [work_out(a, files) for a in args]
    if least is None:
        return f(flat(vals, name))
    if not least <= len(vals) <= most:
        raise Bad(f"{name} takes {least}{f' or {most}' if most > least else ''} number(s), not {len(vals)}"
                  + (" (write 74000 or 74_000, not 74,000)" if len(vals) > most else ""))
    return f(*map(one, vals))


def one(v):
    if isinstance(v, list):
        raise Bad("values(...) goes in sum, mean, median, min or max")
    return v


# ------------------------------------------------------------------------------------------------- showing

def decimals(x, places):
    """A fraction with so many decimals, halves away from zero."""
    n = floor(abs(x) * 10 ** places + F(1, 2))
    s = digits(n).rjust(places + 1, "0")
    return ("-" if x < 0 and n else "") + (s[:-places] + "." + s[-places:] if places else s)


def size_of(x):
    """The power of ten of a fraction's first digit."""
    x = abs(x)
    e = len(digits(x.numerator)) - len(digits(x.denominator))
    return e if x >= F(10) ** e else e - 1


def ends_in(x):
    """How many decimals a fraction needs, or None when it never ends."""
    d, n = x.denominator, 0
    twos = fives = 0
    while d % 2 == 0:
        d, twos = d // 2, twos + 1
    while d % 5 == 0:
        d, fives = d // 5, fives + 1
    n = max(twos, fives)
    return n if d == 1 else None


def figure(v, scale=1, sig=6):
    """A number as a claim can hold it: in full when it is short, else rounded to `sig` digits and never to a whole one."""
    x = (v.lo + v.hi) / 2 * scale
    if x == 0:
        return "0" if v.exact else "0.0"
    e, n = size_of(x), ends_in(x) if v.exact else None
    if n is not None and n + max(e, 0) < 15 and n < 15:
        return decimals(x, n)
    if v.exact and x.denominator == 1 and e < 30:
        return decimals(x, 0)
    if -5 <= e < 15:
        return decimals(x, max(sig - 1 - e, 1))
    m = decimals(x / F(10) ** e, sig - 1)
    return f"{'1.' + '0' * (sig - 1) if m.lstrip('-').startswith('10') else m.lstrip('-')}e{e + m.lstrip('-').startswith('10')}" \
        if x > 0 else "-" + figure(neg(v), scale, sig)


def show(v):
    if v.kind == "pct":
        return figure(v, 100, 4) + "%"
    if v.kind == "pp":
        return figure(v, 100, 4) + "pp"
    if v.kind != "time":
        return figure(v)
    x, n = (v.lo + v.hi) / 2, ends_in(v.lo) if v.exact else None
    if x < 0:
        return "-" + show(neg(v))
    if 0 < x < 1:
        ms = x * 1000
        return decimals(ms, ends_in(ms) if n is not None and n < 12 else max(3 - size_of(ms), 0)) + "ms"
    places = n if n is not None and n <= 6 else 2
    x = F(floor(x * 10 ** places + F(1, 2)), 10 ** places)
    minutes, sec = divmod(x, 60)
    h, m = divmod(minutes, 60)
    s = decimals(sec, places) if sec or places == 2 else ""
    return "".join([f"{h}h" if h else "", f"{m}m" if m else "", f"{s}s" if s else ""]) or "0s"


# ------------------------------------------------------------------------------------------------- claims

def split(text):
    """(left tree, sign, right tree, margin tree) of a text; sign is None when it states no result."""
    r = Reader(text)
    if not r.toks:
        raise Bad("nothing to work out")
    left = r.sum()
    sign = r.op("=", "==", "~", "<", ">", "<=", ">=", "!=")
    right = margin = None
    if sign == "!=":
        raise Bad("!= is not a claim here: say what it is")
    if sign:
        right = r.sum()
        if r.op("+-"):
            margin = r.sum()
            if sign != "~":
                raise Bad("a margin goes with ~ : x ~ 0.6 +- 0.05")
    if r.i < len(r.toks):
        k, v, _ = r.toks[r.i]
        more = {",": " (write 74000 or 74_000, not 74,000)", "=": " (one = to a claim)"}.get(v if k == "op" else "", "")
        if k != "op" and r.i and r.toks[r.i - 1][0] == "lit" and r.toks[r.i - 1][1][0].kind == "pct":
            more = " (% follows a percentage: 5%; there is no remainder)"
        raise Bad(f"expected the end {r.near()}{more or ' (words go after a #)'}")
    return left, sign, right, margin


def literal(tree):
    """(step, whole) when the tree is one written number, with or without a minus."""
    while tree[0] == "neg":
        tree = tree[1]
    return tree[2:4] if tree[0] == "lit" else None


def within(v, lo, hi):
    """True, False, or None when the value's interval lies across an end."""
    return True if lo <= v.lo and v.hi <= hi else False if v.hi < lo or v.lo > hi else None


def judge(text, files=None):
    """(True, False or None, what to say) for a claim. Raises Bad for one that cannot be read."""
    left, sign, right, margin = split(text)
    if not sign:
        raise Bad("the claim states no result: write `calc: 31/39 = 79.5%`")
    try:
        a, b = one(work_out(left, files)), one(work_out(right, files))
        if (a.kind == "time") != (b.kind == "time"):
            raise Bad(f"{KINDS[a.kind]} is compared with {KINDS[b.kind]}")
        said = literal(right)
        if margin:
            m = one(work_out(margin, files))
            if m.kind != b.kind and {m.kind, b.kind} != {"pct", "pp"}:
                raise Bad(f"the margin is {KINDS[m.kind]} and the number {KINDS[b.kind]}: give both alike")
            if m.lo < 0:
                raise Bad("a margin is not below zero")
            ok = within(V(a.lo - b.hi, a.hi - b.lo), -m.lo, m.lo)
        elif sign in ("=", "==", "~"):
            if sign == "~" and not said:
                raise Bad("~ needs a written number, or a margin: x ~ 0.6 +- 0.05")
            half = said[0] / 2 if said and (sign == "~" or not said[1]) else 0
            ok = within(V(a.lo - b.hi, a.hi - b.lo), -half, half)
        else:
            if sign in (">", ">="):
                a, b = b, a
            strict = sign in ("<", ">")
            ok = True if (a.hi < b.lo if strict else a.hi <= b.lo) else False if (a.lo >= b.hi if strict else a.lo > b.hi) else None
            if sign in (">", ">="):
                a, b = b, a
        if ok and a.kind == "pct" and b.kind == "pp":
            ok = False
    except Unsure as e:
        return None, str(e)
    if ok is None:
        return None, f"it is {show(a)}, too close to tell"
    if ok:
        return True, ""
    shown = a.as_kind(b.kind) if a.kind == "num" and b.kind != "num" else a
    return False, f"it is {show(shown)}" + hint(left, a, b, said, sign, files)


def hint(left, a, b, said, sign, files):
    """What most likely went wrong with a false claim, or nothing."""
    if sign not in ("=", "==", "~") or a.kind == "time":
        return ""
    if a.kind == "pct" and b.kind == "pp":
        return ", a change in percent and not in percentage points"
    if said and b.lo:
        half = said[0] / 2
        if b.kind == "num" and abs(a.lo * 100 - b.lo) <= half:
            return " (the % sign is missing)"
        if b.kind != "num" and abs(a.lo * 100 - b.lo) <= half * 100:
            return " (the number was a percentage already)"
        if said[1] and abs(a.lo - b.lo) <= half:
            return " (for a rounded whole number write ~)"
    if left[0] == "call" and left[1] == "change":
        x, y = (one(work_out(t, files)) for t in left[2])
        if {x.kind, y.kind} <= {"pct", "pp"}:
            return f"; in percentage points it is {show(c_points(x, y))}"
    return ""


MARK = r"(?:(?:[-*+]|\d+[.)])\s+)?(?:\[[ xX]\]\s+)?"
CLAIM = re.compile(rf"\s*{MARK}[*_`]*calc:[*_`]*\s*(.*)", re.I)
BURIED = re.compile(r"(?<![\w`])calc:\s*([^`|]*[=~<>][^`|]*)", re.I)


def claims(text):
    """[(line number, the claim or None when it stands inside a line)]. A quotation (>) is somebody else's."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(">"):
            continue
        m = CLAIM.fullmatch(line)
        if m:
            out.append((n, m[1].strip().strip("`").rstrip("*").strip()))
        elif BURIED.search(line):
            out.append((n, None))
    return out


def check(text, root):
    """([(line, claim, "true" | "false" | "unsure" | "unreadable", what to say)], the files they name)."""
    out, files = [], Files(root)
    for n, claim in claims(text)[:CLAIMS]:
        if claim is None:
            out.append((n, "", "unreadable", "a claim stands on a line of its own, `calc:` first"))
            continue
        try:
            ok, why = judge(claim, files)
            out.append((n, claim, {True: "true", False: "false", None: "unsure"}[ok], why))
        except Bad as e:
            out.append((n, claim, "unreadable", str(e)))
    if len(claims(text)) > CLAIMS:
        out.append((claims(text)[CLAIMS][0], "", "unreadable", f"more than {CLAIMS} claims: the rest were not read"))
    return out, files.named


# ------------------------------------------------------------------------------------------------- command line

def main(argv):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    args = argv[1:]
    if fp.handle_version("calc.py", args):
        return 0
    if not args or args[-1] in ("-h", "--help") or args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if args else 2

    def stop(text):
        print(f"calc.py: {text}", file=sys.stderr)
        return 2
    root = None
    if "--root" in args:
        i = args.index("--root")
        if i + 1 >= len(args) or not Path(args[i + 1]).is_dir():
            return stop("--root needs a folder")
        root = Path(args[i + 1])
        del args[i:i + 2]
    root = root or fp.checkout() or Path.cwd()
    if args and args[0] == "check":
        return check_files(args[1:], root, stop)
    if args and args[0] == "-f":
        if len(args) != 2:
            return stop("-f takes one file")
        try:
            text = Path(args[1]).read_text(encoding="utf-8-sig").strip()
        except (OSError, UnicodeDecodeError) as e:
            return stop(f"{args[1]} cannot be read ({type(e).__name__})")
    else:
        text = " ".join(args).strip()
    text = re.sub(r"^calc:\s*", "", text, flags=re.I)
    if "\n" in text:
        return stop("one expression at a time; `calc.py check FILE` reads many claims")
    files = Files(root)
    try:
        left, sign, _, _ = split(text)
        end = note_at(text)
        if sign:
            ok, why = judge(text, files)
            print({True: "true", False: "false", None: "cannot tell"}[ok] + (f": {why}" if why else ""))
            return {True: 0, False: 1, None: 4}[ok]
        v = one(work_out(left, files))
    except Bad as e:
        return stop(str(e))
    except Unsure as e:
        print(f"cannot tell: {e}")
        return 4
    print(f"calc: {text[:end].strip()} = {show(v)}")
    if v.exact and v.kind == "num" and v.lo.denominator != 1 and ends_in(v.lo) is None and v.lo.denominator < 10 ** 9:
        print(f"  exactly {v.lo}")
    if left[0] == "call" and left[1] == "change":
        a, b = (one(work_out(t, files)) for t in left[2])
        if {a.kind, b.kind} <= {"pct", "pp"}:
            print(f"  in percentage points: {show(c_points(a, b))}")
    return 0


def check_files(names, root, stop):
    if not names or any(n.startswith("-") for n in names):
        return stop("check takes the files to read")
    seen = {"true": 0, "false": 0, "unsure": 0, "unreadable": 0}
    for name in names:
        try:
            text = Path(name).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as e:
            return stop(f"{name} cannot be read ({type(e).__name__})")
        for n, claim, word, why in check(text, root)[0]:
            seen[word] += 1
            if word != "true":
                print(f"{word.upper()} {name}:{n}: {claim}{': ' if claim else ''}{why}")
    print(f"calc check: {sum(seen.values())} claim(s): " + ", ".join(f"{n} {w}" for w, n in seen.items()))
    return 1 if seen["false"] else 2 if seen["unreadable"] else 4 if seen["unsure"] else 0


if __name__ == "__main__":
    sys.exit(fp.guarded("calc.py", main, sys.argv))
