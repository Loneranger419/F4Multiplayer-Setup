"""Terminal mode and the program's entry point. With no options the window opens."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from . import APP_NAME, __version__, core, selfupdate, settings as settingsmod, sources, steam, versions

EXIT_OK, EXIT_ATTENTION, EXIT_FAILED = 0, 1, 2

_COLORS = {"ok": "32", "warn": "33", "bad": "31", "info": "36", "dim": "90", "bold": "1"}
_use_color = False


def _init_color() -> None:
    global _use_color
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
        return
    if sys.platform == "win32":
        try:
            import ctypes
            k = ctypes.windll.kernel32
            h = k.GetStdHandle(-11)
            mode = ctypes.c_uint()
            if not k.GetConsoleMode(h, ctypes.byref(mode)) or not k.SetConsoleMode(h, mode.value | 0x0004):
                return
        except Exception:
            return
    _use_color = True


def c(text: str, color: str) -> str:
    return f"\033[{_COLORS[color]}m{text}\033[0m" if _use_color else text


def load_settings(args) -> settingsmod.Settings:
    """Settings from the file, or detected on a first run (and saved, so later runs don't search again)."""
    settings = settingsmod.load()
    first = settings.loaded_schema == 0
    if args.game_dir:
        settings.game_dir = args.game_dir
    elif not steam.is_game_dir(settings.game_dir):
        found = steam.find_game()
        if found:
            if settings.game_dir:
                print(f"The saved Fallout 4 folder is gone ({settings.game_dir}); using {found}.")
            settings.game_dir = str(found)
    if not steam.is_game_dir(settings.game_dir):
        raise settingsmod.SettingsError(
            "Fallout 4 wasn't found through Steam. Pass its folder with --game-dir, or run without options "
            "and choose it in the window.")
    if not args.game_dir and (first or settings.loaded_schema < settingsmod.SETTINGS_SCHEMA):
        path = settingsmod.save(settings)
        print(c(f"Settings saved to {path}", "dim"))
    return settings


def print_status(status: core.Status) -> None:
    game = status.game
    print()
    print(c(f"Fallout 4 {game.version or '?'}", "bold") + c(f"   {game.dir}", "dim"))
    print()
    labels = {"ok": ("up to date", "ok"), "update": ("UPDATE AVAILABLE", "warn"), "missing": ("NOT INSTALLED", "bad"),
              "unknown": ("installed version unknown", "warn"), "newer": ("newer than Nexus", "info"),
              "unchecked": ("not checked", "dim")}
    print(c(f"  {'mod':34} {'installed':11} {'latest':11} {'released':11}", "dim"))
    for m in status.mods:
        label, color = labels[m.state]
        released = time.strftime("%Y-%m-%d", time.localtime(m.latest_date)) if m.latest_date else "-"
        how = ""
        if m.state in ("update", "missing"):
            how = "  (from GitHub)" if m.asset else f"  ({m.archive.name} is in Downloads)" if m.archive else \
                  f"  {core.sources.nexus_files_url(m.mod.nexus_id)}"
        print(f"  {m.mod.name:34} {versions.pretty(m.installed.version):11} {versions.pretty(m.latest):11} "
              f"{released:11} " + c(label, color) + c(how, "dim"))
    print()
    marks = {"ok": ("ok", "ok"), "info": ("--", "info"), "warn": ("!!", "warn"), "bad": ("XX", "bad")}
    for chk in status.checks:
        mark, color = marks[chk.state]
        line = f"  {c(mark, color)}  {chk.title}"
        if chk.state != "ok" and chk.detail:
            line += c(f"  ({chk.detail})", "dim")
        print(line)
    print()
    if status.remote and status.remote.errors:
        for e in status.remote.errors:
            print(c(f"  Couldn't check: {e}", "warn"))
        print()
    app = status.remote.app_update if status.remote else None
    if app:
        how = "update it with git pull" if selfupdate.is_git_checkout(settingsmod.REPO_ROOT) else \
              "update it with --self-update"
        print(c(f"  Launcher {app.version} is out (you have {__version__}): {how}.", "info"))
        print()
    if any(m.mod.id == "f4mp" for m in status.updates):
        print(c("  Everyone in a co-op session needs the same F4Multiplayer version.", "warn"))
        print()


def exit_code(status: core.Status) -> int:
    if not (status.remote and status.remote.ok):
        return EXIT_FAILED
    attention = any(m.needs_action for m in status.mods) or any(ch.state in ("bad", "warn") for ch in status.checks)
    return EXIT_ATTENTION if attention else EXIT_OK


def cmd_update(status: core.Status, settings, assume_yes: bool) -> core.Status:
    todo = [m for m in status.updates if m.can_install]
    manual = [m for m in status.updates if not m.can_install]
    for m in manual:
        print(f"  {m.mod.name}: download the newest file from {core.sources.nexus_files_url(m.mod.nexus_id)} "
              f"(Manual download), then run this again.")
    if not todo:
        print("  Nothing to install." if not manual else "")
        return status
    for m in todo:
        src = "GitHub" if m.asset else m.archive.name
        print(f"  {m.mod.name}: {versions.pretty(m.installed.version)} -> {versions.pretty(m.latest)} (from {src})")
    if not assume_yes:
        try:
            answer = input("Install now? Replaced files are backed up, your settings files are kept. [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("Nothing installed.")
            return status
    for m in todo:
        try:
            print(c("  " + core.install(m, status, settings, say=lambda s: print(c("    " + s, "dim"))), "ok"))
        except core.ActionError as e:
            print(c(f"  {m.mod.name}: {e}", "bad"))
    if status.settings_changed:
        settingsmod.save(settings)
    return core.build_status(settings, status.remote)


def cmd_self_update(assume_yes: bool) -> int:
    """Updates the launcher itself. Runs on its own: the code that's loaded is replaced underneath it."""
    try:
        u = selfupdate.check()
    except sources.SourceError as e:
        print(c(f"Couldn't check for a launcher update: {e}", "bad"), file=sys.stderr)
        return EXIT_FAILED
    if not u:
        print(c(f"The launcher is up to date ({__version__}).", "ok"))
        return EXIT_OK
    print(f"Launcher {__version__} -> {u.version}   {c(u.page, 'dim')}")
    if u.notes:
        print()
        print(u.notes)
        print()
    if selfupdate.is_git_checkout(settingsmod.REPO_ROOT):
        print(c(f"This copy is a git clone: update it with git pull in {settingsmod.REPO_ROOT}.", "warn"))
        return EXIT_ATTENTION
    if not assume_yes:
        try:
            answer = input("Update the launcher now? Your settings in local/ stay as they are. [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("Not updated.")
            return EXIT_ATTENTION
    try:
        print(c(core.update_launcher(u, say=lambda s: print(c("  " + s, "dim"))), "ok"))
    except core.ActionError as e:
        print(c(f"The launcher wasn't updated: {e}", "bad"), file=sys.stderr)
        return EXIT_FAILED
    print("Start it again to use the new version.")
    return EXIT_OK


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="f4m", description="Fallout 4 co-op launcher: checks the mods for updates, "
                                "installs them and starts the game. Without options it opens the window.")
    p.add_argument("--check", action="store_true", help="print the status in the terminal and exit "
                   "(exit code 0 = all good, 1 = an update or a problem, 2 = the check failed)")
    p.add_argument("--update", action="store_true", help="check, then install the updates that are available")
    p.add_argument("--yes", action="store_true", help="with --update or --self-update: don't ask first")
    p.add_argument("--self-update", action="store_true", help="update the launcher itself to its newest release, "
                   "then exit (a git clone is updated with git pull instead)")
    p.add_argument("--play", action="store_true", help="start the game with F4SE (after --check/--update if given)")
    p.add_argument("--game-dir", metavar="PATH", help="use this Fallout 4 folder for this run (not saved)")
    p.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    args = p.parse_args(argv)

    if not (args.check or args.update or args.play or args.self_update):
        from . import gui
        return gui.run()

    _init_color()
    for stream in (sys.stdout, sys.stderr):                 # a redirected Windows console may not be UTF-8
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if args.self_update:
        if args.check or args.update or args.play:
            print(c("--self-update runs on its own; start the launcher again for the rest.", "warn"))
        return cmd_self_update(args.yes)
    try:
        settings = load_settings(args)
    except settingsmod.SettingsError as e:
        print(c(str(e), "bad"), file=sys.stderr)
        return EXIT_FAILED

    code = EXIT_OK
    status = core.build_status(settings)
    if args.check or args.update:
        status = core.build_status(settings, core.fetch_remote())
        if args.update:
            status = cmd_update(status, settings, args.yes)
        print_status(status)
        code = exit_code(status)
        if status.settings_changed and not args.game_dir and settingsmod.SETTINGS_PATH.exists():
            settingsmod.save(settings)
    if args.play:
        try:
            if status.blockers:
                print(c("The game may not start right: " + "; ".join(b.title for b in status.blockers), "warn"))
            print(core.play(status))
        except core.ActionError as e:
            print(c(str(e), "bad"), file=sys.stderr)
            return EXIT_FAILED
    return code
