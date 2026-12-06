"""F4Multiplayer-Setup: a launcher and mod updater for a Fallout 4 co-op setup.

Versioning (see docs/launcher.md):
  __version__      The app's version (semantic versioning). Bump it with every change to the code.
  SETTINGS_SCHEMA  The settings file's layout. Bump it by 1 when a setting is added, removed, renamed or changes
                   meaning, and add a migration step in settings.py.
"""

__version__ = "2.1.0"
SETTINGS_SCHEMA = 2

APP_NAME = "F4Multiplayer-Setup"
APP_TITLE = "Fallout 4 Co-op Launcher"
APP_REPO = "Loneranger419/F4Multiplayer-Setup"   # where the launcher's own releases are
FO4_APPID = "377160"
NEXUS_GAME_ID = 1151          # Fallout 4 on Nexus Mods
NEXUS_GAME_DOMAIN = "fallout4"
USER_AGENT = f"{APP_NAME}/{__version__}"
