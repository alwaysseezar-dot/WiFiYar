"""SQLite access layer: connections, nested write transactions (BEGIN IMMEDIATE plus savepoints) and
migration bookkeeping."""
import functools, glob, hashlib, os, sqlite3
from contextlib import contextmanager
from . import util

MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "migrations")

def _read(path):
    """Read a text file as UTF-8."""
    with open(path, encoding="utf-8") as fh:
        return fh.read()

class Conn(sqlite3.Connection):
    depth = 0


def register_functions(conn):
    """Register deterministic SQLite functions referenced by application schema indexes."""
    conn.create_function(
        "wifiyar_norm_phone",
        1,
        lambda value: util.norm_phone(value if isinstance(value, str) else ""),
        deterministic=True
    )
    return conn


def connect(path, readonly=False, ensure_wal=True):
    """Open SQLite with row objects, foreign keys, optional WAL setup, a 20 s timeout and FULL sync."""
    if path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    c = sqlite3.connect(path, factory=Conn, timeout=20, isolation_level=None)
    c.row_factory = sqlite3.Row
    try:
        register_functions(c)
        c.execute("PRAGMA foreign_keys=ON")
        if ensure_wal and path != ":memory:":
            # WAL persists in the database file. App startup enables it once; request connections can skip
            # this setup because the factory connection has already initialized the database.
            c.execute("PRAGMA journal_mode=WAL")
        # sqlite3.connect(timeout=20) already configures the 20 s busy timeout.
        # FULL is connection-local and protects acknowledged money/ledger writes after power loss.
        c.execute("PRAGMA synchronous=FULL")
        return c
    except BaseException:
        c.close()
        raise

@contextmanager
def tx(conn):
    """Write transaction (BEGIN IMMEDIATE); nested calls use savepoints."""
    if conn.depth == 0:
        conn.execute("BEGIN IMMEDIATE")
        conn.depth = 1
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        else:
            conn.execute("COMMIT")
        finally:
            conn.depth = 0
    else:
        name = f"sp{conn.depth}"
        conn.depth += 1
        conn.execute(f"SAVEPOINT {name}")
        try:
            yield conn
        except BaseException:
            conn.execute(f"ROLLBACK TO {name}")
            conn.execute(f"RELEASE {name}")
            raise
        else:
            conn.execute(f"RELEASE {name}")
        finally:
            conn.depth -= 1

def atomic(fn):
    """Run the whole function in one write transaction. Money that is taken at the counter must check the open shift and
    write its rows under the same lock: otherwise a shift closed in between leaves the money in no shift at all."""
    @functools.wraps(fn)
    def run(conn, *args, **kwargs):
        """Open the transaction, then call the wrapped function with the same arguments."""
        with tx(conn):
            return fn(conn, *args, **kwargs)
    return run

def _files(extra_dir=None):
    """Migration files (built-in plus any in `extra_dir`) sorted by file name."""
    fs = sorted(glob.glob(os.path.join(MIGRATIONS_DIR, "*.sql")))
    if extra_dir:
        fs += sorted(glob.glob(os.path.join(extra_dir, "*.sql")))
    return sorted(fs, key=lambda p: os.path.basename(p))

def schema_version(conn):
    """Highest applied migration number; 0 when the migrations table does not exist yet."""
    try:
        return conn.execute("SELECT COALESCE(MAX(version),0) v FROM schema_migrations").fetchone()["v"]
    except sqlite3.OperationalError:
        return 0

def latest_version(extra_dir=None):
    """Highest migration number among the migration files."""
    return max([int(os.path.basename(f).split("_")[0]) for f in _files(extra_dir)] or [0])

def migrate(conn, extra_dir=None, before_apply=None):
    """Apply pending migrations in order, each atomically. Applied files are checksum-locked."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, name TEXT NOT NULL, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)"
    )
    applied = {r["version"]: r for r in conn.execute("SELECT * FROM schema_migrations")}
    pending = []
    for f in _files(extra_dir):
        base = os.path.basename(f)
        ver = int(base.split("_")[0])
        sql = open(f, encoding="utf-8").read() if False else _read(f)
        chk = hashlib.sha256(sql.encode()).hexdigest()
        if ver in applied:
            if applied[ver]["checksum"] != chk:
                raise RuntimeError(f"Migration {base} was modified after being applied")
        else:
            pending.append((ver, base, sql, chk))
    if pending and applied and before_apply:
        before_apply()
    done = []
    for ver, base, sql, chk in pending:
        # A table rebuild that changes a parent table's CHECK constraint must temporarily
        # disable FK enforcement. The migration opts in with this marker on its first line.
        fk_off = bool(
            sql.splitlines() and sql.splitlines()[0].strip() == "-- WIFIYAR:REQUIRES_FOREIGN_KEYS_OFF"
        )
        fk_before = int(conn.execute("PRAGMA foreign_keys").fetchone()[0]) if fk_off else None
        # Older installations may already contain unrelated orphaned rows (for example
        # from imports performed with FK checks disabled). Reject only violations added
        # by this migration, not pre-existing findings that the staff-table rebuild cannot fix.
        fk_violations_before = (
            {tuple(row) for row in conn.execute("PRAGMA foreign_key_check").fetchall()}
            if fk_off else set()
        )
        if fk_off:
            if conn.in_transaction:
                raise RuntimeError(
                    f"Migration {base} requires a clean connection before disabling foreign keys"
                )
            conn.execute("PRAGMA foreign_keys=OFF")
        try:
            conn.executescript("BEGIN IMMEDIATE;\n" + sql + "\n")
            conn.execute(
                "INSERT INTO schema_migrations(version,name,checksum,applied_at) VALUES(?,?,?,?)",
                (ver, base, chk, util.iso())
            )
            if fk_off:
                violations = {
                    tuple(row) for row in conn.execute("PRAGMA foreign_key_check").fetchall()
                }
                introduced = sorted(violations - fk_violations_before)
                if introduced:
                    raise RuntimeError(
                        f"Migration {base} would introduce {len(introduced)} foreign-key violation(s): "
                        f"{introduced[:5]}"
                    )
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            if fk_off:
                conn.execute(f"PRAGMA foreign_keys={fk_before}")
        done.append(base)
    return done
