"""The launcher updating itself, against a throwaway copy of an installed launcher. No network."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import make_zip, write

from f4msetup import cli, core, selfupdate, settings as settingsmod
from f4msetup.sources import GithubRelease, SourceError


def init_py(version: str) -> str:
    return f'"""F4Multiplayer-Setup."""\n\n__version__ = "{version}"\nSETTINGS_SCHEMA = 2\n'


def snapshot(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        self.app = self.t / "F4Multiplayer-Setup"                     # a launcher unpacked from a 2.0.0 zip
        for rel, text in {"f4m.py": "old entry", "launcher.pyw": "window", "README.md": "old readme",
                          "launch.bat": "@echo off\r\nold\r\n", "f4msetup/__init__.py": init_py("2.0.0"),
                          "f4msetup/core.py": "old core", "f4msetup/gone.py": "removed in 2.1.0",
                          "tests/test_gone.py": "old test", "docs/my-notes.md": "the user's own notes",
                          "docs/old-guide.md": "a doc 2.1.0 dropped", "local/settings.json": '{"gameDir": "x"}',
                          "local/backups/keep.txt": "backup", ".venv/pyvenv.cfg": "venv"}.items():
            write(self.app / rel, text)
        self.backups = self.t / "local-backups"
        self.work = self.t / "work"

    def tearDown(self):
        self.tmp.cleanup()

    def release(self, version="2.1.0", files=None, top="F4Multiplayer-Setup-2.1.0/") -> Path:
        files = files if files is not None else {
            "f4m.py": "new entry", "launcher.pyw": "window", "README.md": "new readme",
            "launch.bat": "@echo off\r\nnew\r\n", "f4msetup/__init__.py": init_py(version),
            "f4msetup/core.py": "new core", "f4msetup/selfupdate.py": "brand new module",
            "local/settings.json": "a release must never overwrite this", ".venv/pyvenv.cfg": "nor this"}
        return make_zip(self.t / "dl" / f"release-{version}.zip", {top + k: v for k, v in files.items()})


class Check(unittest.TestCase):
    def rel(self, version):
        return GithubRelease("Loneranger419/F4Multiplayer-Setup", f"v{version}", version, "Notes", "page", "2026-12-06")

    def test_only_a_newer_release_counts(self):
        with mock.patch.object(selfupdate.sources, "fetch_github_latest", return_value=self.rel("2.2.0")):
            u = selfupdate.check("2.1.0")
            self.assertEqual((u.version, u.tag), ("2.2.0", "v2.2.0"))
            self.assertEqual(u.download.url,
                             "https://github.com/Loneranger419/F4Multiplayer-Setup/archive/refs/tags/v2.2.0.zip")
            self.assertIsNone(selfupdate.check("2.2.0"))
            self.assertIsNone(selfupdate.check("2.3.0"))                # a local build ahead of the release

    def test_a_failed_check_doesnt_fail_the_mod_check(self):
        with mock.patch.object(core.sources, "fetch_nexus", return_value={1: []}), \
             mock.patch.object(core.sources, "fetch_github_latest", side_effect=SourceError("GitHub: offline")):
            r = core.fetch_remote()
        self.assertTrue(r.ok)
        self.assertIsNone(r.app_update)
        self.assertIn("offline", r.app_error)


class Apply(Base):
    def test_update_in_place(self):
        before = snapshot(self.app)
        said = []
        result = selfupdate.apply(self.release(), self.app, "2.1.0", self.backups, self.work, said.append)
        now = snapshot(self.app)
        self.assertEqual(selfupdate.version_in(self.app), "2.1.0")
        self.assertEqual(now["f4m.py"], b"new entry")
        self.assertEqual(now["f4msetup/selfupdate.py"], b"brand new module")
        self.assertEqual(now["launch.bat"], b"@echo off\r\nnew\r\n")             # bytes as released
        self.assertNotIn("f4msetup/gone.py", now)                               # old code goes
        self.assertNotIn("tests/test_gone.py", now)
        for kept in ("docs/my-notes.md", "docs/old-guide.md", "local/settings.json", "local/backups/keep.txt",
                     ".venv/pyvenv.cfg"):
            self.assertEqual(now[kept], before[kept], kept)                     # anything else stays as it was
        self.assertEqual((result["from"], result["to"]), ("2.0.0", "2.1.0"))
        self.assertEqual(result["added"], ["f4msetup/selfupdate.py"])
        self.assertEqual(result["removed"], ["f4msetup/gone.py", "tests/test_gone.py"])
        self.assertNotIn("launcher.pyw", result["replaced"])                     # unchanged files aren't touched
        manifest = json.loads((result["backup"] / "manifest.json").read_text())
        self.assertEqual(manifest["to"], "2.1.0")
        self.assertEqual((result["backup"] / "files" / "f4m.py").read_bytes(), b"old entry")
        self.assertEqual((result["backup"] / "files" / "f4msetup/gone.py").read_bytes(), b"removed in 2.1.0")
        self.assertFalse(self.work.exists())
        self.assertFalse(list(self.app.rglob("*.f4m-new")))
        self.assertTrue(said)

    def test_a_zip_without_a_wrapper_folder(self):
        selfupdate.apply(self.release(top=""), self.app, "2.1.0", self.backups, self.work)
        self.assertEqual(selfupdate.version_in(self.app), "2.1.0")

    def test_refusals_change_nothing(self):
        before = snapshot(self.app)
        cases = {
            "says it's version 2.0.5": (self.release("2.0.5"), "2.1.0"),
            "isn't a release of this launcher": (make_zip(self.t / "other.zip", {"x/readme.txt": "hi"}), "2.1.0"),
            "unsafe path": (make_zip(self.t / "evil.zip", {"../evil.py": "x"}), "2.1.0"),
        }
        for what, (archive, expected) in cases.items():
            with self.subTest(what):
                with self.assertRaises(selfupdate.UpdateError):
                    selfupdate.apply(archive, self.app, expected, self.backups, self.work)
                self.assertEqual(snapshot(self.app), before)
                self.assertFalse(self.work.exists())
        self.assertFalse((self.t / "evil.py").exists())

    def test_a_git_clone_is_never_changed(self):
        (self.app / ".git").mkdir()
        before = snapshot(self.app)
        with self.assertRaises(selfupdate.UpdateError) as e:
            selfupdate.apply(self.release(), self.app, "2.1.0", self.backups, self.work)
        self.assertIn("git pull", str(e.exception))
        self.assertEqual(snapshot(self.app), before)

    def test_failure_puts_everything_back(self):
        before = snapshot(self.app)
        real, calls = os.replace, []

        def flaky(src, dst):
            calls.append(dst)
            if len(calls) == 3:
                raise PermissionError("file in use")
            return real(src, dst)
        with mock.patch.object(selfupdate.os, "replace", flaky):
            with self.assertRaises(selfupdate.UpdateError) as e:
                selfupdate.apply(self.release(), self.app, "2.1.0", self.backups, self.work)
        self.assertIn("put back", str(e.exception))
        self.assertEqual(snapshot(self.app), before)
        self.assertFalse(list(self.backups.glob("*")))

    def test_only_the_newest_backups_are_kept(self):
        for i in range(selfupdate.KEEP_BACKUPS + 2):
            v = f"2.1.{i}"
            with mock.patch.object(selfupdate.time, "strftime", return_value=f"2026-12-06_00000{i}"):
                selfupdate.apply(self.release(v), self.app, v, self.backups, self.work)
        kept = sorted(p.name for p in self.backups.iterdir())
        self.assertEqual(len(kept), selfupdate.KEEP_BACKUPS)
        self.assertTrue(kept[-1].endswith(f"_to_2.1.{selfupdate.KEEP_BACKUPS + 1}"))


class Restart(Base):
    def test_restart_command(self):
        cmd, _ = selfupdate.restart_command(self.app)
        self.assertEqual(Path(cmd[-1]).name, "launcher.pyw" if sys.platform == "win32" else "f4m.py")
        write(self.app / "requirements.txt", "# nothing yet\n")
        self.assertEqual(selfupdate.restart_command(self.app)[0], cmd)
        write(self.app / "requirements.txt", "# a package now\nsomething==1.0\n")
        write(self.app / "launch.sh", "#!/bin/sh\n")
        cmd, _ = selfupdate.restart_command(self.app)                       # through the script that sets up .venv
        self.assertIn(Path(cmd[-1]).name, ("launch.bat", "launch.sh"))


class Flow(Base):
    def update(self, version="2.1.0"):
        return selfupdate.AppUpdate(version, f"v{version}", "Notes", "page", "2026-12-06",
                                    selfupdate.sources.GithubAsset(f"F4Multiplayer-Setup-{version}.zip",
                                                                   "https://github.com/x.zip", 0, None))

    def patches(self, archive):
        def fake_download(asset, dest_dir, progress=None):
            dest_dir.mkdir(parents=True, exist_ok=True)
            target = dest_dir / asset.name
            target.write_bytes(archive.read_bytes())
            return target
        return [mock.patch.object(settingsmod, "REPO_ROOT", self.app),
                mock.patch.object(core, "BACKUPS_DIR", self.app / "local" / "backups"),
                mock.patch.object(core, "TMP_DIR", self.app / "local" / "tmp"),
                mock.patch.object(core, "DOWNLOADS_CACHE", self.app / "local" / "downloads"),
                mock.patch.object(core, "LOG_FILE", self.app / "local" / "launcher.log"),
                mock.patch.object(core.sources, "download", fake_download)]

    def run_with(self, archive, fn):
        ps = self.patches(archive)
        for p in ps:
            p.start()
        try:
            return fn()
        finally:
            for p in ps:
                p.stop()

    def test_core_update_launcher(self):
        msg = self.run_with(self.release(), lambda: core.update_launcher(self.update()))
        self.assertIn("from 2.0.0 to 2.1.0", msg)
        self.assertEqual(selfupdate.version_in(self.app), "2.1.0")
        self.assertTrue(list((self.app / "local" / "backups" / "launcher").glob("*_launcher_2.0.0_to_2.1.0")))
        self.assertEqual(list((self.app / "local" / "downloads").iterdir()), [])   # download removed
        self.assertIn("Launcher updated", (self.app / "local" / "launcher.log").read_text())

    def test_core_refuses_a_git_clone(self):
        (self.app / ".git").mkdir()
        with self.assertRaises(core.ActionError):
            self.run_with(self.release(), lambda: core.update_launcher(self.update()))

    def test_terminal_mode(self):
        with mock.patch.object(cli.selfupdate, "check", return_value=None):
            self.assertEqual(cli.cmd_self_update(True), cli.EXIT_OK)
        with mock.patch.object(cli.selfupdate, "check", side_effect=SourceError("offline")):
            self.assertEqual(cli.cmd_self_update(True), cli.EXIT_FAILED)
        with mock.patch.object(cli.selfupdate, "check", return_value=self.update()):
            with mock.patch("builtins.input", return_value="n"):
                self.assertEqual(self.run_with(self.release(), lambda: cli.cmd_self_update(False)), cli.EXIT_ATTENTION)
            self.assertEqual(selfupdate.version_in(self.app), "2.0.0")
            self.assertEqual(self.run_with(self.release(), lambda: cli.cmd_self_update(True)), cli.EXIT_OK)
            self.assertEqual(selfupdate.version_in(self.app), "2.1.0")


if __name__ == "__main__":
    unittest.main()
