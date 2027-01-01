"""A1: the release zip never carries the development secret key, databases, .env files or caches, and building it
never touches the project folder (an existing installation keeps its data/.dev_secret_key)."""
import importlib.util, os, shutil, stat, tempfile, unittest, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "make_release_tool", os.path.join(ROOT, "tools", "make_release.py")
)
mr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mr)

TREE = {
    "wifiyar/__init__.py": '__version__ = "alpha-test"\n',
    "wifiyar/mod.py": "x = 1\n",
    "wifiyar/__pycache__/mod.cpython-312.pyc": "bin",
    "docs/a.md": "doc\n",
    "tests/t.py": "t = 1\n",
    "deploy/install-server.sh": "#!/bin/sh\n",
    "data/.dev_secret_key": "SECRET",
    "data/wifiyar.db": "db",
    "data/backups/b.db": "db",
    ".env": "SECRET_KEY=x",
    "deploy/.env.example": "SECRET_KEY=\n",
    "venv/lib/x.py": "v",
    ".coverage.host.1": "c",
    "notes.log": "log",
    "archives/old-alpha-build.zip": "legacy archive",
}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "proj")
        for rel, text in TREE.items():
            p = os.path.join(self.root, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestBuild(Base):
    def test_only_the_project_files_are_packed_under_one_top_folder(self):
        out = os.path.join(self.tmp, "r.zip")
        files, skipped = mr.build(self.root, out)
        names = sorted(zipfile.ZipFile(out).namelist())
        self.assertEqual(
            names,
            sorted(
                [
                    "proj/wifiyar/__init__.py",
                    "proj/wifiyar/mod.py",
                    "proj/docs/a.md",
                    "proj/tests/t.py",
                    "proj/deploy/install-server.sh",
                    "proj/deploy/.env.example",
                ]
            )
        )
        self.assertIn("data/", skipped)
        self.assertIn(".env", skipped)
        self.assertIn("archives/old-alpha-build.zip", skipped)

    def test_the_project_folder_is_left_exactly_as_it_was(self):
        before = sorted(os.path.join(b, n) for b, _, ns in os.walk(self.root) for n in ns)
        mr.build(self.root, os.path.join(self.tmp, "r.zip"))
        after = sorted(os.path.join(b, n) for b, _, ns in os.walk(self.root) for n in ns)
        self.assertEqual(before, after)
        with open(os.path.join(self.root, "data", ".dev_secret_key")) as f:
            self.assertEqual(f.read(), "SECRET")

    def test_the_zip_is_not_packed_into_itself_when_written_inside_the_folder(self):
        out = os.path.join(self.root, "inside.zip")
        mr.build(self.root, out)
        self.assertFalse(any(n.endswith("inside.zip") for n in zipfile.ZipFile(out).namelist()))

    def test_the_version_is_read_from_the_package(self):
        self.assertEqual(mr.version_of(self.root), "alpha-test")
        self.assertEqual(mr.version_of(self.tmp), "unknown")


class TestVerify(Base):
    def test_a_clean_zip_passes_and_a_zip_with_the_dev_key_is_caught(self):
        good = os.path.join(self.tmp, "good.zip")
        mr.build(self.root, good)
        self.assertEqual(mr.verify(good), [])
        bad = os.path.join(self.tmp, "bad.zip")
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("proj/wifiyar/mod.py", "x")
            z.writestr("proj/data/.dev_secret_key", "SECRET")
            z.writestr("proj/.env", "K=1")
            z.writestr("proj/wifiyar/__pycache__/m.pyc", "b")
            z.writestr("proj/old-alpha-build.zip", "nested archive")
        self.assertEqual(
            sorted(mr.verify(bad)), ["proj/.env", "proj/data/.dev_secret_key", "proj/old-alpha-build.zip", "proj/wifiyar/__pycache__/m.pyc"]
        )

    def test_secret_bearing_names_are_forbidden_and_the_template_is_not(self):
        # regression: .env.*, *.pem, *.key, *.p12 (and *.pfx) used to slip into the zip;
        # .env.example stays shippable
        for p in (".env", ".env.local", "deploy/.env.production", "certs/server.pem",
                  "keys/app.key", "backup.p12", "bundle.pfx", "CERT.PEM", "svc.KEY",
                  ".ENV", ".DEV_SECRET_KEY", "proj/DATA/x.txt", "proj/.GIT/config", "proj/VENV/lib/x.py"):
            self.assertTrue(mr.forbidden(p), p)
        self.assertFalse(mr.forbidden(".env.example"))
        self.assertFalse(mr.forbidden("deploy/.env.example"))
        self.assertFalse(mr.forbidden("wifiyar/mod.py"))

    def test_symlinked_source_files_are_not_followed_into_a_release(self):
        secret = os.path.join(self.tmp, "outside.key")
        with open(secret, "w", encoding="utf-8") as fh:
            fh.write("private key material")
        link = os.path.join(self.root, "docs", "innocent.txt")
        try:
            os.symlink(secret, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation is unavailable on this platform")
        out = os.path.join(self.tmp, "symlink.zip")
        mr.build(self.root, out)
        names = zipfile.ZipFile(out).namelist()
        self.assertNotIn("proj/docs/innocent.txt", names)
        self.assertEqual(mr.verify(out), [])

    def test_sensitive_environment_directories_are_not_packaged_or_accepted(self):
        hidden = os.path.join(self.root, ".env.production")
        os.makedirs(hidden)
        with open(os.path.join(hidden, "settings.txt"), "w", encoding="utf-8") as fh:
            fh.write("private settings")
        out = os.path.join(self.tmp, "hidden-env.zip")
        _files, skipped = mr.build(self.root, out)
        names = zipfile.ZipFile(out).namelist()
        self.assertNotIn("proj/.env.production/settings.txt", names)
        self.assertIn(".env.production/", skipped)

        crafted = os.path.join(self.tmp, "crafted-hidden-env.zip")
        with zipfile.ZipFile(crafted, "w") as archive:
            archive.writestr("proj/.env.production/", "")
            archive.writestr("proj/.env.production/settings.txt", "private settings")
        self.assertEqual(
            set(mr.verify(crafted)),
            {"proj/.env.production/", "proj/.env.production/settings.txt"},
        )
    def test_verifier_rejects_a_symlink_entry_even_with_a_harmless_name(self):
        out = os.path.join(self.tmp, "symlink-entry.zip")
        info = zipfile.ZipInfo("proj/docs/innocent.txt")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(out, "w") as archive:
            archive.writestr(info, "../../outside.key")
        self.assertEqual(mr.verify(out), ["proj/docs/innocent.txt"])

    def test_verifier_rejects_traversal_absolute_special_and_case_collision_entries(self):
        out = os.path.join(self.tmp, "unsafe-entries.zip")
        info = zipfile.ZipInfo("proj/FIFO")
        info.create_system = 3
        info.external_attr = (stat.S_IFIFO | 0o600) << 16
        with zipfile.ZipFile(out, "w") as archive:
            archive.writestr("../outside.txt", "outside")
            archive.writestr("../outside-dir/", "")
            archive.writestr("/absolute/path.txt", "absolute")
            archive.writestr("C:/drive/path.txt", "drive")
            archive.writestr("proj/Case.txt", "one")
            archive.writestr("proj/case.TXT", "two")
            archive.writestr(info, "")
        bad = mr.verify(out)
        self.assertEqual(
            set(bad),
            {"../outside.txt", "../outside-dir/", "/absolute/path.txt", "C:/drive/path.txt",
             "proj/case.TXT", "proj/FIFO"},
        )

    def test_the_real_project_builds_clean_and_keeps_the_files_an_install_needs(self):
        out = os.path.join(self.tmp, "real.zip")
        mr.build(ROOT, out)
        names = zipfile.ZipFile(out).namelist()
        top = os.path.basename(ROOT)
        self.assertEqual(mr.verify(out), [])
        for need in (
            "wifiyar/__init__.py", "requirements.txt", "deploy/install-server.sh", "docs/CODE_MAP_FA.md"
        ):
            self.assertIn(f"{top}/{need}", names)
        self.assertFalse([n for n in names if ".dev_secret_key" in n])


if __name__ == "__main__":
    unittest.main()
