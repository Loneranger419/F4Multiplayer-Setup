"""Health checks for the game and its settings (the 'Game settings' and 'Verify' parts of docs/setup.md),
and the fixes the app can apply itself. Every fix backs up the file it changes first.
"""

from __future__ import annotations

import os
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .mods import GameInfo
from .sources import sha256_of
from .steam import IS_WINDOWS, GameDirs, find_ci, resolve_ci, steam_state

UFO4P_PLUGIN = "unofficial fallout 4 patch.esp"
DLC_FILES = ("DLCRobot.esm", "DLCworkshop01.esm", "DLCCoast.esm", "DLCworkshop02.esm", "DLCworkshop03.esm",
             "DLCNukaWorld.esm")


@dataclass
class Check:
    id: str
    title: str
    state: str                      # "ok" | "info" | "warn" | "bad"
    detail: str = ""
    fix: Optional[str] = None       # id for apply_fix
    fix_label: str = "Fix"
    blocks_play: bool = False       # the game won't start right until this is solved


# ---------------------------------------------------------------------------------------------------------
# INI files (Bethesda's are plain [Section] / key=value; edit lines in place, keep everything else as it is)


def _read_text(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc), ("utf-8" if enc == "utf-8-sig" and not raw.startswith(b"\xef\xbb\xbf") else enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1"), "latin-1"


def ini_get(path: Path, section: str, key: str) -> Optional[str]:
    try:
        text, _ = _read_text(path)
    except OSError:
        return None
    current = None
    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"^\[(.+)\]$", s)
        if m:
            current = m.group(1).strip().lower()
        elif current == section.lower() and "=" in s and not s.startswith(";"):
            k, v = s.split("=", 1)
            if k.strip().lower() == key.lower():
                return v.strip()
    return None


def ini_set(path: Path, section: str, values: dict) -> None:
    """Sets keys in a section, adding the section or keys when missing. Line endings and encoding are kept."""
    if path.exists():
        text, enc = _read_text(path)
    else:
        text, enc = "", "utf-8"
    newline = "\r\n" if "\r\n" in text or not text else "\n"
    lines = text.splitlines()
    todo = dict(values)
    start = end = None
    for i, line in enumerate(lines):
        m = re.match(r"^\s*\[(.+)\]\s*$", line)
        if m:
            if start is not None:
                end = i
                break
            if m.group(1).strip().lower() == section.lower():
                start = i
    if start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(f"[{section}]")
        start, end = len(lines) - 1, len(lines)
    elif end is None:
        end = len(lines)
    for i in range(start + 1, end):
        s = lines[i].strip()
        if "=" in s and not s.startswith(";"):
            k = s.split("=", 1)[0].strip()
            for want in list(todo):
                if k.lower() == want.lower():
                    lines[i] = f"{k}={todo.pop(want)}"
    insert = end
    while insert > start + 1 and not lines[insert - 1].strip():
        insert -= 1
    for k, v in todo.items():
        lines.insert(insert, f"{k}={v}")
        insert += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((newline.join(lines) + newline).encode(enc))


def backup_file(path: Path, backups_root: Path) -> Optional[Path]:
    if not path.exists():
        return None
    folder = Path(backups_root) / "config"
    folder.mkdir(parents=True, exist_ok=True)
    stamp, n = time.strftime("%Y-%m-%d_%H%M%S"), 1
    dest = folder / f"{stamp}_{path.name}"
    while dest.exists():                            # two fixes to one file within a second
        n += 1
        dest = folder / f"{stamp}-{n}_{path.name}"
    shutil.copy2(path, dest)
    return dest


# ---------------------------------------------------------------------------------------------------------
# the launcher swap: Steam's Play button (and invites) start F4SE instead of the vanilla launcher


def _looks_like_f4se_loader(path: Path) -> bool:
    try:
        data = path.read_bytes() if path.stat().st_size < 3_000_000 else b""
    except OSError:
        return False
    return b"f4se" in data.lower() or "f4se".encode("utf-16-le") in data


def swap_state(game_dir: Path) -> str:
    """'active' | 'stale' (an older F4SE loader is in place) | 'undone' (Steam put the original back) |
    'off' (never set up) | 'none' (no F4SE)"""
    loader = find_ci(game_dir, "f4se_loader.exe")
    launcher = find_ci(game_dir, "Fallout4Launcher.exe")
    original = find_ci(game_dir, "Fallout4Launcher.original.exe")
    if not loader:
        return "none"
    if launcher and launcher.stat().st_size == loader.stat().st_size and sha256_of(launcher) == sha256_of(loader):
        return "active"
    if launcher and _looks_like_f4se_loader(launcher):
        return "stale"
    return "undone" if original else "off"


def do_swap(game_dir: Path) -> str:
    game_dir = Path(game_dir)
    loader = find_ci(game_dir, "f4se_loader.exe")
    if not loader:
        raise OSError("f4se_loader.exe isn't in the game folder; install F4SE first.")
    launcher = find_ci(game_dir, "Fallout4Launcher.exe") or game_dir / "Fallout4Launcher.exe"
    original = find_ci(game_dir, "Fallout4Launcher.original.exe") or game_dir / "Fallout4Launcher.original.exe"
    if launcher.exists() and not _looks_like_f4se_loader(launcher):
        os.replace(launcher, original)              # keep the real launcher (replaces an older kept copy)
    shutil.copy2(loader, launcher)
    return "Steam's Play button now starts the game with F4SE."


def undo_swap(game_dir: Path) -> str:
    game_dir = Path(game_dir)
    original = find_ci(game_dir, "Fallout4Launcher.original.exe")
    if not original:
        raise OSError("Fallout4Launcher.original.exe isn't there; verify the game files in Steam to get the launcher back.")
    os.replace(original, game_dir / "Fallout4Launcher.exe")
    return "The original Fallout 4 launcher is back."


# ---------------------------------------------------------------------------------------------------------
# checks


def _plugins_enabled(path: Path) -> Optional[bool]:
    try:
        text, _ = _read_text(path)
    except OSError:
        return None
    return any(line.strip().lower() == "*" + UFO4P_PLUGIN for line in text.splitlines())


def run_checks(game: GameInfo, dirs: GameDirs) -> list[Check]:
    out: list[Check] = []
    data = resolve_ci(game.dir, "Data")
    plugins = resolve_ci(game.dir, "Data/F4SE/Plugins")
    v = game.version or "?"

    st = steam_state(game.dir)
    if not st.found:
        out.append(Check("steam", "Steam update state unknown", "info", "Steam's record for the game wasn't found."))
    elif st.update_pending:
        out.append(Check("steam", "Steam has a game update pending", "warn",
                         "Let Steam finish, then check here again: F4SE plugins can stop working after a game update."))
    else:
        out.append(Check("steam", "Game is up to date in Steam", "ok", f"Fallout 4 {v}"))

    loader = find_ci(game.dir, "f4se_loader.exe")
    dll = find_ci(game.dir, game.expand("f4se_{gamever_underscored}.dll"))
    if not loader:
        out.append(Check("f4se", "F4SE isn't installed", "bad", "Install it from the mod list below.", blocks_play=True))
    elif not dll:
        out.append(Check("f4se", f"F4SE doesn't match game version {v}", "bad",
                         "The game was updated. Get the F4SE build for this version.", blocks_play=True))
    else:
        out.append(Check("f4se", "F4SE matches the game version", "ok"))

    if find_ci(plugins, game.expand("version-{gamever-dashed}-0.bin")):
        out.append(Check("addrlib", "Address Library covers this game version", "ok"))
    else:
        out.append(Check("addrlib", f"Address Library has no file for game version {v}", "bad",
                         "F4SE plugins won't load. Update Address Library.", blocks_play=True))

    missing = [d for d in DLC_FILES if not find_ci(data, d)]
    if missing:
        out.append(Check("dlc", f"{len(missing)} of 6 DLC missing", "warn",
                         "The Unofficial Patch needs all six DLC: " + ", ".join(m[:-4] for m in missing)))
    else:
        out.append(Check("dlc", "All six DLC installed", "ok"))

    swap = swap_state(game.dir)
    if swap == "active":
        out.append(Check("swap", "Steam's Play button starts F4SE", "ok", "Launcher swap in place."))
    elif swap == "stale":
        out.append(Check("swap", "Launcher swap uses an older F4SE loader", "warn",
                         "F4SE was updated since the swap.", "swap", "Refresh"))
    elif swap == "undone":
        out.append(Check("swap", "Steam put the original launcher back", "warn",
                         "A Steam update or file check undid the launcher swap, so Steam's Play button and "
                         "invites start the game without mods.", "swap", "Redo swap"))
    elif swap == "off":
        need = not IS_WINDOWS
        out.append(Check("swap", "Steam's Play button starts the game without mods", "bad" if need else "info",
                         ("On Linux the game has to start through Steam, so this is required. " if need else
                          "Optional: make Steam's Play button and invites start F4SE. ")
                         + "Replaces Fallout4Launcher.exe with a copy of the F4SE loader; the original is kept.",
                         "swap", "Set up", blocks_play=need))

    if find_ci(data, UFO4P_PLUGIN):
        enabled = _plugins_enabled(dirs.plugins_txt)
        if enabled:
            out.append(Check("plugins", "Unofficial Patch is enabled", "ok"))
        else:
            out.append(Check("plugins", "Unofficial Patch isn't enabled", "bad",
                             f"Plugins.txt {'has no' if enabled is False else 'is missing; it needs an'} enabled line for it.",
                             "plugins", "Enable"))
        if (ini_get(dirs.prefs_ini, "Launcher", "bEnableFileSelection") or "") == "1":
            out.append(Check("fileselection", "Plugin loading is on", "ok"))
        else:
            out.append(Check("fileselection", "Plugin loading is off", "bad",
                             "Fallout4Prefs.ini needs bEnableFileSelection=1 under [Launcher].", "fileselection"))

    if not dirs.prefs_ini.exists():
        out.append(Check("inis", "The game hasn't written its settings yet", "warn",
                         "Start the game once from Steam (to the main menu, then quit), then check here again."))
    else:
        full, borderless = (ini_get(dirs.prefs_ini, "Display", k) for k in ("bFull Screen", "bBorderless"))
        if full == "0" and borderless == "1":
            out.append(Check("display", "Borderless windowed", "ok"))
        else:
            out.append(Check("display", "Not in borderless windowed mode", "bad" if full == "1" else "warn",
                             "Exclusive fullscreen hangs on a black screen at startup with this mod set.",
                             "display", "Set borderless"))
        if (ini_get(dirs.custom_ini, "Archive", "bInvalidateOlderFiles") or "") == "1":
            out.append(Check("archive", "Loose files override archives", "ok"))
        else:
            out.append(Check("archive", "Loose files don't override archives", "warn",
                             "Fallout4Custom.ini needs bInvalidateOlderFiles=1 under [Archive].", "archive"))

    crash = latest_crash(dirs)
    if crash:
        age = time.time() - crash.stat().st_mtime
        when = time.strftime("%d %b %H:%M", time.localtime(crash.stat().st_mtime))
        out.append(Check("crash", f"Last crash log: {when}", "warn" if age < 86400 else "info",
                         f"{crash.name} in the F4SE logs folder (More → Open logs folder)."))
    return out


def latest_crash(dirs: GameDirs) -> Optional[Path]:
    try:
        logs = [p for p in dirs.f4se_logs.iterdir() if re.match(r"^crash-.*\.log$", p.name, re.I)]
    except OSError:
        return None
    return max(logs, key=lambda p: p.stat().st_mtime) if logs else None


def apply_fix(fix: str, game: GameInfo, dirs: GameDirs, backups_root: Path) -> str:
    """Applies one fix and says what it did. Raises OSError (with a readable message) if it can't."""
    if fix == "swap":
        return do_swap(game.dir)
    if fix == "plugins":
        path = dirs.plugins_txt
        backup_file(path, backups_root)
        if path.exists():
            text, enc = _read_text(path)
        else:
            text, enc = ("# This file is used by Fallout 4 to keep track of your downloaded content.\r\n"
                         "# Please do not modify this file.\r\n"), "utf-8"
        newline = "\r\n" if "\r\n" in text else "\n"
        lines = [l for l in text.splitlines() if l.strip().lstrip("*").lower() != UFO4P_PLUGIN]
        lines.append("*" + UFO4P_PLUGIN)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((newline.join(lines) + newline).encode(enc))
        return "The Unofficial Patch is enabled in Plugins.txt."
    edits = {
        "fileselection": (dirs.prefs_ini, "Launcher", {"bEnableFileSelection": "1"}, "Plugin loading is on."),
        "display": (dirs.prefs_ini, "Display", {"bFull Screen": "0", "bBorderless": "1"},
                    "Display set to borderless windowed."),
        "archive": (dirs.custom_ini, "Archive", {"bInvalidateOlderFiles": "1", "sResourceDataDirsFinal": ""},
                    "Loose files now override archives."),
    }
    if fix not in edits:
        raise OSError(f"Unknown fix: {fix}")
    path, section, values, message = edits[fix]
    backup_file(path, backups_root)
    try:
        ini_set(path, section, values)
    except PermissionError:
        raise OSError(f"{path.name} is read-only. Clear its read-only box in its Properties and try again.")
    return message
