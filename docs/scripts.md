# Scripts: checking for updates, settings and versioning

Part of [F4Multiplayer-Setup](../AGENTS.md). The scripts are in `scripts/` and run on Windows PowerShell 5.1 and
PowerShell 7. **Test changes in both.**

| File | What it is |
|---|---|
| `scripts/Common.ps1` | Shared code: script version, settings file, finding the game, version comparison |
| `scripts/check-mod-updates.ps1` | Compares installed mods with the newest on Nexus, and checks the game |

## Checking for updates

`scripts/check-mod-updates.ps1` compares every mod in the [mod list](setup.md#mod-list) with its newest main file on
Nexus Mods and checks the game itself (Steam update pending, F4SE and Address Library files for the game version,
launcher swap). It changes nothing in the game and needs no Nexus login or API key: it uses Nexus' public API.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\check-mod-updates.ps1
```

| Option | What it does |
|---|---|
| `-Setup` | Ask every settings question again (saved values are the defaults), then check |
| `-NonInteractive` | Never ask (for scheduled runs). Exit 2 if settings are missing or need confirming |
| `-GameDir <path>` | Check another Fallout 4 folder for this run (not saved) |
| `-SettingsPath <file>` | Use another settings file |

Exit code 0 = all up to date, 1 = an update or a problem, 2 = the check failed (offline, or settings missing in a
`-NonInteractive` run). Most installed versions are read from the DLLs. UFO4P and MCM files carry no exact version
(UFO4P's plugin says "2.2.2" for 2.2.2a), so they come from `settings.json`: **after installing a new UFO4P or MCM,
run the script with `-Setup`** to record the new version. A UFO4P update that changes the plugin's version is
noticed and asked about on its own.

## settings.json

`settings.json` (repo root) holds what differs per PC: the game folder and the installed versions of mods whose
files carry no exact version (UFO4P, MCM). It's listed in `.gitignore` and **never committed**.

The first run of a script asks for these, suggesting what it detected (the game folder through Steam's library
list), and saves them after a confirmation. Later runs ask nothing unless something stops being true: the saved
game folder is gone, or the UFO4P plugin's version no longer matches the saved one.

## Versioning

`scripts/Common.ps1` sets two version numbers:

- `$F4MSetupVersion`: the scripts' version (semantic versioning). Bump it with every change to the scripts.
- `$SettingsSchemaVersion`: the settings file's layout. Bump it by 1 when a setting is added, removed, renamed or
  changes meaning, and add the setting's question to `Initialize-Settings` so it's asked when the file's
  `schemaVersion` is below the schema that added it. Users are then asked only about what's new. Removals and
  renames need a migration there too.

`settings.json` records `schemaVersion` and `writtenBy`. A file from older scripts gets the new questions, then is
saved with the new schema (nothing is written without the user confirming, and never by a `-NonInteractive` run).
A file from newer scripts makes the scripts stop and ask for an update (`git pull`).
