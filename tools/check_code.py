"""Static checks that need no extra packages (no pyflakes / pylint needed):
  1. every name used in wifiyar/ is defined or imported, and every `module.attr` of our own modules exists;
  2. every SQL string literal in wifiyar/ is valid against the real schema (f-string SQL with a computed part is skipped).
   python tools/check_code.py          -> exit code 0 only when both are clean"""
import ast, builtins, glob, os, re, sqlite3, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)

def modname(path):
    return path[:-3].replace("/", ".").replace(".__init__", "")

def toplevel(tree):
    names = set()
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(n.name)
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                for x in ast.walk(t):
                    if isinstance(x, ast.Name):
                        names.add(x.id)
        elif isinstance(n, (ast.AnnAssign, ast.AugAssign)) and isinstance(n.target, ast.Name):
            names.add(n.target.id)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                names.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, (ast.If, ast.Try, ast.With)):
            for x in ast.walk(n):
                if isinstance(x, (ast.FunctionDef, ast.ClassDef)):
                    names.add(x.name)
                if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                    names.add(x.id)
                if isinstance(x, (ast.Import, ast.ImportFrom)):
                    for a in x.names:
                        names.add((a.asname or a.name).split(".")[0])
    return names

def check_names():
    trees = {
        modname(f): (
            f, ast.parse(open(f, encoding="utf-8").read(), f)
        ) for f in glob.glob("wifiyar/**/*.py", recursive=True)
    }
    tops = {m: toplevel(t) for m, (f, t) in trees.items()}
    problems = set()
    for m, (f, tree) in trees.items():
        bound = set(dir(builtins)) | {"__file__", "__name__"}
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                a = n.args
                for x in a.args + a.kwonlyargs + getattr(a, "posonlyargs", []):
                    bound.add(x.arg)
                if a.vararg:
                    bound.add(a.vararg.arg)
                if a.kwarg:
                    bound.add(a.kwarg.arg)
                if not isinstance(n, ast.Lambda):
                    bound.add(n.name)
            elif isinstance(n, ast.ClassDef):
                bound.add(n.name)
            elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                bound.add(n.id)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                for a in n.names:
                    bound.add((a.asname or a.name).split(".")[0])
            elif isinstance(n, ast.ExceptHandler) and n.name:
                bound.add(n.name)
            elif isinstance(n, (ast.Global, ast.Nonlocal)):
                bound.update(n.names)
        for n in ast.walk(tree):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in bound:
                problems.add((f, n.lineno, "undefined name " + n.id))
        alias = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom):
                pkg = m if f.endswith("__init__.py") else m.rsplit(".", 1)[0]
                parts = pkg.split(".")
                if n.level:
                    parts = parts[: len(parts) - (n.level - 1)]
                    full = ".".join(parts + ([n.module] if n.module else []))
                else:
                    full = n.module or ""
                for a in n.names:
                    cand = (full + "." + a.name).strip(".")
                    if cand in trees:
                        alias.setdefault(a.asname or a.name, set()).add(cand)
        for n in ast.walk(tree):
            if (
                isinstance(n, ast.Attribute)
                and isinstance(n.value, ast.Name)
                and n.value.id in alias
                and isinstance(n.ctx, ast.Load)
                and len(alias[n.value.id]) == 1
            ):
                t = next(iter(alias[n.value.id]))
                if n.attr not in tops[t] and n.attr not in dir(object) and not n.attr.startswith("__"):
                    problems.add((f, n.lineno, f"{n.value.id}.{n.attr} is not defined in {t}"))
    for p in sorted(problems):
        print(*p)
    print(f"names: {len(trees)} modules, {len(problems)} findings")
    return not problems

def check_sql():
    from wifiyar import db
    conn = db.connect(os.path.join(tempfile.mkdtemp(), "x.db"))
    db.migrate(conn)
    KW = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|WITH|REPLACE)\b")      # upper case only: English docstrings starting with "Delete ..." are not SQL
    bad = []
    n = 0
    def text_of(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value, False
        if isinstance(node, ast.JoinedStr):
            return "".join(
                str(v.value) if isinstance(v, ast.Constant) else "?" for v in node.values
            ), any(not isinstance(v, ast.Constant) for v in node.values)
        return None, False
    for f in glob.glob("wifiyar/**/*.py", recursive=True):
        for node in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
            s, dynamic = text_of(node)
            if (
                not s
                or len(s) < 15
                or not KW.match(s)
                or not re.search(r"\b(FROM|INTO|UPDATE|SET|VALUES|SELECT)\b", s)
            ):
                continue
            # computed table name / placeholder list
            if re.search(r"\b(FROM|INTO|UPDATE|JOIN)\s+\?", s) or "%s" in s:
                continue
            n += 1
            try:
                conn.execute("EXPLAIN " + s, tuple([None] * s.count("?")))
            except sqlite3.Error as e:
                msg = str(e)
                # reads the legacy v3 database
                if f.endswith("cli.py") and "no such table" in msg:
                    continue
                # named parameters (:acc ...)
                if "Incorrect number of bindings" in msg:
                    continue
                # a fragment of an f-string statement
                if "incomplete input" in msg:
                    continue
                # computed column list / filter: not checkable statically
                if dynamic:
                    continue
                bad.append((f, node.lineno, msg, s[:120].replace("\n", " ")))
    for b in bad:
        print(*b, sep=" | ")
    print(f"sql: {n} statements, {len(bad)} problems")
    return not bad

if __name__ == "__main__":
    a = check_names()
    b = check_sql()
    sys.exit(0 if a and b else 1)
