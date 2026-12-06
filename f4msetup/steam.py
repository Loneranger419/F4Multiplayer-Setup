"""Finding Steam, the Fallout 4 folder, and the folders the game keeps its settings and saves in.

Windows: the usual Documents / AppData folders. Linux (Proton): the same folders inside the game's Proton prefix.
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from . import FO4_APPID

IS_WINDOWS = sys.platform == "win32"


def is_game_dir(path) -> bool:
    return bool(path) and find_ci(Path(path), "Fallout4.exe") is not None


def find_ci(folder: Path, name: str) -> Optional[Path]:
    """The entry called `name` in `folder`, ignoring case, spelled the way it is on disk.

    Linux file systems are case-sensitive, and on Windows the name on disk is the one to show and reuse.
    """
    try:
        low, loose = name.lower(), None
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name == name:
                    return Path(entry.path)
                if loose is None and entry.name.lower() == low:
                    loose = Path(entry.path)
        return loose
    except OSError:
        return None


def resolve_ci(base: Path, relative: str) -> Path:
    """`base/relative`, reusing existing folders and files whatever their case ('f4se/plugins' -> 'F4SE/Plugins')."""
    cur = base
    for part in [p for p in re.split(r"[\\/]+", relative) if p]:
        cur = find_ci(cur, part) or (cur / part)
    return cur


# ---------------------------------------------------------------------------------------------------------
# Steam


def steam_roots() -> list[Path]:
    roots: list[Path] = []
    if IS_WINDOWS:
        try:
            import winreg
            for hive, key, value in (
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
            ):
                try:
                    with winreg.OpenKey(hive, key) as k:
                        roots.append(Path(winreg.QueryValueEx(k, value)[0]))
                except OSError:
                    pass
        except ImportError:
            pass
        roots.append(Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam")
    else:
        home = Path.home()
        roots += [
            home / ".steam/steam", home / ".steam/root", home / ".local/share/Steam",
            home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",       # Flatpak
            home / "snap/steam/common/.local/share/Steam",                      # Snap
            home / "Library/Application Support/Steam",                         # macOS
        ]
    seen, out = set(), []
    for r in roots:
        try:
            key = os.path.normcase(os.path.realpath(r))
        except OSError:
            continue
        if key not in seen and (r / "steamapps").is_dir():
            seen.add(key)
            out.append(r)
    return out


def library_folders(steam_root: Path) -> list[Path]:
    """Steam library folders listed in libraryfolders.vdf; the ones that list Fallout 4 come first."""
    vdf = steam_root / "steamapps" / "libraryfolders.vdf"
    first, rest = [], []
    try:
        text = vdf.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    matches = list(re.finditer(r'"path"\s+"([^"]+)"', text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        lib = Path(m.group(1).replace("\\\\", "\\"))
        (first if f'"{FO4_APPID}"' in text[m.start():end] else rest).append(lib)
    libs = first + rest
    if steam_root not in libs:
        libs.append(steam_root)
    return libs


def find_game() -> Optional[Path]:
    """The Fallout 4 folder, from Steam's library list. None if Steam or the game isn't found."""
    for root in steam_roots():
        for lib in library_folders(root):
            acf = lib / "steamapps" / f"appmanifest_{FO4_APPID}.acf"
            try:
                text = acf.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            m = re.search(r'"installdir"\s+"([^"]+)"', text)
            game = lib / "steamapps" / "common" / (m.group(1) if m else "Fallout 4")
            if is_game_dir(game):
                return game
    return None


@dataclass
class SteamState:
    found: bool = False
    build: Optional[str] = None
    target: Optional[str] = None
    flags: Optional[str] = None

    @property
    def update_pending(self) -> bool:
        if not self.found:
            return False
        return self.flags != "4" or bool(self.target and self.target != "0" and self.build != self.target)


def steamapps_dir(game_dir: Path) -> Path:
    return Path(game_dir).parent.parent      # <library>/steamapps/common/Fallout 4 -> <library>/steamapps


def steam_state(game_dir: Path) -> SteamState:
    acf = steamapps_dir(game_dir) / f"appmanifest_{FO4_APPID}.acf"
    try:
        text = acf.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return SteamState()

    def get(key):
        m = re.search(rf'"{key}"\s+"(\d+)"', text)
        return m.group(1) if m else None

    return SteamState(True, get("buildid"), get("TargetBuildID"), get("StateFlags"))


# ---------------------------------------------------------------------------------------------------------
# the game's own folders


def _known_folder(guid: str) -> Optional[Path]:
    """A Windows known folder (follows OneDrive and other redirections)."""
    try:
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

        g = GUID()
        ctypes.windll.ole32.CLSIDFromString(ctypes.c_wchar_p(guid), ctypes.byref(g))
        out = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) == 0:
            path = Path(out.value)
            ctypes.windll.ole32.CoTaskMemFree(out)
            return path
    except Exception:
        pass
    return None


@dataclass
class GameDirs:
    """Where the game keeps things that aren't in its install folder."""
    my_games: Path          # .../Documents/My Games/Fallout4  (INIs, Saves, F4SE logs)
    local_appdata: Path     # .../AppData/Local/Fallout4       (Plugins.txt)

    @property
    def prefs_ini(self) -> Path: return self.my_games / "Fallout4Prefs.ini"
    @property
    def custom_ini(self) -> Path: return self.my_games / "Fallout4Custom.ini"
    @property
    def saves(self) -> Path: return self.my_games / "Saves"
    @property
    def f4se_logs(self) -> Path: return self.my_games / "F4SE"
    @property
    def plugins_txt(self) -> Path: return self.local_appdata / "Plugins.txt"


def game_dirs(game_dir: Path) -> GameDirs:
    if IS_WINDOWS:
        docs = _known_folder("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}") or Path.home() / "Documents"
        local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return GameDirs(docs / "My Games" / "Fallout4", local / "Fallout4")
    # Proton: <library>/steamapps/compatdata/377160/pfx/drive_c/users/steamuser/...
    user = steamapps_dir(game_dir) / "compatdata" / FO4_APPID / "pfx" / "drive_c" / "users" / "steamuser"
    docs = next((user / d for d in ("Documents", "My Documents") if (user / d).is_dir()), user / "Documents")
    local = next((user / d for d in ("AppData/Local", "Local Settings/Application Data") if (user / d).is_dir()),
                 user / "AppData" / "Local")
    return GameDirs(docs / "My Games" / "Fallout4", local / "Fallout4")


def downloads_dir() -> Path:
    if IS_WINDOWS:
        return _known_folder("{374DE290-123F-4565-9164-39C4925E467B}") or Path.home() / "Downloads"
    try:
        import subprocess
        out = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=5).stdout.strip()
        if out and Path(out).is_dir():
            return Path(out)
    except Exception:
        pass
    return Path.home() / "Downloads"
