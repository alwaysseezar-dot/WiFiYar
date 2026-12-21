#!/usr/bin/env python3
"""Makes dense code readable WITHOUT changing what it does (no black / autopep8 needed).

  * `a = 1; b = 2`          -> one statement per line
  * `if x: do()`            -> header on one line, body on the next (also for else / for / while / try / except / with / def / class)
  * a line longer than MAX  -> broken inside its brackets, one argument per line (and at `and` / `or` inside brackets / in long if-conditions)
  * a long trailing comment -> moved to its own line above the code; a long comment line is wrapped (pragma comments are left alone)

Every file is checked after the change: the syntax tree must be IDENTICAL to the original and no comment may be lost,
otherwise the file is left untouched and reported. Running it twice changes nothing (idempotent).

  python tools/reflow.py              reflow wifiyar/ tools/ tests/ in place
  python tools/reflow.py --check      only report what would change (exit 1 if something would)
  python tools/reflow.py path.py ...  only these files / folders
"""
import ast, glob, io, os, re, sys, textwrap, tokenize

MAX = 110
INDENT = "    "
HEADERS = {"if", "elif", "else", "for", "while", "try", "except", "finally", "with", "def", "class"}
SKIP = (tokenize.NEWLINE, tokenize.NL, tokenize.ENDMARKER, tokenize.INDENT, tokenize.DEDENT, tokenize.COMMENT)
OPEN, CLOSE = {"(", "[", "{"}, {")", "]", "}"}


def scan(text):
    """Tokens of ONE physical line, with bracket depth; the inside of f-strings is marked inert (never split there)."""
    out, depth, fs = [], 0, 0
    for t in tokenize.generate_tokens(io.StringIO(text + "\n").readline):
        if t.type in SKIP:
            continue
        if t.start[0] != 1 or t.end[0] != 1:
            raise ValueError("multi-line token")
        inert = fs > 0
        if t.type == tokenize.FSTRING_START:
            fs += 1
            inert = True
        elif t.type == tokenize.FSTRING_END:
            fs -= 1
            inert = True
        d = depth
        if t.type == tokenize.OP and not inert:
            if t.string in OPEN:
                depth += 1
            elif t.string in CLOSE:
                depth -= 1
                d = depth
        out.append({"t": t.type, "s": t.string, "a": t.start[1], "b": t.end[1], "d": d, "inert": inert})
    return out


def is_op(k, s):
    return k["t"] == tokenize.OP and k["s"] == s and not k["inert"]
def is_name(k, s):
    return k["t"] == tokenize.NAME and k["s"] == s and not k["inert"]


def cut(text, toks, is_sep):
    """Pieces of `text` between depth-0 separators (a comma that belongs to a lambda's parameters is not a separator)."""
    pieces, start, lam = [], 0, 0
    for k in toks:
        if k["inert"] or k["d"] != 0:
            continue
        if is_name(k, "lambda"):
            lam += 1
        elif is_op(k, ":") and lam:
            lam -= 1
        elif is_sep(k) and not lam:
            pieces.append(text[start:k["a"]])
            start = k["a"] if k["s"] in ("and", "or") else k["b"]
    pieces.append(text[start:])
    return [p.strip() for p in pieces]


def split_statements(text):
    """[(extra_indent_levels, statement_text)]: separates `a; b` and `if x: y`."""
    toks = scan(text)
    if not toks:
        return [(0, text)]
    first, header_end = toks[0], None
    if (
        first["t"] == tokenize.NAME
        and (
            first["s"] in HEADERS
            or (first["s"] == "async" and len(toks) > 1 and toks[1]["s"] in ("def", "for", "with"))
        )
    ):
        lam = 0
        for i, k in enumerate(toks):
            if k["inert"] or k["d"] != 0:
                continue
            if is_name(k, "lambda"):
                lam += 1
            elif is_op(k, ":"):
                if lam:
                    lam -= 1
                else:
                    header_end = i
                    break
    if header_end is not None:
        # header only
        if header_end == len(toks) - 1:
            return [(0, text)]
        rest = toks[header_end + 1:]
        body = text[rest[0]["a"]:]
        shifted = [dict(k, a=k["a"] - rest[0]["a"], b=k["b"] - rest[0]["a"]) for k in rest]
        stmts = [s for s in cut(body, shifted, lambda k: is_op(k, ";")) if s]
        return [(0, text[:toks[header_end]["b"]])] + [(1, s) for s in stmts]
    stmts = [s for s in cut(text, toks, lambda k: is_op(k, ";")) if s]
    return [(0, s) for s in stmts] or [(0, text)]


def bool_parts(s, toks):
    parts = cut(s, toks, lambda k: k["t"] == tokenize.NAME and k["s"] in ("and", "or"))
    return [p for p in parts if p]


def wrap(s, ind, nested=False):
    """Lines for statement `s` (nested: `s` is already inside brackets, so it may be broken at and / or)."""
    if len(ind) + len(s) <= MAX:
        return [ind + s]
    try:
        toks = scan(s)
    except Exception:
        return [ind + s]
    if nested:
        parts = bool_parts(s, toks)
        if len(parts) > 1:
            lines = []
            for p in parts:
                lines += wrap(p, ind, True)
            return lines
    elif toks and toks[0]["s"] in ("if", "elif", "while") and s.endswith(":") and not toks[0]["inert"]:
        cond = s[len(toks[0]["s"]):-1].strip()
        try:
            ctoks = scan(cond)
        except Exception:
            return [ind + s]
        if len(bool_parts(cond, ctoks)) > 1:
            return [ind + toks[0]["s"] + " ("] + wrap(cond, ind + INDENT, True) + [ind + "):"]
    pairs, stack = [], []
    for k in toks:
        if k["inert"] or k["t"] != tokenize.OP:
            continue
        if k["s"] in OPEN:
            stack.append(k)
        elif k["s"] in CLOSE:
            if not stack:
                return [ind + s]
            o = stack.pop()
            if o["d"] == 0:
                pairs.append((o["a"], k["a"]))
    pairs = [p for p in pairs if s[p[0] + 1:p[1]].strip()]
    if not pairs:
        return [ind + s]
    o, c = max(pairs, key=lambda p: p[1] - p[0])
    head, body, tail = s[:o + 1].rstrip(), s[o + 1:c].strip(), s[c:].rstrip()
    inner = ind + INDENT
    if len(inner) + len(body) <= MAX:
        body_lines = [inner + body]
    else:
        btoks = scan(body)
        items = cut(body, btoks, lambda k: is_op(k, ","))
        trailing = body.endswith(",")
        if trailing and items and items[-1] == "":
            items.pop()
        if len(items) > 1 or trailing:
            body_lines = []
            for i, item in enumerate(items):
                comma = "," if (i < len(items) - 1 or trailing) else ""
                body_lines += wrap(item + comma, inner, True)
        else:
            body_lines = wrap(body, inner, True)
    return [ind + head] + body_lines + [ind + tail]


def reflow_source(src):
    lines = src.split("\n")
    repl, cur = {}, []
    for tk in tokenize.generate_tokens(io.StringIO(src).readline):
        if (
            not cur
            and tk.type in (
                tokenize.NL, tokenize.ENDMARKER, tokenize.INDENT, tokenize.DEDENT, tokenize.COMMENT
            )
        ):
            continue
        if tk.type == tokenize.NL:
            continue
        if tk.type != tokenize.NEWLINE:
            cur.append(tk)
            continue
        toks, cur = cur, []
        row = toks[0].start[0]
        if any(t.start[0] != row or t.end[0] != row for t in toks) or tk.start[0] != row:
            continue
        line = lines[row - 1]
        code = [t for t in toks if t.type not in (tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT)]
        comment = next((t.string for t in toks if t.type == tokenize.COMMENT), None)
        if not code:
            continue
        a, b = code[0].start[1], code[-1].end[1]
        indent = line[:a]
        if indent.strip():
            continue
        text = line[a:b]
        out = []
        try:
            for lvl, st in split_statements(text):
                out += wrap(st, indent + INDENT * lvl)
        except Exception:
            continue
        if out == [indent + text]:
            continue
        if comment:
            out = [indent + comment] + out
        repl[row] = out
    res = []
    for i, line in enumerate(lines, 1):
        if i in repl:
            res += repl[i]
        else:
            res.append(line)
    return "\n".join(res)


PRAGMA = re.compile(r"noqa|pragma|type:|pylint|fmt:|coding[:=]|^#!")


def comment_lines(ind, text):
    body = text.lstrip("#").strip()
    chunks = textwrap.wrap(body, max(30, MAX - len(ind) - 2), break_long_words=False, break_on_hyphens=False)
    return [ind + "# " + c for c in chunks] if len(chunks) > 1 else [ind + text]


def reflow_comments(src):
    """Long trailing comments go on their own line above the code; long comment lines are wrapped."""
    lines = src.split("\n")
    repl = {}
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        if t.type != tokenize.COMMENT or PRAGMA.search(t.string):
            continue
        row, col = t.start
        line = lines[row - 1]
        if len(line) <= MAX:
            continue
        if row > 1 and lines[row - 2].rstrip().endswith("\\"):
            continue  # a comment line may not interrupt a backslash continuation
        code = line[:col]
        ind = code[: len(code) - len(code.lstrip())]
        if code.strip():
            out = comment_lines(ind, t.string)
            if out == [ind + t.string]:
                continue
            out = out + [code.rstrip()]
        else:
            out = comment_lines(code, t.string)
            if out == [line]:
                continue
        repl[row] = out
    res = []
    for i, line in enumerate(lines, 1):
        res += repl[i] if i in repl else [line]
    return "\n".join(res)


def comments_of(src):
    """Every word of every comment, in order: wrapping / moving a comment must not change this."""
    return [
        w
        for t in tokenize.generate_tokens(io.StringIO(src).readline)
        if t.type == tokenize.COMMENT
        for w in t.string.lstrip("#").split()
    ]


def process(path, write):
    old = open(path, encoding="utf-8").read()
    try:
        new = reflow_comments(reflow_source(old))
    except Exception as e:
        return "ERROR", f"{type(e).__name__}: {e}"
    if new == old:
        return "same", ""
    try:
        if ast.dump(ast.parse(old)) != ast.dump(ast.parse(new)):
            return "REJECTED", "syntax tree differs"
        if comments_of(old) != comments_of(new):
            return "REJECTED", "a comment was lost"
        if reflow_comments(reflow_source(new)) != new:
            return "REJECTED", "not idempotent"
    except SyntaxError as e:
        return "REJECTED", f"syntax error: {e}"
    if write:
        open(path, "w", encoding="utf-8").write(new)
    return "changed", f"{old.count(chr(10))} -> {new.count(chr(10))} lines"


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check = "--check" in sys.argv
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.chdir(root)
    paths = []
    for a in args or ["wifiyar", "tools", "tests"]:
        paths += glob.glob(a + "/**/*.py", recursive=True) if os.path.isdir(a) else [a]
    bad = changed = 0
    for p in sorted(set(paths)):
        st, info = process(p, write=not check)
        if st in ("changed", "ERROR", "REJECTED"):
            print(f"{st:9} {p} {info}")
        changed += st == "changed"
        bad += st in ("ERROR", "REJECTED")
    print(f"\n{changed} file(s) {'would change' if check else 'reflowed'}; {bad} problem(s)")
    sys.exit(1 if bad or (check and changed) else 0)


if __name__ == "__main__":
    main()
