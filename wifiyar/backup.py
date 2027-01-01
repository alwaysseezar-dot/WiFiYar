"""Online SQLite backups (consistent while the app runs), integrity-verified restore with safety copy, retention."""
import glob, hashlib, json, logging, os, shlex, shutil, sqlite3, subprocess
from datetime import datetime, timezone
from . import util, db

log = logging.getLogger("wifiyar.backup")


def _progress(progress):
    """Run a non-fatal backup progress callback."""
    if progress:
        try:
            progress()
        except Exception:
            log.exception("backup progress callback failed")


class BackupError(Exception):
    pass

def _sha(path):
    """SHA-256 of a file, read in 1 MiB chunks."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()

def _audit_snapshot(path):
    """Read audit chain boundaries from the exact SQLite backup snapshot, not the live DB."""
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    try:
        n = c.execute("SELECT COUNT(*) n FROM audit_log").fetchone()["n"]
        first = c.execute("SELECT id,prev_hash,row_hash FROM audit_log ORDER BY id LIMIT 1").fetchone()
        last = c.execute("SELECT id,prev_hash,row_hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
        return {
            "row_count": int(n),
            "first_id": first["id"] if first else None,
            "last_id": last["id"] if last else None,
            "first_prev_hash": first["prev_hash"] if first else "0" * 64,
            "first_hash": first["row_hash"] if first else None,
            "last_prev_hash": last["prev_hash"] if last else None,
            "head_hash": last["row_hash"] if last else "0" * 64
        }
    finally:
        c.close()


def _write_manifest(final, info):
    """Atomically publish a private JSON sidecar after its contents are durable."""
    temporary = final + ".json.part"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(temporary, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(info, stream, ensure_ascii=False, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "posix":
            os.chmod(temporary, 0o600)
        os.replace(temporary, final + ".json")
        if os.name == "posix":
            directory_fd = os.open(
                os.path.dirname(final) or ".",
                os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
            )
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
    except BaseException:
        if fd is not None:
            os.close(fd)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def create(cfg, kind="manual", conn=None, progress=None):
    """Make a backup of the database in BACKUP_DIR, named with the UTC time and the kind; an existing file
    is never overwritten."""
    os.makedirs(cfg.BACKUP_DIR, mode=0o700, exist_ok=True)
    if os.name == "posix":
        os.chmod(cfg.BACKUP_DIR, 0o700)
    stamp = util.now().strftime("%Y%m%dT%H%M%SZ")
    name = f"wifiyar-{stamp}-{kind}.db"
    final = os.path.join(cfg.BACKUP_DIR, name)
    n = 1
    while any(
        os.path.exists(path)
        for path in (final, final + ".json", final + ".part", final + ".json.part")
    ):
        final = os.path.join(cfg.BACKUP_DIR, f"wifiyar-{stamp}-{kind}-{n}.db")
        n += 1
    tmp = final + ".part"
    src = sqlite3.connect(cfg.DB_PATH)
    dst = sqlite3.connect(tmp)
    # SQLite online backup API: consistent snapshot, no downtime. Page batches
    # keep the worker watchdog fresh without weakening the snapshot guarantees.
    _progress(progress)
    try:
        src.backup(
            dst,
            pages=128,
            progress=lambda status, remaining, total: _progress(progress),
            sleep=0.1,
        )
    finally:
        dst.close()
        src.close()
    ok, msg = verify(tmp, progress=progress)
    _progress(progress)
    if not ok:
        os.remove(tmp)
        raise BackupError("backup failed verification: " + msg)
    os.chmod(tmp, 0o600)
    os.replace(tmp, final)
    info = {
        "filename": os.path.basename(final),
        "backup_id": os.path.basename(final),
        "size": os.path.getsize(final),
        "sha256": _sha(final),
        "kind": kind,
        "created_at": util.iso(),
        "schema_version": _version(final),
        "audit_snapshot": _audit_snapshot(final)
    }
    _write_manifest(final, info)
    if conn is not None:
        conn.execute(
            "INSERT INTO backups(filename,size,sha256,kind,created_at) VALUES(?,?,?,?,?)",
            (info["filename"], info["size"], info["sha256"], kind, info["created_at"])
        )
    prune(cfg)
    info["offsite"] = offsite(cfg, final, conn)
    return info

def offsite(cfg, path, conn=None):
    """Copy the fresh backup somewhere that survives this disk dying. Returns 'none'|'ok'|'failed: ...'. Never raises (the local backup already succeeded)."""
    if not (cfg.BACKUP_COPY_DIR or cfg.BACKUP_COPY_CMD):
        return "none"
    res = "ok"
    try:
        if cfg.BACKUP_COPY_DIR:
            os.makedirs(cfg.BACKUP_COPY_DIR, exist_ok=True)
            for f in (path, path + ".json"):
                shutil.copy2(f, cfg.BACKUP_COPY_DIR)
        if cfg.BACKUP_COPY_CMD:
            args = shlex.split(cfg.BACKUP_COPY_CMD)
            if not any("{file}" in arg for arg in args):
                raise RuntimeError(
                    "BACKUP_COPY_CMD must contain {file} so the database and JSON anchor are both copied"
                )
            for source in (path, path + ".json"):
                command = [arg.replace("{file}", source) for arg in args]
                r = subprocess.run(command, capture_output=True, timeout=600)
                if r.returncode != 0:
                    raise RuntimeError(
                        f"command exit {r.returncode}: {r.stderr.decode(errors='replace')[:150]}"
                    )
    except Exception as e:
        res = f"failed: {str(e)[:200]}"
    if conn is not None:
        from . import health
        health.set_state(
            conn, "backup_offsite", "ok" if res == "ok" else "degraded", {"last": util.iso(), "result": res}
        )
    return res

def _version(path):
    """Highest migration version stored in a backup file; 0 when it cannot be read."""
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return c.execute("SELECT COALESCE(MAX(version),0) FROM schema_migrations").fetchone()[0]
    except sqlite3.Error:
        return 0
    finally:
        c.close()

def verify(path, progress=None):
    """Open a backup read-only and run integrity/foreign-key checks; optionally report SQLite VM progress."""
    try:
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        if progress:
            c.set_progress_handler(lambda: (_progress(progress), 0)[1], 100000)
        try:
            db.register_functions(c)
            r = c.execute("PRAGMA integrity_check").fetchone()[0]
            if r != "ok":
                return False, r
            fk = c.execute("PRAGMA foreign_key_check").fetchall()
            if fk:
                return False, f"{len(fk)} foreign key violations"
            c.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()
            return True, "ok"
        finally:
            c.close()
    except sqlite3.Error as e:
        return False, str(e)

def last_backup_at(cfg):
    """When the newest backup was made (UTC), or None when there is none yet. The manifest's own `created_at` is what counts; the file's modification time is only
    the fallback (it moves when a backup is copied from another machine, and it follows the machine's clock)."""
    times = []
    for f in glob.glob(os.path.join(cfg.BACKUP_DIR, "wifiyar-*.db")):
        t = None
        try:
            with open(f + ".json", encoding="utf-8") as fh:
                t = util.parse(json.load(fh)["created_at"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        if t is None:
            try:
                t = datetime.fromtimestamp(os.path.getmtime(f), tz=timezone.utc)
            except OSError:
                continue
        times.append(t)
    return max(times) if times else None

def first_start_marker(cfg):
    """The moment the worker first ran on this data directory, kept in a small file so a restart does not start the backup interval again."""
    path = os.path.join(cfg.BACKUP_DIR, ".worker_first_start")
    try:
        with open(path, encoding="utf-8") as fh:
            return util.parse(fh.read().strip())
    except (OSError, ValueError):
        pass
    try:
        os.makedirs(cfg.BACKUP_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(util.iso())
    except OSError:
        pass
    return util.now()

def prune(cfg):
    """Delete the oldest backups (and their .json) beyond BACKUP_KEEP; a value of 0 or less keeps
    everything."""
    files = sorted(glob.glob(os.path.join(cfg.BACKUP_DIR, "wifiyar-*.db")))
    for f in files[:-cfg.BACKUP_KEEP] if cfg.BACKUP_KEEP > 0 else []:
        for x in (f, f + ".json"):
            try:
                os.remove(x)
            except OSError:
                pass

def list_backups(cfg):
    """Backups newest first, from their .json descriptions (just name and size when that is missing)."""
    out = []
    for f in sorted(glob.glob(os.path.join(cfg.BACKUP_DIR, "wifiyar-*.db")), reverse=True):
        try:
            with open(f + ".json") as fh:
                out.append(json.load(fh))
        except (OSError, ValueError):
            out.append({"filename": os.path.basename(f), "size": os.path.getsize(f)})
    return out

def restore(cfg, path, extra_migrations=None):
    """Replace the live DB with a verified backup. STOP the web app and worker first. Takes a safety copy of the current DB."""
    if not os.path.exists(path):
        raise BackupError("backup file not found")
    manifest = path + ".json"
    if os.path.exists(manifest):
        with open(manifest) as f:
            want = json.load(f).get("sha256")
        if want != _sha(path):
            raise BackupError("checksum mismatch: backup file is corrupted or modified")
    ok, msg = verify(path)
    if not ok:
        raise BackupError("backup is not a healthy database: " + msg)
    if _version(path) > db.latest_version(extra_migrations):
        raise BackupError("backup is from a NEWER version of the software; upgrade first")
    safety = None
    if os.path.exists(cfg.DB_PATH):
        safety = create(cfg, kind="pre-restore")["filename"]
    tmp = cfg.DB_PATH + ".restore"
    shutil.copyfile(path, tmp)
    for ext in ("-wal", "-shm"):
        try:
            os.remove(cfg.DB_PATH + ext)
        except OSError:
            pass
    os.replace(tmp, cfg.DB_PATH)
    c = db.connect(cfg.DB_PATH)
    # older backups are upgraded to the current schema
    try:
        applied = db.migrate(c, extra_dir=extra_migrations)
    finally:
        c.close()
    return {"restored_from": os.path.basename(path), "safety_backup": safety, "migrations_applied": applied}
