"""This PC's settings: local/settings.json (never committed).

The file records the schema it was written for (schemaVersion) and the app version that wrote it (writtenBy).
  - Older schema: the migration steps below bring it up to date in memory; the app then asks the user to confirm
    anything listed in NEW_IN for the schemas in between, and saves.
  - Newer schema: the app is out of date. SettingsTooNew is raised and nothing is touched.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from . import SETTINGS_SCHEMA, __version__

REPO_ROOT = Path(__file__).resolve().parent.parent
LOCAL_DIR = REPO_ROOT / "local"                    # everything that describes this PC; git-ignored
SETTINGS_PATH = LOCAL_DIR / "settings.json"
LEGACY_SETTINGS_PATH = REPO_ROOT / "settings.json"  # where the PowerShell scripts (schema 1) kept it

# Settings the user is asked to confirm, by the schema that introduced them.
NEW_IN = {
    "gameDir": 1,
    "downloadsDir": 2,
}

# Schema 1 keyed installed versions by display name.
_V1_NAMES = {"Unofficial Fallout 4 Patch": "ufo4p", "Mod Configuration Menu": "mcm"}


class SettingsError(Exception):
    pass


class SettingsTooNew(SettingsError):
    pass


@dataclass
class Settings:
    game_dir: Optional[str] = None
    downloads_dir: Optional[str] = None            # None = the system's Downloads folder
    # mod id -> {"version": "2.2.2a", "size": <key file size>, "mtime": <key file mtime>}
    # Only for mods whose files carry no exact version. Recorded when the app installs one or the user picks one.
    installed: dict = field(default_factory=dict)
    loaded_schema: int = 0                         # schema of the file as found on disk (0 = no file)
    written_by: Optional[str] = None
    extra: dict = field(default_factory=dict)      # keys this version doesn't know; kept on save

    def to_confirm(self) -> list[str]:
        """Settings introduced after the schema this file was written for."""
        return [k for k, since in NEW_IN.items() if since > self.loaded_schema]


def _migrate_1_to_2(data: dict) -> dict:
    installed = {}
    for name, version in (data.get("installed") or {}).items():
        mod_id = _V1_NAMES.get(name)
        if mod_id and version:
            installed[mod_id] = {"version": str(version)}
    data["installed"] = installed
    data.setdefault("downloadsDir", None)
    return data


_MIGRATIONS = {1: _migrate_1_to_2}      # from-schema -> step that produces from-schema + 1


def load(path: Optional[Path] = None) -> Settings:
    """Reads the settings file. Returns default settings with loaded_schema 0 when there is none."""
    explicit = path is not None
    path = Path(path) if explicit else SETTINGS_PATH
    if not path.exists() and not explicit and LEGACY_SETTINGS_PATH.exists():
        path = LEGACY_SETTINGS_PATH
    if not path.exists():
        return Settings()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as e:
        raise SettingsError(f"The settings file {path} can't be read ({e}). Fix it, or delete it to set up again.")

    schema = int(data.get("schemaVersion") or 0)
    if schema > SETTINGS_SCHEMA:
        raise SettingsTooNew(
            f"The settings file {path} was written by a newer version of this app "
            f"({data.get('writtenBy')}, settings schema {schema}). This is version {__version__} "
            f"(schema {SETTINGS_SCHEMA}). Update it (git pull) and start again.")
    for step in range(max(schema, 1), SETTINGS_SCHEMA):
        data = _MIGRATIONS[step](data)

    known = {"_note", "schemaVersion", "writtenBy", "updated", "gameDir", "downloadsDir", "installed"}
    installed = data.get("installed") if isinstance(data.get("installed"), dict) else {}
    return Settings(
        game_dir=data.get("gameDir") or None,
        downloads_dir=data.get("downloadsDir") or None,
        installed={k: v for k, v in installed.items() if isinstance(v, dict) and v.get("version")},
        loaded_schema=schema,
        written_by=data.get("writtenBy"),
        extra={k: v for k, v in data.items() if k not in known},
    )


def save(settings: Settings, path: Optional[Path] = None) -> Path:
    path = Path(path) if path is not None else SETTINGS_PATH
    data = {
        "_note": "Settings for this PC, written by F4Multiplayer-Setup. Not committed (local/ is git-ignored).",
        "schemaVersion": SETTINGS_SCHEMA,
        "writtenBy": __version__,
        "updated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "gameDir": settings.game_dir,
        "downloadsDir": settings.downloads_dir,
        "installed": {k: settings.installed[k] for k in sorted(settings.installed)},
    }
    data.update(settings.extra)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    settings.loaded_schema = SETTINGS_SCHEMA
    settings.written_by = __version__
    # The schema-1 file lived in the repo root; once the new one is written, the old one is only clutter.
    if path == SETTINGS_PATH and LEGACY_SETTINGS_PATH.exists():
        try:
            LEGACY_SETTINGS_PATH.unlink()
        except OSError:
            pass
    return path
