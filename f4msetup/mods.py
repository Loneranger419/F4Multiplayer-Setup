"""The mod list (same as docs/setup.md): where each mod comes from, how to tell which version is installed,
and which files of its archive go where.

Install rules
  rules   (pattern, destination) pairs, tried in order against each file's path inside the archive
          (case-insensitive, forward slashes).
            pattern ending in "/"   everything under that archive folder
            other pattern           a wildcard match on the whole path (fnmatch)
            destination ending in "/" or empty   a folder, relative to the game folder ("" = the game folder);
                                    the file keeps its name (and, for folder patterns, its sub-path)
            other destination       the exact file path to write
          {gamever4} in a pattern becomes the game's version, e.g. 1.11.240.0.
  ignore  patterns for files that are deliberately not installed.
  A file that matches neither stops the install: nothing unknown is ever copied into the game.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from . import versions
from .settings import Settings
from .sources import NexusFile
from .steam import find_ci, resolve_ci


@dataclass(frozen=True)
class Mod:
    id: str
    name: str
    nexus_id: int
    file_re: str                         # matches the names of the mod's files on Nexus
    key_file: str                        # relative to the game folder; if it's there, the mod is installed
    version_from: str                    # "pe" | "f4se" | "addrlib" | "ufo4p" | "date"
    rules: tuple
    ignore: tuple = ()
    must_install: tuple = ()             # destinations an archive has to provide, besides key_file
    github: Optional[str] = None         # "owner/repo" when its releases can be installed directly
    asset_re: Optional[str] = None       # which release file to take
    about: str = ""


MODS: tuple = (
    Mod("f4se", "Fallout 4 Script Extender (F4SE)", 42147, r"^Fallout 4 Script Extender",
        key_file="f4se_loader.exe", version_from="f4se",
        rules=(("f4se_loader.exe", ""), ("f4se_*.dll", ""), ("Data/Scripts/", "Data/Scripts/")),
        ignore=("src/", "CustomControlMap.txt", "*.txt"),
        about="Lets the other plugins load. Has to match the game version exactly."),
    Mod("addrlib", "Address Library", 47327, r"All In One",
        key_file="Data/F4SE/Plugins/version-{gamever-dashed}-0.bin", version_from="addrlib",
        rules=(("F4SE/Plugins/*.bin", "Data/F4SE/Plugins/"), ("Data/F4SE/Plugins/*.bin", "Data/F4SE/Plugins/")),
        ignore=("*.txt",),
        about="Address tables the plugins need for each game version."),
    Mod("f4mp", "F4Multiplayer", 109812, r"^F4Multiplayer",
        key_file="Data/F4SE/Plugins/F4Multiplayer.dll", version_from="pe",
        rules=(("F4SE/", "Data/F4SE/"), ("Interface/", "Data/Interface/"), ("F4Multiplayer/", "Data/F4Multiplayer/")),
        github="Jolley71717/F4Multiplayer", asset_re=r"-nexus\.zip$",
        about="The co-op mod. Everyone in a session needs the same version."),
    Mod("ufo4p", "Unofficial Fallout 4 Patch", 4598, r"^Unofficial Fallout 4 Patch$",
        key_file="Data/unofficial fallout 4 patch.esp", version_from="ufo4p",
        rules=(("unofficial fallout 4 patch.esp", "Data/"), ("unofficial fallout 4 patch - *.ba2", "Data/"),
               ("unofficial fallout 4 patch.modgroups", "Data/")),
        ignore=("Docs/", "*.txt"),
        about="Community bug fixes. Needs all six DLC."),
    Mod("addictol", "Addictol", 84214, r"^Addictol \d",
        key_file="Data/F4SE/Plugins/Addictol.dll", version_from="pe",
        rules=(("f4se/plugins/", "Data/F4SE/Plugins/"), ("scripts/", "Data/Scripts/")),
        ignore=("build-info.txt",),
        github="Dear-Modding-FO4/Addictol", asset_re=r"^Addictol-v[\d.]+\.zip$",
        about="Engine fixes. Replaces Buffout 4."),
    Mod("crashlogger", "Addictol Crash Logger", 84214, r"^Addictol Crash Logger",
        key_file="Data/F4SE/Plugins/AddictolCrashLogger.dll", version_from="pe",
        rules=(("F4SE/Plugins/", "Data/F4SE/Plugins/"),
               ("PDBs/{gamever4}/Fallout4.pdb", "Data/F4SE/Plugins/Fallout4.pdb")),
        ignore=("PDBs/", "fomod/", "*.txt"),
        must_install=("Data/F4SE/Plugins/Fallout4.pdb",),
        about="Writes a readable log when the game crashes."),
    Mod("hfpf", "High FPS Physics Fix", 44798, r"^High FPS Physics Fix",
        key_file="Data/F4SE/Plugins/HighFPSPhysicsFix.dll", version_from="pe",
        rules=(("F4SE/Plugins/", "Data/F4SE/Plugins/"), ("Data/F4SE/Plugins/", "Data/F4SE/Plugins/")),
        ignore=("*.txt",),
        about="Keeps physics and loading right above 60 FPS."),
    Mod("mcm", "Mod Configuration Menu", 21497, r"^Mod Configuration Menu",
        key_file="Data/F4SE/Plugins/mcm.dll", version_from="date",
        rules=(("Data/", "Data/"), ("F4SE/", "Data/F4SE/"), ("Interface/", "Data/Interface/"),
               ("MCM/", "Data/MCM/"), ("Scripts/", "Data/Scripts/")),
        ignore=("*.txt", "fomod/"),
        about="In-game settings pages for mods."),
)

BY_ID = {m.id: m for m in MODS}

# Files an update never overwrites once they exist: they hold the user's own settings.
CONFIG_SUFFIXES = (".ini", ".toml")


@dataclass
class GameInfo:
    dir: Path
    version: Optional[str]               # "1.11.240"

    @property
    def version4(self) -> str:
        return f"{self.version}.0" if self.version else ""

    def expand(self, text: str) -> str:
        v = self.version or "0.0.0"
        return (text.replace("{gamever4}", f"{v}.0").replace("{gamever-dashed}", v.replace(".", "-"))
                    .replace("{gamever_underscored}", v.replace(".", "_")))


def game_info(game_dir) -> GameInfo:
    game_dir = Path(game_dir)
    exe = find_ci(game_dir, "Fallout4.exe")
    v = versions.pe_version_str(str(exe)) if exe else None
    return GameInfo(game_dir, re.sub(r"\.0$", "", v) if v else None)


@dataclass
class Installed:
    present: bool = False
    version: Optional[str] = None        # None when present but the version can't be told
    how: str = ""                        # "file" (read from it) | "date" (matched by build date) | "recorded"
    candidates: list = field(default_factory=list)   # versions the user can pick from when unknown


# ---------------------------------------------------------------------------------------------------------
# which version is installed


def key_path(mod: Mod, game: GameInfo) -> Path:
    return resolve_ci(game.dir, game.expand(mod.key_file))


def fingerprint(mod: Mod, game: GameInfo) -> dict:
    """Identifies the installed copy, so a recorded version is dropped when the file changes."""
    try:
        st = key_path(mod, game).stat()
        return {"size": st.st_size, "mtime": int(st.st_mtime)}
    except OSError:
        return {}


def record_version(settings: Settings, mod: Mod, game: GameInfo, version: str) -> None:
    settings.installed[mod.id] = {"version": version, **fingerprint(mod, game)}


def _recorded(settings: Settings, mod: Mod, game: GameInfo) -> tuple[Optional[str], bool]:
    """(version, exact): exact when the recorded fingerprint still matches the file."""
    rec = settings.installed.get(mod.id)
    if not rec:
        return None, False
    fp = fingerprint(mod, game)
    exact = bool(fp) and rec.get("size") == fp.get("size") and rec.get("mtime") == fp.get("mtime")
    return str(rec["version"]), exact


def files_for(mod: Mod, files: Optional[list]) -> list:
    return sorted((f for f in files or [] if re.search(mod.file_re, f.name)), key=lambda f: f.date)


def latest_file(mod: Mod, files: Optional[list]) -> Optional[NexusFile]:
    main = [f for f in files_for(mod, files) if f.category == "MAIN"]
    return main[-1] if main else None


def version_by_date(built: Optional[float], candidates: list, max_days: int = 90) -> Optional[str]:
    """The Nexus file a local file belongs to: the first one uploaded after the local file was built."""
    if not built:
        return None
    for f in sorted(candidates, key=lambda f: f.date):
        if f.date >= built:
            return f.version if f.date - built <= max_days * 86400 else None
    return None


def ufo4p_plugin_version(game: GameInfo) -> Optional[str]:
    """The 'Version: x.y.z' in the plugin's header. It has no hotfix letter: 2.2.2a says 2.2.2."""
    esp = key_path(BY_ID["ufo4p"], game)
    try:
        with open(esp, "rb") as f:
            head = f.read(8192).decode("latin-1")
    except OSError:
        return None
    m = re.search(r"Version:\s*([0-9][0-9A-Za-z.]*)", head)
    return m.group(1) if m else None


def detect(mod: Mod, game: GameInfo, settings: Settings, nexus_files: Optional[list] = None) -> Installed:
    """Which version of `mod` is installed. `nexus_files` (all of the mod's files) helps where the files
    themselves don't say."""
    plugins = resolve_ci(game.dir, "Data/F4SE/Plugins")

    if mod.version_from == "addrlib":
        have = []
        try:
            for p in plugins.iterdir():
                m = re.match(r"^version-([\d\-]+)\.bin$", p.name, re.I)
                if m:
                    have.append(re.sub(r"\.0$", "", m.group(1).replace("-", ".")))
        except OSError:
            pass
        if not have:
            return Installed()
        if game.version in have:
            return Installed(True, game.version, "file")
        best = have[0]
        for v in have:
            if versions.compare(v, best) > 0:
                best = v
        return Installed(True, best, "file")

    path = key_path(mod, game)
    if not path.is_file():
        return Installed()

    if mod.version_from == "pe":
        v = versions.pe_version_str(str(path))
        return Installed(True, v, "file" if v else "")

    if mod.version_from == "f4se":
        v = versions.pe_version(str(path))          # 0.7.9 is stored as 0,0,7,9
        return Installed(True, ".".join(map(str, v[1:])), "file") if v else Installed(True)

    recorded, exact = _recorded(settings, mod, game)
    candidates = files_for(mod, nexus_files)

    if mod.version_from == "ufo4p":
        in_file = ufo4p_plugin_version(game)
        if in_file:
            candidates = [f for f in candidates if versions.compare(versions.base(f.version), in_file) == 0]
            if recorded and versions.compare(versions.base(recorded), in_file) != 0:
                recorded, exact = None, False                       # the plugin changed since it was recorded
        if recorded and exact:
            return Installed(True, recorded, "recorded")
        if in_file and len(candidates) == 1:
            return Installed(True, candidates[0].version, "file")   # only one release has this version number
        built = []
        for rel in ("Data/unofficial fallout 4 patch.esp", "Data/unofficial fallout 4 patch - main.ba2",
                    "Data/unofficial fallout 4 patch - textures.ba2"):
            try:
                built.append(resolve_ci(game.dir, rel).stat().st_mtime)
            except OSError:
                pass
        v = version_by_date(max(built) if built else None, candidates)
        if v:
            return Installed(True, v, "date")
        if recorded:
            return Installed(True, recorded, "recorded")
        names = [f.version for f in candidates] or ([in_file] if in_file else [])
        return Installed(True, None, "", names[::-1])

    # "date": nothing in the files says the version; match the DLL's build time against Nexus uploads.
    if recorded and exact:
        return Installed(True, recorded, "recorded")
    v = version_by_date(versions.pe_timestamp(str(path)), candidates)
    if v:
        return Installed(True, v, "date")
    if recorded:
        return Installed(True, recorded, "recorded")
    return Installed(True, None, "", [f.version for f in candidates][::-1])
