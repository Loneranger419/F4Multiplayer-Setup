"""Builds throwaway game folders and archives for the tests. Nothing here touches a real game."""

from __future__ import annotations

import os
import struct
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from f4msetup import steam  # noqa: E402
from f4msetup.mods import game_info  # noqa: E402

GAME_VERSION = (1, 11, 240, 0)


def make_pe(path: Path, version=None, timestamp: int = 1_700_000_000, extra: bytes = b"") -> Path:
    """A file that looks enough like a Windows executable: link time, and a version resource if given."""
    head = bytearray(0x80)
    head[:2] = b"MZ"
    struct.pack_into("<I", head, 0x3C, 0x80)
    data = bytes(head) + b"PE\0\0" + struct.pack("<HHI", 0x8664, 1, timestamp) + b"\0" * 64
    if version:
        ms, ls = (version[0] << 16) | version[1], (version[2] << 16) | version[3]
        data += "VS_VERSION_INFO".encode("utf-16-le") + b"\0\0\0\0" + struct.pack("<IIII", 0xFEEF04BD, 0x10000, ms, ls)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data + extra)
    return path


def write(path: Path, content="x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return path


def make_zip(path: Path, files: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        for name, content in files.items():
            z.writestr(name, content if isinstance(content, bytes) else content.encode("utf-8"))
    return path


def pe_bytes(tmp: Path, version=None, timestamp: int = 1_700_000_000, extra: bytes = b"") -> bytes:
    p = make_pe(tmp / "_pe.tmp", version, timestamp, extra)
    data = p.read_bytes()
    p.unlink()
    return data


class FakeGame:
    """<tmp>/Lib/steamapps/common/Fallout 4 with a full, healthy setup, and the game's settings folders."""

    def __init__(self, tmp: Path, modded: bool = True):
        self.tmp = Path(tmp)
        self.lib = self.tmp / "Lib"
        self.dir = self.lib / "steamapps" / "common" / "Fallout 4"
        self.data = self.dir / "Data"
        self.plugins = self.data / "F4SE" / "Plugins"
        make_pe(self.dir / "Fallout4.exe", GAME_VERSION)
        write(self.dir / "Fallout4Launcher.exe", b"vanilla launcher " * 200000)       # big, like the real one
        write(self.lib / "steamapps" / "appmanifest_377160.acf",
              '"AppState"\n{\n\t"appid"\t\t"377160"\n\t"StateFlags"\t\t"4"\n\t"installdir"\t\t"Fallout 4"\n'
              '\t"buildid"\t\t"100"\n\t"TargetBuildID"\t\t"100"\n}\n')
        for dlc in ("DLCRobot", "DLCworkshop01", "DLCCoast", "DLCworkshop02", "DLCworkshop03", "DLCNukaWorld"):
            write(self.data / f"{dlc}.esm")
        self.my_games = self.tmp / "Documents" / "My Games" / "Fallout4"
        self.local = self.tmp / "AppData" / "Local" / "Fallout4"
        self.dirs = steam.GameDirs(self.my_games, self.local)
        if modded:
            self.install_all()

    def install_all(self):
        make_pe(self.dir / "f4se_loader.exe", (0, 0, 7, 9), extra=b"f4se_loader")
        make_pe(self.dir / "f4se_1_11_240.dll", (0, 0, 7, 9))
        write(self.plugins / "version-1-11-240-0.bin")
        write(self.plugins / "version-1-10-163-0.bin")
        make_pe(self.plugins / "F4Multiplayer.dll", (0, 29, 0, 0))
        write(self.plugins / "F4Multiplayer.ini", "bHost = true\n")
        make_pe(self.plugins / "Addictol.dll", (1, 8, 0, 0))
        write(self.plugins / "Addictol.toml", "user = 1\n")
        make_pe(self.plugins / "AddictolCrashLogger.dll", (1, 8, 0, 0))
        write(self.plugins / "Fallout4.pdb", "pdb")
        make_pe(self.plugins / "HighFPSPhysicsFix.dll", (0, 8, 23, 0))
        write(self.plugins / "HighFPSPhysicsFix.ini", "mine = 1\n")
        make_pe(self.plugins / "mcm.dll", None, timestamp=1788291797)                 # built 2026-09-01 19:43 UTC
        esp = write(self.data / "unofficial fallout 4 patch.esp",
                    b"TES4....Unofficial Fallout 4 Patch - PC Version\0Version: 2.2.2\0Requires ...")
        os.utime(esp, (1787086846, 1787086846))                                       # built 2026-08-18 21:00 UTC
        write(self.my_games / "Fallout4Prefs.ini",
              "[Display]\r\nbBorderless=1\r\nbFull Screen=0\r\niSize W=2560\r\n[Launcher]\r\nbEnableFileSelection=1\r\n")
        write(self.my_games / "Fallout4Custom.ini", "[Archive]\r\nbInvalidateOlderFiles=1\r\nsResourceDataDirsFinal=\r\n")
        write(self.local / "Plugins.txt", "# This file is used by Fallout 4\r\n*unofficial fallout 4 patch.esp\r\n")

    @property
    def info(self):
        return game_info(self.dir)


# Upload dates as Nexus really has them (December 2026), for the date-matching tests.
UFO4P_FILES = (("2.2.1a", "ARCHIVED", 1779927834), ("2.2.2", "ARCHIVED", 1787085723), ("2.2.2a", "MAIN", 1787087829))
MCM_FILES = (("1.11.221", "OLD_VERSION", 1780909090), ("1.11.240", "MAIN", 1788292925))
