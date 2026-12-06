"""The launcher updating itself from this project's GitHub releases.

A copy downloaded as a zip is updated in place: the release's source zip is unpacked into a work folder, its
version is checked, and the launcher's files are replaced one by one with a backup of every file it changes,
so a failure puts everything back. What describes this PC (local/, .venv/) is never touched.

A git clone is never changed: its owner updates it with `git pull`, and the launcher only says so.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from . import APP_REPO, __version__, installer, sources, versions

# Never replaced, removed or backed up: they belong to this PC, not to the release.
KEEP_TOP = {"local", ".venv", ".git"}
# Old files the release no longer has are removed only here: the app's own code. A file anywhere else may be
# the user's (notes, pictures), so it stays.
OWNED_DIRS = ("f4msetup/", "tests/")
KEEP_BACKUPS = 3


class UpdateError(Exception):
    pass


@dataclass(frozen=True)
class AppUpdate:
    version: str
    tag: str
    notes: str
    page: str
    published: str
    download: sources.GithubAsset


def check(current: str = __version__, repo: str = APP_REPO) -> Optional[AppUpdate]:
    """The newest release when it's newer than `current`, else None. Raises SourceError."""
    rel = sources.fetch_github_latest(repo)
    if not rel.version or versions.compare(rel.version, current) <= 0:
        return None
    # GitHub builds a zip of every tagged commit; it carries no checksum, but comes over HTTPS from GitHub,
    # each file in it has a CRC, and its version is checked before anything is replaced.
    src = sources.GithubAsset(f"{repo.split('/')[1]}-{rel.version}.zip",
                              f"https://github.com/{repo}/archive/refs/tags/{rel.tag}.zip", 0, None)
    return AppUpdate(rel.version, rel.tag, rel.notes, rel.page, rel.published, src)


def is_git_checkout(app_dir: Path) -> bool:
    return (Path(app_dir) / ".git").exists()


def _release_root(folder: Path) -> Path:
    """The folder in the unpacked zip that holds f4m.py (GitHub wraps everything in '<repo>-<version>/')."""
    for cand in [folder] + sorted(p for p in folder.iterdir() if p.is_dir()):
        if (cand / "f4m.py").is_file() and (cand / "f4msetup" / "__init__.py").is_file():
            return cand
    raise UpdateError("The download isn't a release of this launcher (no f4m.py and f4msetup/ in it).")


def version_in(app_dir: Path) -> str:
    text = (Path(app_dir) / "f4msetup" / "__init__.py").read_text(encoding="utf-8", errors="replace")
    m = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', text, re.M)
    if not m:
        raise UpdateError("The launcher's version can't be read from f4msetup/__init__.py.")
    return m.group(1)


def _files(root: Path) -> dict[str, Path]:
    """Relative posix path -> file, leaving out what belongs to this PC and Python's caches."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        if rel_dir == ".":
            dirnames[:] = [d for d in dirnames if d not in KEEP_TOP]
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for n in filenames:
            if n.endswith((".pyc", ".f4m-new")):
                continue
            rel = n if rel_dir == "." else f"{rel_dir}/{n}"
            out[rel] = Path(dirpath) / n
    return out


def _same(a: Path, b: Path) -> bool:
    return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()


def apply(archive: Path, app_dir: Path, expected_version: str, backups_dir: Path, work_dir: Path,
          say: Callable[[str], None] = lambda s: None) -> dict:
    """Replaces the launcher in `app_dir` with the release in `archive`. Returns a summary
    {"from", "to", "replaced", "added", "removed", "backup"}. Raises UpdateError; on failure nothing changed."""
    app_dir = Path(app_dir)
    if is_git_checkout(app_dir):
        raise UpdateError("This launcher is a git clone: update it with git pull.")
    old_version = version_in(app_dir)
    if work_dir.exists():
        shutil.rmtree(work_dir)
    try:
        try:
            unpacked = installer.extract(Path(archive), work_dir)
        except installer.InstallError as e:
            raise UpdateError(str(e))
        root = _release_root(unpacked)
        new_version = version_in(root)
        if versions.compare(new_version, expected_version) != 0:
            raise UpdateError(f"The download says it's version {new_version}, not {expected_version}. Nothing changed.")

        new, old = _files(root), _files(app_dir)
        replaced = [r for r in sorted(new) if r in old and not _same(new[r], old[r])]
        added = [r for r in sorted(new) if r not in old]
        removed = [r for r in sorted(old) if r not in new and r.startswith(OWNED_DIRS) and r.endswith(".py")]
        def n_files(n: int) -> str:
            return f"{n} file{'s' if n != 1 else ''}"
        say(f"Launcher {old_version} → {new_version}: {n_files(len(replaced))} changed, {len(added)} new, "
            f"{len(removed)} removed.")

        stamp = time.strftime("%Y-%m-%d_%H%M%S")
        backup = Path(backups_dir) / f"{stamp}_launcher_{old_version}_to_{new_version}"
        n = 1
        while backup.exists():
            n += 1
            backup = backup.with_name(f"{stamp}-{n}_launcher_{old_version}_to_{new_version}")
        for rel in replaced + removed:
            dest = backup / "files" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old[rel], dest)
        manifest = {"from": old_version, "to": new_version, "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "replaced": replaced, "added": added, "removed": removed}
        backup.mkdir(parents=True, exist_ok=True)
        (backup / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

        done: list[str] = []
        try:
            for rel in replaced + added:
                target = app_dir / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_name(target.name + ".f4m-new")
                shutil.copy2(new[rel], tmp)
                if not _same(tmp, new[rel]):
                    raise OSError(f"{rel} didn't copy correctly")
                os.replace(tmp, target)
                done.append(rel)
            for rel in removed:
                (app_dir / rel).unlink()
                done.append(rel)
        except OSError as e:
            _roll_back(app_dir, backup, done, added)
            raise UpdateError(f"The update stopped ({e}). The launcher's files were put back as they were.")

        _prune(Path(backups_dir))
        return {**manifest, "backup": backup}
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def _roll_back(app_dir: Path, backup: Path, done: list, added: list) -> None:
    for rel in done:
        target = app_dir / rel
        saved = backup / "files" / rel
        try:
            if saved.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(saved, target)
            elif rel in added:
                target.unlink(missing_ok=True)
        except OSError:
            pass
    for tmp in app_dir.rglob("*.f4m-new"):
        try:
            tmp.unlink()
        except OSError:
            pass
    shutil.rmtree(backup, ignore_errors=True)


def _prune(backups_dir: Path, keep: int = KEEP_BACKUPS) -> None:
    mine = sorted((p for p in backups_dir.glob("*_launcher_*") if (p / "manifest.json").exists()),
                  key=lambda p: p.name, reverse=True)
    for old in mine[keep:]:
        shutil.rmtree(old, ignore_errors=True)


def _needs_packages(app_dir: Path) -> bool:
    req = Path(app_dir) / "requirements.txt"
    try:
        return any(line.strip() and not line.strip().startswith("#") for line in req.read_text().splitlines())
    except OSError:
        return False


def restart_command(app_dir: Path) -> tuple[list, int]:
    """How to start the updated launcher's window: (command, creation flags).

    When the new version lists packages, it starts through the launch script, which sets up .venv first (in a
    console of its own, so progress and errors can be seen). Otherwise straight from this Python.
    """
    app_dir = Path(app_dir)
    if sys.platform == "win32":
        if _needs_packages(app_dir) and (app_dir / "launch.bat").exists():
            return ["cmd", "/c", str(app_dir / "launch.bat")], 0x00000010          # CREATE_NEW_CONSOLE
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        exe = str(pythonw) if pythonw.exists() else sys.executable
        return [exe, str(app_dir / "launcher.pyw")], 0
    if _needs_packages(app_dir) and (app_dir / "launch.sh").exists():
        return ["sh", str(app_dir / "launch.sh")], 0
    return [sys.executable, str(app_dir / "f4m.py")], 0


def restart(app_dir: Path) -> None:
    cmd, flags = restart_command(app_dir)
    subprocess.Popen(cmd, cwd=str(app_dir), close_fds=True, creationflags=flags)
