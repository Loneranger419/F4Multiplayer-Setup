"""Installing a mod archive into the game folder: unpack it somewhere else, decide what goes where from the
mod's rules, back up what gets replaced, copy, verify. Anything unexpected stops the install before a single
file is written.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .mods import CONFIG_SUFFIXES, GameInfo, Mod
from .sources import NexusFile, sha256_of
from .steam import resolve_ci

ARCHIVE_SUFFIXES = (".zip", ".7z", ".rar")
KEEP_BACKUPS = 3            # per mod


class InstallError(Exception):
    pass


# ---------------------------------------------------------------------------------------------------------
# finding a downloaded archive


def find_download(mod: Mod, nexus_file: Optional[NexusFile], folder: Path) -> Optional[Path]:
    """The archive of `nexus_file` in the Downloads folder, once the browser has finished saving it.

    Nexus names downloads '<file name>-<mod id>-<version>-<upload time>.<ext>'; the upload time identifies the
    exact file, so two mods on the same Nexus page (Addictol and its Crash Logger) can't be mixed up.
    """
    if not nexus_file:
        return None
    pattern = re.compile(rf"-{mod.nexus_id}-.*-{nexus_file.date}(?: ?\(\d+\))?\.(zip|7z|rar)$", re.I)
    best = None
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return None
    for e in entries:
        if not e.is_file() or not pattern.search(e.name):
            continue
        st = e.stat()
        if nexus_file.size:
            if st.st_size != nexus_file.size:
                continue                            # still downloading (or a browser placeholder)
        elif st.st_size == 0 or time.time() - st.st_mtime < 3:
            continue
        if best is None or st.st_mtime > best[0]:
            best = (st.st_mtime, Path(e.path))
    return best[1] if best else None


# ---------------------------------------------------------------------------------------------------------
# unpacking


def _tools() -> list[list[str]]:
    """Command lines (archive and target folder get appended by the caller) for non-zip archives."""
    found = []
    if sys.platform == "win32":
        bsdtar = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
        if bsdtar.exists():
            found.append([str(bsdtar), "tar"])
        for exe in (shutil.which("7z"), r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe"):
            if exe and Path(exe).exists():
                found.append([exe, "7z"])
                break
    else:
        for name, kind in (("bsdtar", "tar"), ("7z", "7z"), ("7zz", "7z"), ("7za", "7z")):
            exe = shutil.which(name)
            if exe:
                found.append([exe, kind])
    return found


def extract(archive: Path, workdir: Path) -> Path:
    """Unpacks `archive` into the new, empty folder `workdir` (outside the game folder) and returns it."""
    workdir = Path(workdir)
    if workdir.exists() and any(workdir.iterdir()):
        raise InstallError(f"{workdir} isn't empty")
    workdir.mkdir(parents=True, exist_ok=True)
    root = os.path.realpath(workdir)

    if archive.suffix.lower() == ".zip":
        try:
            with zipfile.ZipFile(archive) as z:
                for info in z.infolist():
                    name = info.filename.replace("\\", "/")
                    if info.is_dir():
                        continue
                    if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in name.split("/"):
                        raise InstallError(f"{archive.name} has an unsafe path inside: {info.filename}")
                    target = Path(root, *name.split("/"))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst, 1 << 20)
        except (zipfile.BadZipFile, OSError) as e:
            raise InstallError(f"{archive.name} can't be unpacked: {e}")
    else:
        errors = []
        for exe, kind in _tools():
            cmd = [exe, "-xf", str(archive), "-C", root] if kind == "tar" else [exe, "x", "-y", f"-o{root}", str(archive)]
            flags = 0x08000000 if sys.platform == "win32" else 0          # CREATE_NO_WINDOW
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=600, creationflags=flags)
            except (OSError, subprocess.TimeoutExpired) as e:
                errors.append(f"{Path(exe).name}: {e}")
                continue
            if r.returncode == 0:
                break
            errors.append(f"{Path(exe).name}: {(r.stderr or r.stdout).strip()[:200]}")
            shutil.rmtree(root, ignore_errors=True)
            os.makedirs(root, exist_ok=True)
        else:
            hint = "Install 7-Zip (7-zip.org) and try again." if not errors else "; ".join(errors)
            raise InstallError(f"{archive.name} can't be unpacked. {hint}")

    # Nothing may point or land outside the folder.
    for dirpath, dirnames, filenames in os.walk(root):
        for n in dirnames + filenames:
            p = os.path.join(dirpath, n)
            if os.path.islink(p) or not os.path.realpath(p).startswith(root + os.sep):
                raise InstallError(f"{archive.name} contains a link or a path that leaves its folder: {n}")
    return Path(root)


# ---------------------------------------------------------------------------------------------------------
# planning


@dataclass
class Item:
    src: Path
    rel: str                    # path inside the archive
    dest: Path
    dest_rel: str               # path relative to the game folder
    action: str                 # "add" | "replace" | "same" | "keep" (the user's own settings file)


@dataclass
class Plan:
    mod: Mod
    game: GameInfo
    version: Optional[str]
    from_version: Optional[str]
    items: list = field(default_factory=list)
    ignored: list = field(default_factory=list)

    def count(self, action: str) -> int:
        return sum(1 for i in self.items if i.action == action)

    @property
    def changes(self) -> int:
        return self.count("add") + self.count("replace")

    def summary(self) -> str:
        bits = []
        for action, word in (("replace", "replaced"), ("add", "added"), ("same", "already identical"),
                             ("keep", "of your settings kept")):
            n = self.count(action)
            if n:
                bits.append(f"{n} {word}")
        return ", ".join(bits) or "nothing to do"


def _glob_to_re(pattern: str) -> re.Pattern:
    out = "".join("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c) for c in pattern)
    return re.compile(f"^{out}$")


def _match(rel: str, patterns, game: GameInfo):
    """First (pattern, dest) whose pattern matches `rel`; returns (dest, sub-path under a folder pattern)."""
    low = rel.lower()
    for entry in patterns:
        pattern, dest = entry if isinstance(entry, tuple) else (entry, None)
        pat = game.expand(pattern).lower()
        if pat.endswith("/"):
            if low.startswith(pat):
                return dest, rel[len(pat):]
        elif _glob_to_re(pat).match(low):
            return dest, None
    return None


def _try_prefix(mod: Mod, game: GameInfo, files: list, prefix: str):
    mapped, ignored, unmatched = [], [], []
    for rel in files:
        if not rel.lower().startswith(prefix.lower()):
            unmatched.append(rel)
            continue
        inner = rel[len(prefix):]
        hit = _match(inner, mod.rules, game)
        if hit:
            dest, sub = hit
            if sub is not None:
                dest_rel = dest + sub
            elif dest == "" or dest.endswith("/"):
                dest_rel = dest + inner.rsplit("/", 1)[-1]
            else:
                dest_rel = dest
            mapped.append((rel, dest_rel))
        elif _match(inner, mod.ignore, game):
            ignored.append(rel)
        else:
            unmatched.append(rel)
    return mapped, ignored, unmatched


def make_plan(mod: Mod, root: Path, game: GameInfo, version: Optional[str] = None,
              from_version: Optional[str] = None) -> Plan:
    """Decides what an unpacked archive would change. Raises InstallError if it doesn't look like `mod`."""
    root = Path(root)
    files = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
    if not files:
        raise InstallError("The archive is empty.")

    # Archives often wrap everything in one folder (f4se_0_07_09/...). Try as-is, then without the wrappers.
    prefixes, prefix = [""], ""
    while True:
        rest = [f[len(prefix):] for f in files]
        tops = {f.split("/", 1)[0] for f in rest}
        if len(tops) != 1 or any("/" not in f for f in rest):
            break
        prefix += tops.pop() + "/"
        prefixes.append(prefix)

    want = [game.expand(mod.key_file).lower()] + [d.lower() for d in mod.must_install]
    best = None
    for prefix in prefixes:
        mapped, ignored, unmatched = _try_prefix(mod, game, files, prefix)
        missing = [w for w in want if w not in {d.lower() for _, d in mapped}]
        if not unmatched and not missing:
            best = (mapped, ignored)
            break
        if best is None or len(unmatched) + len(missing) < len(best[2]) + len(best[3]):
            best = (mapped, ignored, unmatched, missing)
    if len(best) == 4:
        _, _, unmatched, missing = best
        why = []
        if missing:
            why.append("it doesn't contain " + ", ".join(missing))
        if unmatched:
            shown = ", ".join(unmatched[:6]) + (f" and {len(unmatched) - 6} more" if len(unmatched) > 6 else "")
            why.append("it has files this app doesn't know where to put: " + shown)
        raise InstallError(f"This archive doesn't look like {mod.name}: " + "; ".join(why) + ". Nothing was installed.")

    mapped, ignored = best
    plan = Plan(mod, game, version, from_version, ignored=ignored)
    game_root = os.path.realpath(game.dir)
    for rel, dest_rel in mapped:
        if ".." in dest_rel.split("/"):
            raise InstallError(f"Unsafe destination: {dest_rel}")
        src = root / rel
        dest = resolve_ci(game.dir, dest_rel)
        if not os.path.realpath(dest).startswith(game_root + os.sep):
            raise InstallError(f"Destination outside the game folder: {dest_rel}")
        if dest.is_file():
            same = dest.stat().st_size == src.stat().st_size and sha256_of(dest) == sha256_of(src)
            action = "same" if same else "keep" if dest.suffix.lower() in CONFIG_SUFFIXES else "replace"
        else:
            action = "add"
        plan.items.append(Item(src, rel, dest, dest.relative_to(game.dir).as_posix(), action))
    return plan


# ---------------------------------------------------------------------------------------------------------
# applying, with a backup that can undo it


def _stamp() -> str:
    return time.strftime("%Y-%m-%d_%H%M%S")


def apply_plan(plan: Plan, backups_root: Path) -> Optional[Path]:
    """Copies the files in. Replaced files go to a new folder under backups_root first; returns that folder
    (None if nothing changed). On any failure everything is put back and InstallError is raised."""
    todo = [i for i in plan.items if i.action in ("add", "replace")]
    if not todo:
        return None
    label = re.sub(r"[^\w.\-]+", "-", f"{plan.mod.id}_{plan.from_version or 'none'}_to_{plan.version or 'unknown'}")
    backup = Path(backups_root) / f"{_stamp()}_{label}"
    manifest = {"mod": plan.mod.id, "name": plan.mod.name, "from": plan.from_version, "to": plan.version,
                "time": time.strftime("%Y-%m-%dT%H:%M:%S"), "gameDir": str(plan.game.dir),
                "replaced": [], "added": []}
    done = []
    try:
        (backup / "files").mkdir(parents=True)
        for item in todo:
            if item.action == "replace":
                saved = backup / "files" / item.dest_rel
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item.dest, saved)
                manifest["replaced"].append(item.dest_rel)
            else:
                manifest["added"].append(item.dest_rel)
        (backup / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        for item in todo:
            item.dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = item.dest.with_name(item.dest.name + ".f4m-new")
            shutil.copy2(item.src, tmp)
            if sha256_of(tmp) != sha256_of(item.src):
                tmp.unlink(missing_ok=True)
                raise InstallError(f"{item.dest_rel}: the copy doesn't match the original")
            done.append(item)
            os.replace(tmp, item.dest)
    except (OSError, InstallError) as e:
        for item in todo:
            try:
                item.dest.with_name(item.dest.name + ".f4m-new").unlink(missing_ok=True)
            except OSError:
                pass
        for item in done:                       # put everything back
            try:
                if item.action == "replace":
                    shutil.copy2(backup / "files" / item.dest_rel, item.dest)
                elif item.dest.exists():
                    item.dest.unlink()
            except OSError:
                pass
        shutil.rmtree(backup, ignore_errors=True)
        reason = e if isinstance(e, InstallError) else f"{type(e).__name__}: {e}"
        raise InstallError(f"Installing {plan.mod.name} failed and was undone: {reason}")
    prune_backups(backups_root, plan.mod.id)
    return backup


def list_backups(backups_root: Path) -> list[dict]:
    """Install backups, newest first: each manifest plus its folder under 'path'."""
    out = []
    try:
        folders = sorted((p for p in Path(backups_root).iterdir() if (p / "manifest.json").is_file()), reverse=True)
    except OSError:
        return out
    for p in folders:
        try:
            m = json.loads((p / "manifest.json").read_text(encoding="utf-8"))
            m["path"] = p
            out.append(m)
        except (OSError, ValueError):
            pass
    return out


def prune_backups(backups_root: Path, mod_id: str, keep: int = KEEP_BACKUPS) -> None:
    mine = [b for b in list_backups(backups_root) if b.get("mod") == mod_id]
    for b in mine[keep:]:
        shutil.rmtree(b["path"], ignore_errors=True)


def restore(backup: dict, game_dir: Path) -> str:
    """Undoes one install: puts the replaced files back and removes the ones it added."""
    if os.path.normcase(os.path.realpath(backup.get("gameDir", ""))) != os.path.normcase(os.path.realpath(game_dir)):
        raise InstallError("That backup belongs to another game folder.")
    files = Path(backup["path"]) / "files"
    try:
        for rel in backup.get("replaced", []):
            shutil.copy2(files / rel, resolve_ci(Path(game_dir), rel))
        for rel in backup.get("added", []):
            p = resolve_ci(Path(game_dir), rel)
            if p.is_file():
                p.unlink()
    except OSError as e:
        raise InstallError(f"Couldn't restore {backup.get('name')}: {e}")
    shutil.rmtree(backup["path"], ignore_errors=True)
    return f"{backup.get('name')} is back at {backup.get('from') or 'its earlier state'}."
