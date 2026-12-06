"""The whole picture in one object (game, mods, health checks), and the actions on it. The window and the
terminal mode both sit on top of this module and contain no logic of their own.
"""

from __future__ import annotations

import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from . import (checks, game as gamemod, installer, mods as modlist, selfupdate, settings as settingsmod, sources,
               steam, versions)
from .mods import GameInfo, Installed, Mod

BACKUPS_DIR = settingsmod.LOCAL_DIR / "backups"
TMP_DIR = settingsmod.LOCAL_DIR / "tmp"
DOWNLOADS_CACHE = settingsmod.LOCAL_DIR / "downloads"
LOG_FILE = settingsmod.LOCAL_DIR / "launcher.log"


@dataclass
class ModStatus:
    mod: Mod
    installed: Installed
    latest: Optional[str] = None
    latest_date: Optional[int] = None            # Unix time of the newest file on Nexus
    nexus_file: Optional[sources.NexusFile] = None
    release: Optional[sources.GithubRelease] = None
    asset: Optional[sources.GithubAsset] = None  # set when the newest version can be installed straight from GitHub
    archive: Optional[Path] = None               # the newest file, found in the Downloads folder
    state: str = "unchecked"                     # ok | update | missing | unknown | newer | unchecked

    @property
    def needs_action(self) -> bool:
        return self.state in ("update", "missing", "unknown")

    @property
    def can_install(self) -> bool:
        return self.state in ("update", "missing") and (self.asset is not None or self.archive is not None)


@dataclass
class Remote:
    nexus: dict = field(default_factory=dict)        # nexus id -> [NexusFile]
    releases: dict = field(default_factory=dict)     # "owner/repo" -> GithubRelease
    errors: list = field(default_factory=list)
    at: float = 0.0
    app_update: Optional[selfupdate.AppUpdate] = None   # a newer release of this launcher
    app_error: str = ""                                 # its check failed (doesn't count against the mod check)

    @property
    def ok(self) -> bool:
        return bool(self.nexus)


@dataclass
class Status:
    game: GameInfo
    dirs: steam.GameDirs
    mods: list
    checks: list
    remote: Optional[Remote] = None
    settings_changed: bool = False               # a detected version was recorded; the caller may save

    @property
    def updates(self) -> list:
        return [m for m in self.mods if m.state in ("update", "missing")]

    @property
    def blockers(self) -> list:
        return [c for c in self.checks if c.blocks_play]

    @property
    def problems(self) -> list:
        return [c for c in self.checks if c.state in ("bad", "warn")]

    def by_id(self, mod_id: str) -> ModStatus:
        return next(m for m in self.mods if m.mod.id == mod_id)


def fetch_remote() -> Remote:
    """Asks Nexus and GitHub what's newest. Never raises: failures are listed in .errors."""
    r = Remote(at=time.time())
    try:
        r.nexus = sources.fetch_nexus(m.nexus_id for m in modlist.MODS)
    except sources.SourceError as e:
        r.errors.append(str(e))
    for repo in sorted({m.github for m in modlist.MODS if m.github}):
        try:
            r.releases[repo] = sources.fetch_github_latest(repo)
        except sources.SourceError as e:
            r.errors.append(str(e))
    try:
        r.app_update = selfupdate.check()
    except sources.SourceError as e:
        r.app_error = str(e)
    return r


def build_status(settings: settingsmod.Settings, remote: Optional[Remote] = None) -> Status:
    """Looks at the game folder (fast, no network) and combines it with `remote` when given."""
    game = modlist.game_info(settings.game_dir)
    dirs = steam.game_dirs(game.dir)
    status = Status(game, dirs, [], checks.run_checks(game, dirs), remote)
    downloads = Path(settings.downloads_dir) if settings.downloads_dir else steam.downloads_dir()

    for mod in modlist.MODS:
        files = remote.nexus.get(mod.nexus_id) if remote else None
        inst = modlist.detect(mod, game, settings, files)
        if inst.how == "date" and inst.version:
            # Remember it, so the version is also known offline. The fingerprint drops it if the file changes.
            rec = settings.installed.get(mod.id) or {}
            new = {"version": inst.version, **modlist.fingerprint(mod, game)}
            if rec != new:
                settings.installed[mod.id] = new
                status.settings_changed = True
        ms = ModStatus(mod, inst)
        if remote:
            ms.nexus_file = modlist.latest_file(mod, files)
            if ms.nexus_file:
                ms.latest, ms.latest_date = ms.nexus_file.version, ms.nexus_file.date
            rel = remote.releases.get(mod.github) if mod.github else None
            if rel and rel.version:
                asset = next((a for a in rel.assets if re.search(mod.asset_re or "", a.name)), None)
                if asset and (ms.latest is None or versions.compare(rel.version, ms.latest) >= 0):
                    ms.release, ms.asset, ms.latest = rel, asset, rel.version
        if not inst.present:
            ms.state = "missing"
        elif inst.version is None:
            # Without an answer from Nexus there's nothing to compare with, so don't ask the user about it yet.
            ms.state = "unknown" if (remote and remote.ok) else "unchecked"
        elif ms.latest is None:
            ms.state = "unchecked"
        else:
            ms.state = {-1: "update", 0: "ok", 1: "newer"}[versions.compare(inst.version, ms.latest)]
        if ms.state in ("update", "missing") and not ms.asset:
            ms.archive = installer.find_download(mod, ms.nexus_file, downloads)
        status.mods.append(ms)
    return status


# ---------------------------------------------------------------------------------------------------------
# actions


class ActionError(Exception):
    pass


def log_line(text: str) -> None:
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {text}\n")
    except OSError:
        pass


def install(ms: ModStatus, status: Status, settings: settingsmod.Settings,
            say: Callable[[str], None] = lambda s: None,
            progress: Optional[Callable[[int, int], None]] = None,
            archive: Optional[Path] = None) -> str:
    """Installs the newest version of one mod: from GitHub when it's there, otherwise from the archive in the
    Downloads folder (or `archive`). Returns a one-line result. Raises ActionError with a readable message."""
    mod, game = ms.mod, status.game
    if gamemod.is_running():
        raise ActionError("Fallout 4 is running. Quit the game first.")
    downloaded = None
    work = TMP_DIR / f"{mod.id}-{time.strftime('%H%M%S')}"
    swap_was_active = mod.id == "f4se" and checks.swap_state(game.dir) == "active"
    try:
        if archive is None and ms.asset is not None:
            say(f"Downloading {ms.asset.name} from GitHub…")
            archive = downloaded = sources.download(ms.asset, DOWNLOADS_CACHE, progress)
            say("Checksum matches." if ms.asset.sha256 else "Downloaded.")
        elif archive is None:
            archive = ms.archive
        if archive is None:
            raise ActionError(f"There's no downloaded file for {mod.name} yet.")
        version = ms.latest if (downloaded or archive == ms.archive) else None

        say(f"Unpacking {Path(archive).name}…")
        if work.exists():
            shutil.rmtree(work)
        root = installer.extract(Path(archive), work)
        plan = installer.make_plan(mod, root, game, version, ms.installed.version)
        say(f"{mod.name}: {plan.summary()}.")
        backup = installer.apply_plan(plan, BACKUPS_DIR)

        if swap_was_active:
            checks.do_swap(game.dir)                # the swap is a copy of the loader: refresh it
            say("Launcher swap refreshed with the new F4SE loader.")
        if version and mod.version_from in ("ufo4p", "date"):
            modlist.record_version(settings, mod, game, version)
            status.settings_changed = True
        kept = [i.dest.name for i in plan.items if i.action == "keep"]
        shown = version or modlist.detect(mod, game, settings).version      # a hand-picked file: read it back
        result = f"{mod.name}{' ' + versions.pretty(shown) if shown else ''} installed ({plan.summary()})."
        if kept:
            result += " Kept your settings: " + ", ".join(kept) + "."
        if backup:
            result += f" Backup: {backup.name}."
        log_line(result)
        return result
    except (installer.InstallError, sources.SourceError, OSError) as e:
        log_line(f"FAILED {mod.name}: {e}")
        raise ActionError(str(e))
    finally:
        shutil.rmtree(work, ignore_errors=True)
        if downloaded:
            try:
                Path(downloaded).unlink()
            except OSError:
                pass


def update_launcher(update: selfupdate.AppUpdate, say: Callable[[str], None] = lambda s: None,
                    progress: Optional[Callable[[int, int], None]] = None) -> str:
    """Downloads `update` and replaces this launcher's files with it. The caller restarts the launcher.
    Raises ActionError; on failure the launcher's files are as they were."""
    app_dir = settingsmod.REPO_ROOT
    if selfupdate.is_git_checkout(app_dir):
        raise ActionError("This launcher is a git clone: update it with git pull.")
    downloaded = None
    try:
        say(f"Downloading launcher {update.version} from GitHub…")
        downloaded = sources.download(update.download, DOWNLOADS_CACHE, progress)
        result = selfupdate.apply(downloaded, app_dir, update.version, BACKUPS_DIR / "launcher",
                                  TMP_DIR / "launcher-update", say)
        msg = (f"Launcher updated from {result['from']} to {result['to']}. "
               f"Old files backed up in {result['backup'].name}.")
        log_line(msg)
        return msg
    except (selfupdate.UpdateError, sources.SourceError, OSError) as e:
        log_line(f"FAILED launcher update to {update.version}: {e}")
        raise ActionError(str(e))
    finally:
        if downloaded:
            try:
                Path(downloaded).unlink()
            except OSError:
                pass


def fix(check_id: str, status: Status) -> str:
    try:
        if gamemod.is_running() and check_id != "swap":
            raise OSError("Fallout 4 is running. Quit the game first: it rewrites its settings when it closes.")
        msg = checks.apply_fix(check_id, status.game, status.dirs, BACKUPS_DIR)
        log_line(msg)
        return msg
    except OSError as e:
        raise ActionError(str(e))


def play(status: Status) -> str:
    try:
        if gamemod.is_running():
            raise OSError("Fallout 4 is already running.")
        msg = gamemod.launch(status.game.dir, checks.swap_state(status.game.dir) == "active")
        log_line(msg)
        return msg
    except OSError as e:
        raise ActionError(str(e))


def undo_last_install(status: Status) -> str:
    backups = installer.list_backups(BACKUPS_DIR)
    if not backups:
        raise ActionError("There's no install to undo.")
    try:
        if gamemod.is_running():
            raise installer.InstallError("Fallout 4 is running. Quit the game first.")
        msg = installer.restore(backups[0], status.game.dir)
        log_line(msg)
        return msg
    except installer.InstallError as e:
        raise ActionError(str(e))


def first_settings() -> settingsmod.Settings:
    """Settings for a first run, with what could be detected filled in (nothing is saved)."""
    s = settingsmod.Settings()
    found = steam.find_game()
    s.game_dir = str(found) if found else None
    return s


def identify(archive: Path, status: Status) -> Optional[ModStatus]:
    """Which mod of the list an archive is, judged by its contents. None if it's none of them."""
    work = TMP_DIR / f"identify-{time.strftime('%H%M%S')}"
    try:
        if work.exists():
            shutil.rmtree(work)
        root = installer.extract(Path(archive), work)
        for ms in status.mods:
            try:
                installer.make_plan(ms.mod, root, status.game)
                return ms
            except installer.InstallError:
                continue
        return None
    except (installer.InstallError, OSError) as e:
        raise ActionError(str(e))
    finally:
        shutil.rmtree(work, ignore_errors=True)
