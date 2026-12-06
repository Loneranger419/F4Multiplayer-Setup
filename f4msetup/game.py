"""Starting the game, telling whether it's running, opening folders, backing up saves."""

from __future__ import annotations

import os
import subprocess
import sys
import time
import webbrowser
import zipfile
from pathlib import Path
from typing import Optional

from . import FO4_APPID
from .steam import IS_WINDOWS, GameDirs, find_ci

_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0
KEEP_SAVE_BACKUPS = 5


def is_running() -> bool:
    """True while Fallout4.exe (or the F4SE loader starting it) is running."""
    try:
        if IS_WINDOWS:
            out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=10,
                                 creationflags=_NO_WINDOW).stdout.lower()
            return '"fallout4.exe"' in out or '"f4se_loader.exe"' in out
        for pid in os.listdir("/proc"):
            if pid.isdigit():
                try:
                    with open(f"/proc/{pid}/cmdline", "rb") as f:
                        if b"fallout4.exe" in f.read().lower():
                            return True
                except OSError:
                    pass
    except (OSError, subprocess.SubprocessError):
        pass
    return False


def launch(game_dir: Path, swap_active: bool) -> str:
    """Starts the game with F4SE and says how. With the launcher swap in place it goes through Steam, which
    gives the Steam overlay (needed for invites); otherwise the F4SE loader is started directly."""
    if swap_active or not IS_WINDOWS:
        open_url(f"steam://rungameid/{FO4_APPID}")
        return "Started through Steam."
    loader = find_ci(Path(game_dir), "f4se_loader.exe")
    if not loader:
        raise OSError("f4se_loader.exe isn't in the game folder. Install F4SE first.")
    subprocess.Popen([str(loader)], cwd=str(game_dir), close_fds=True)
    return "Started with the F4SE loader."


def open_url(url: str) -> None:
    if IS_WINDOWS:
        os.startfile(url)                       # also handles steam:// links
    elif url.startswith("steam://"):
        subprocess.Popen(["xdg-open" if sys.platform != "darwin" else "open", url])
    else:
        webbrowser.open(url)


def open_path(path: Path) -> None:
    path = Path(path)
    if not path.exists():
        raise OSError(f"{path} doesn't exist yet.")
    if IS_WINDOWS:
        os.startfile(str(path))
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def saves_size(dirs: GameDirs) -> tuple[int, int]:
    """(number of files, total bytes) in the Saves folder."""
    n = total = 0
    try:
        for e in os.scandir(dirs.saves):
            if e.is_file():
                n += 1
                total += e.stat().st_size
    except OSError:
        pass
    return n, total


def backup_saves(dirs: GameDirs, backups_root: Path) -> Optional[Path]:
    """Zips the whole Saves folder into backups_root/saves and keeps the newest few. None if there are no saves."""
    try:
        files = [e for e in os.scandir(dirs.saves) if e.is_file()]
    except OSError:
        files = []
    if not files:
        return None
    dest_dir = Path(backups_root) / "saves"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{time.strftime('%Y-%m-%d_%H%M%S')}_Saves.zip"
    tmp = dest.with_suffix(".zip.part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for e in files:
            z.write(e.path, e.name)
    os.replace(tmp, dest)
    for old in sorted(dest_dir.glob("*_Saves.zip"), reverse=True)[KEEP_SAVE_BACKUPS:]:
        old.unlink(missing_ok=True)
    return dest
