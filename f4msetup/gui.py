"""The window. All logic lives in core.py; this file only shows the status and calls the actions.

Layout, top to bottom:
  header   title, game version and folder, "Check again" and "More"
  top row  what needs doing (one coloured panel that asks about updates)  |  the Play button
  mods     one row per mod: installed -> latest, and the one action that makes sense for it
  checks   problems first, each with its fix; what passed is one quiet line
  activity what the app did, newest at the bottom
"""

from __future__ import annotations

import queue
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Callable, Optional

from . import APP_TITLE, __version__, core, game as gamemod, installer, mods as modlist, selfupdate
from . import settings as settingsmod, sources, steam, versions

# ---------------------------------------------------------------------------------------------------------
# look

BG, PANEL, RAISED, BORDER = "#14171a", "#1c2126", "#272e36", "#313942"
TEXT, MUTED, FAINT = "#e7eaee", "#939eaa", "#5d6873"
OK, OK_HI, WARN, BAD, INFO = "#58c98b", "#74dba1", "#f0b955", "#ef6f6c", "#6fb1e6"
ON_ACCENT = "#0c1a12"
TONES = {"ok": OK, "warn": WARN, "bad": BAD, "info": INFO, "idle": FAINT}


class Look:
    """Fonts, sizes scaled to the screen's DPI, and the ttk styles."""

    def __init__(self, root: tk.Tk):
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        fam = "Segoe UI" if "Segoe UI" in tkfont.families(root) else tkfont.nametofont("TkDefaultFont").actual("family")
        mono = next((f for f in ("Cascadia Mono", "Consolas", "DejaVu Sans Mono") if f in tkfont.families(root)),
                    tkfont.nametofont("TkFixedFont").actual("family"))
        self.f = {
            "body": (fam, 10), "bold": (fam, 10, "bold"), "small": (fam, 9), "tiny": (fam, 8, "bold"),
            "h1": (fam, 16, "bold"), "h2": (fam, 12, "bold"), "play": (fam, 18, "bold"), "mono": (mono, 9),
        }
        root.configure(bg=BG)
        root.option_add("*Font", self.f["body"])
        s = ttk.Style(root)
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=TEXT, font=self.f["body"], bordercolor=BORDER,
                    lightcolor=RAISED, darkcolor=RAISED, troughcolor=PANEL, focuscolor=RAISED)
        pad = (self.px(12), self.px(5))
        s.configure("TButton", background=RAISED, foreground=TEXT, padding=pad, relief="flat", borderwidth=1)
        s.map("TButton", background=[("disabled", PANEL), ("pressed", BORDER), ("active", "#333c46")],
              foreground=[("disabled", FAINT)], bordercolor=[("disabled", PANEL)])
        for name, font, padding in (("Accent.TButton", self.f["bold"], pad),
                                    ("Play.TButton", self.f["play"], (self.px(26), self.px(16)))):
            s.configure(name, background=OK, foreground=ON_ACCENT, font=font, padding=padding,
                        lightcolor=OK, darkcolor=OK, bordercolor=OK, focuscolor=OK)
            s.map(name, background=[("disabled", "#26352d"), ("pressed", "#49b078"), ("active", OK_HI)],
                  foreground=[("disabled", "#5f8a72")], lightcolor=[("disabled", "#26352d"), ("active", OK_HI)],
                  darkcolor=[("disabled", "#26352d"), ("active", OK_HI)],
                  bordercolor=[("disabled", "#26352d"), ("active", OK_HI)])
        s.configure("Flat.TButton", background=PANEL, lightcolor=PANEL, darkcolor=PANEL, bordercolor=BORDER)
        s.map("Flat.TButton", background=[("disabled", PANEL), ("active", RAISED)])
        s.configure("TEntry", fieldbackground=PANEL, foreground=TEXT, insertcolor=TEXT, bordercolor=BORDER,
                    lightcolor=PANEL, darkcolor=PANEL, padding=self.px(5))
        s.configure("TCombobox", fieldbackground=PANEL, background=RAISED, foreground=TEXT, arrowcolor=TEXT,
                    bordercolor=BORDER, lightcolor=PANEL, darkcolor=PANEL, padding=self.px(4))
        s.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TEXT)])
        root.option_add("*TCombobox*Listbox.background", PANEL)
        root.option_add("*TCombobox*Listbox.foreground", TEXT)
        root.option_add("*TCombobox*Listbox.selectBackground", OK)
        root.option_add("*TCombobox*Listbox.selectForeground", ON_ACCENT)
        s.configure("Horizontal.TProgressbar", background=OK, troughcolor=RAISED, bordercolor=RAISED,
                    lightcolor=OK, darkcolor=OK, thickness=self.px(4))
        s.configure("Vertical.TScrollbar", background=RAISED, troughcolor=PANEL, bordercolor=PANEL, arrowcolor=MUTED)

    def px(self, n: float) -> int:
        return int(round(n * self.scale))


def label(parent, text="", font=None, fg=TEXT, bg=None, **kw) -> tk.Label:
    return tk.Label(parent, text=text, font=font, fg=fg, bg=bg or parent["bg"], bd=0, highlightthickness=0, **kw)


def card(parent, look: Look) -> tk.Frame:
    return tk.Frame(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, bd=0)


def wrap_to_width(lbl: tk.Label, margin: int = 0) -> None:
    """Keeps a label's text wrapped to the width it's given."""
    lbl.bind("<Configure>", lambda e: lbl.configure(wraplength=max(120, e.width - margin)))


class Tooltip:
    def __init__(self, widget, text_fn: Callable[[], str], look: Look):
        self.widget, self.text_fn, self.look, self.tip, self.job = widget, text_fn, look, None, None
        widget.bind("<Enter>", lambda e: self._schedule(), add="+")
        widget.bind("<Leave>", lambda e: self._hide(), add="+")
        widget.bind("<ButtonPress>", lambda e: self._hide(), add="+")

    def _schedule(self):
        self._hide()
        self.job = self.widget.after(450, self._show)

    def _show(self):
        text = self.text_fn()
        if not text:
            return
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.configure(bg=BORDER)
        label(self.tip, text, self.look.f["small"], TEXT, RAISED, justify="left", padx=self.look.px(8),
              pady=self.look.px(5), wraplength=self.look.px(360)).pack(padx=1, pady=1)
        x = self.widget.winfo_rootx() + self.look.px(8)
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + self.look.px(4)
        self.tip.wm_geometry(f"+{x}+{y}")

    def _hide(self):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


class Scrolling(tk.Frame):
    """A frame whose content (put it in .body) scrolls vertically when it doesn't fit."""

    def __init__(self, parent, look: Look, bg: str = PANEL, padx: int = 0, pady: int = 0):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, bd=0, highlightthickness=0, height=1)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=bg, padx=padx, pady=pady)
        self.win = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

    def _set(self, first, last):
        self.bar.set(first, last)
        needed = float(first) > 0.0 or float(last) < 1.0
        if needed and not self.bar.winfo_ismapped():
            self.bar.pack(side="right", fill="y")
        elif not needed and self.bar.winfo_ismapped():
            self.bar.pack_forget()

    def _wheel(self, e):
        if self.bar.winfo_ismapped():
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")


# ---------------------------------------------------------------------------------------------------------
# dialogs


class Dialog(tk.Toplevel):
    """A modal box in the app's look: headline, text, optional scrolling notes, optional extra widgets."""

    def __init__(self, parent, look: Look, title: str, headline: str, text: str = "", notes: str = "",
                 ok: str = "OK", cancel: Optional[str] = "Cancel", tone: str = "ok", build=None):
        super().__init__(parent)
        self.look, self.result = look, False
        self.title(title)
        self.configure(bg=BG)
        self.transient(parent)
        self.resizable(False, False)
        px = look.px
        tk.Frame(self, bg=TONES[tone], height=px(4)).pack(fill="x")
        body = tk.Frame(self, bg=BG, padx=px(22), pady=px(18))
        body.pack(fill="both", expand=True)
        label(body, headline, look.f["h2"], justify="left", wraplength=px(520), anchor="w").pack(fill="x")
        if text:
            label(body, text, look.f["body"], MUTED, justify="left", wraplength=px(520), anchor="w").pack(
                fill="x", pady=(px(8), 0))
        if notes:
            box = tk.Frame(body, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
            box.pack(fill="both", expand=True, pady=(px(12), 0))
            t = tk.Text(box, bg=PANEL, fg=TEXT, font=look.f["small"], bd=0, highlightthickness=0, wrap="word",
                        width=72, height=min(12, max(4, notes.count("\n") + len(notes) // 80 + 1)),
                        padx=px(10), pady=px(8), spacing1=px(1), spacing3=px(2))
            sb = ttk.Scrollbar(box, orient="vertical", command=t.yview)
            t.configure(yscrollcommand=sb.set)
            t.insert("1.0", notes)
            t.configure(state="disabled")
            sb.pack(side="right", fill="y")
            t.pack(side="left", fill="both", expand=True)
        if build:
            extra = tk.Frame(body, bg=BG)
            extra.pack(fill="x", pady=(px(12), 0))
            build(extra, self)
        row = tk.Frame(body, bg=BG)
        row.pack(fill="x", pady=(px(18), 0))
        okb = ttk.Button(row, text=ok, style="Accent.TButton", command=self._ok)
        okb.pack(side="right")
        if cancel:
            ttk.Button(row, text=cancel, command=self.destroy).pack(side="right", padx=(0, px(8)))
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.validate: Callable[[], bool] = lambda: True
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + max(px(40), (parent.winfo_height() - self.winfo_height()) // 3)
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        okb.focus_set()
        self.grab_set()

    def _ok(self):
        if self.validate():
            self.result = True
            self.destroy()

    def show(self) -> bool:
        self.wait_window()
        return self.result


def settings_dialog(parent, look: Look, settings: settingsmod.Settings, headline: str, text: str,
                    highlight: tuple = ()) -> bool:
    """Game folder and Downloads folder. Returns True when saved into `settings`."""
    px = look.px
    game_var = tk.StringVar(value=settings.game_dir or "")
    down_var = tk.StringVar(value=settings.downloads_dir or str(steam.downloads_dir()))
    error = tk.StringVar()

    def build(frame, dialog):
        frame.columnconfigure(0, weight=1)

        def row(r, title, hint, var, key, extra=None):
            new = "   NEW" if key in highlight else ""
            head = tk.Frame(frame, bg=BG)
            head.grid(row=r, column=0, columnspan=3, sticky="w", pady=(px(10) if r else 0, px(3)))
            label(head, title, look.f["bold"]).pack(side="left")
            if new:
                label(head, new, look.f["tiny"], OK).pack(side="left")
            ttk.Entry(frame, textvariable=var, width=62).grid(row=r + 1, column=0, sticky="ew")

            def browse():
                d = filedialog.askdirectory(parent=dialog, initialdir=var.get() or None, title=title)
                if d:
                    var.set(str(Path(d)))
            ttk.Button(frame, text="Browse…", command=browse).grid(row=r + 1, column=1, padx=(px(6), 0))
            if extra:
                ttk.Button(frame, text=extra[0], command=extra[1]).grid(row=r + 1, column=2, padx=(px(6), 0))
            label(frame, hint, look.f["small"], MUTED, justify="left", wraplength=px(520), anchor="w").grid(
                row=r + 2, column=0, columnspan=3, sticky="w", pady=(px(3), 0))

        def find():
            found = steam.find_game()
            if found:
                game_var.set(str(found))
                error.set("")
            else:
                error.set("Steam's library list doesn't have Fallout 4. Choose the folder with Browse.")

        row(0, "Fallout 4 folder", "The folder with Fallout4.exe. Only the Steam version works with F4SE.",
            game_var, "gameDir", ("Find through Steam", find))
        row(3, "Downloads folder", "Where your browser saves files. Mods you download from Nexus are picked up "
            "from here.", down_var, "downloadsDir")
        label(frame, "", look.f["small"], BAD, textvariable=error, justify="left", wraplength=px(520),
              anchor="w").grid(row=6, column=0, columnspan=3, sticky="w", pady=(px(8), 0))

    d = Dialog(parent, look, "Settings", headline, text, ok="Save", build=build)

    def validate():
        if not steam.is_game_dir(game_var.get().strip()):
            error.set("There's no Fallout4.exe in that folder.")
            return False
        if not Path(down_var.get().strip()).is_dir():
            error.set("The Downloads folder doesn't exist.")
            return False
        return True
    d.validate = validate
    if not d.show():
        return False
    settings.game_dir = str(Path(game_var.get().strip()))
    chosen = Path(down_var.get().strip())
    settings.downloads_dir = None if chosen == steam.downloads_dir() else str(chosen)
    return True


# ---------------------------------------------------------------------------------------------------------
# the window


class App:
    def __init__(self, root: tk.Tk, settings: settingsmod.Settings, can_save: bool = True,
                 fetch_remote: Callable[[], core.Remote] = core.fetch_remote,
                 is_running: Callable[[], bool] = gamemod.is_running):
        self.root, self.settings, self.can_save = root, settings, can_save
        self.fetch_remote, self.is_running_fn = fetch_remote, is_running
        self.look = Look(root)
        self.q: queue.Queue = queue.Queue()
        self.status: Optional[core.Status] = None
        self.remote: Optional[core.Remote] = None
        self.checking = False
        self.busy: Optional[str] = None         # headline while an install or backup runs
        self.busy_detail = ""
        self.dismissed = False                  # "Not now" on the update question
        self.game_running = False
        self.starting_until = 0.0
        self.rows: dict = {}
        self._build()
        root.protocol("WM_DELETE_WINDOW", self._close)

    # -- construction ------------------------------------------------------------------------------------

    def _build(self):
        look, px, root = self.look, self.look.px, self.root
        root.title(APP_TITLE)
        root.minsize(px(860), px(640))
        outer = tk.Frame(root, bg=BG, padx=px(20), pady=px(16))
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(4, weight=1)

        # header
        head = tk.Frame(outer, bg=BG)
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(0, weight=1)
        label(head, APP_TITLE, look.f["h1"], anchor="w").grid(row=0, column=0, sticky="w")
        self.subtitle = label(head, "", look.f["small"], MUTED, anchor="w")
        self.subtitle.grid(row=1, column=0, sticky="w", pady=(px(2), 0))
        self.more_btn = ttk.Button(head, text="More  ▾", command=self._more_menu)
        self.more_btn.grid(row=0, column=3, rowspan=2, sticky="e")
        self.check_btn = ttk.Button(head, text="Check again", command=self.check_updates)
        self.check_btn.grid(row=0, column=2, rowspan=2, sticky="e", padx=(0, px(8)))
        # shown only when a newer release of the launcher itself is out
        self.app_btn = ttk.Button(head, text="", command=self.update_launcher)    # plain: green is for the game
        self.app_btn.grid(row=0, column=1, rowspan=2, sticky="e", padx=(0, px(8)))
        self.app_btn.grid_remove()
        Tooltip(self.app_btn, lambda: "A newer version of this launcher is out. Click to see what's new.", look)

        # top row: what needs doing | Play
        top = tk.Frame(outer, bg=BG)
        top.grid(row=1, column=0, sticky="ew", pady=(px(16), 0))
        top.columnconfigure(0, weight=1)
        ban = card(top, look)
        ban.grid(row=0, column=0, sticky="nsew")
        ban.columnconfigure(1, weight=1)
        self.stripe = tk.Frame(ban, bg=FAINT, width=px(5))
        self.stripe.grid(row=0, column=0, sticky="ns")
        inner = tk.Frame(ban, bg=PANEL, padx=px(16), pady=px(14))
        inner.grid(row=0, column=1, sticky="nsew")
        inner.columnconfigure(0, weight=1)
        self.headline = label(inner, "", look.f["h2"], anchor="w", justify="left")
        self.headline.grid(row=0, column=0, sticky="ew")
        self.detail = label(inner, "", look.f["body"], MUTED, anchor="w", justify="left")
        self.detail.grid(row=1, column=0, sticky="ew", pady=(px(5), 0))
        wrap_to_width(self.headline)
        wrap_to_width(self.detail)
        self.progress = ttk.Progressbar(inner, mode="determinate", maximum=100)
        self.banner_buttons = tk.Frame(inner, bg=PANEL)
        self.banner_buttons.grid(row=3, column=0, sticky="w", pady=(px(10), 0))

        playbox = tk.Frame(top, bg=BG)
        playbox.grid(row=0, column=1, sticky="ns", padx=(px(14), 0))
        self.play_btn = ttk.Button(playbox, text="▶   PLAY", style="Play.TButton", command=self.play, width=11)
        self.play_btn.pack(fill="x")
        self.play_note = label(playbox, "", look.f["small"], MUTED)
        self.play_note.pack(pady=(px(6), 0))

        # mods
        label(outer, "MODS", look.f["tiny"], MUTED, anchor="w").grid(row=2, column=0, sticky="w", pady=(px(18), px(6)))
        mods = card(outer, look)
        mods.grid(row=3, column=0, sticky="ew")
        grid = tk.Frame(mods, bg=PANEL, padx=px(14), pady=px(8))
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        for col, minsize in ((2, 92), (4, 92), (5, 104), (6, 150)):
            grid.columnconfigure(col, minsize=px(minsize))
        for col, text in ((1, "Mod"), (2, "Installed"), (4, "Latest"), (5, "Released")):
            label(grid, text, look.f["tiny"], FAINT, anchor="w").grid(row=0, column=col, sticky="w", pady=(0, px(4)))
        for r, mod in enumerate(modlist.MODS, start=1):
            row = {
                "dot": label(grid, "●", look.f["small"], FAINT),
                "name": label(grid, mod.name, look.f["body"], anchor="w", cursor="hand2"),
                "inst": label(grid, "", look.f["body"], MUTED, anchor="w"),
                "arrow": label(grid, "", look.f["body"], FAINT),
                "latest": label(grid, "", look.f["body"], MUTED, anchor="w"),
                "date": label(grid, "", look.f["small"], FAINT, anchor="w"),
                "action": tk.Frame(grid, bg=PANEL, height=px(30)),
            }
            row["dot"].grid(row=r, column=0, padx=(0, px(8)))
            row["name"].grid(row=r, column=1, sticky="w")
            row["inst"].grid(row=r, column=2, sticky="w")
            row["arrow"].grid(row=r, column=3, padx=px(6))
            row["latest"].grid(row=r, column=4, sticky="w")
            row["date"].grid(row=r, column=5, sticky="w")
            row["action"].grid(row=r, column=6, sticky="e")
            grid.rowconfigure(r, minsize=px(34))
            row["name"].bind("<Button-1>", lambda e, m=mod: gamemod.open_url(sources.nexus_files_url(m.nexus_id)))
            Tooltip(row["name"], lambda m=mod: f"{m.about}\nClick to open its page on Nexus Mods.", look)
            Tooltip(row["inst"], lambda m=mod: self._how(m.id), look)
            self.rows[mod.id] = row

        # checks + activity share the stretchy bottom
        bottom = tk.Frame(outer, bg=BG)
        bottom.grid(row=4, column=0, sticky="nsew", pady=(px(18), 0))
        bottom.columnconfigure(0, weight=3, uniform="b")
        bottom.columnconfigure(1, weight=2, uniform="b")
        bottom.rowconfigure(1, weight=1)
        label(bottom, "GAME CHECKS", look.f["tiny"], MUTED, anchor="w").grid(row=0, column=0, sticky="w", pady=(0, px(6)))
        label(bottom, "ACTIVITY", look.f["tiny"], MUTED, anchor="w").grid(row=0, column=1, sticky="w",
                                                                          padx=(px(14), 0), pady=(0, px(6)))
        chk = card(bottom, look)
        chk.grid(row=1, column=0, sticky="nsew")
        scroller = Scrolling(chk, look, PANEL, px(14), px(10))
        scroller.pack(fill="both", expand=True)
        self.checks_frame = scroller.body
        act = card(bottom, look)
        act.grid(row=1, column=1, sticky="nsew", padx=(px(14), 0))
        self.log = tk.Text(act, bg=PANEL, fg=MUTED, font=look.f["small"], bd=0, highlightthickness=0, wrap="word",
                           height=6, width=30, padx=px(12), pady=px(10), state="disabled", cursor="arrow",
                           spacing3=px(3))
        self.log.pack(fill="both", expand=True)
        for tone, color in TONES.items():
            self.log.tag_configure(tone, foreground=color)
        self.log.tag_configure("time", foreground=FAINT)

        # footer
        foot = tk.Frame(outer, bg=BG)
        foot.grid(row=5, column=0, sticky="ew", pady=(px(10), 0))
        self.footer = label(foot, "", look.f["small"], FAINT, anchor="w")
        self.footer.pack(side="left")
        label(foot, f"F4Multiplayer-Setup {__version__}", look.f["small"], FAINT).pack(side="right")

    # -- background work ---------------------------------------------------------------------------------

    def start(self):
        self.say(f"Game folder: {self.settings.game_dir}")
        self.refresh()
        self.check_updates()
        self.root.after(80, self._pump)
        self.root.after(2500, self._poll_downloads)
        self._poll_game()

    def run_bg(self, work: Callable[[], object], done: Callable[[object], None],
               failed: Optional[Callable[[Exception], None]] = None):
        def runner():
            try:
                self.q.put(("done", done, work()))
            except Exception as e:                           # shown to the user, never lost in a thread
                self.q.put(("done", failed or self._failed, e))
        threading.Thread(target=runner, daemon=True).start()

    def _pump(self):
        try:
            while True:
                kind, a, b = self.q.get_nowait()
                if kind == "done":
                    a(b)
                elif kind == "say":
                    self.say(a, b)
                elif kind == "progress":
                    self.progress.configure(value=(a * 100 // b) if b else 0)
        except queue.Empty:
            pass
        self.root.after(80, self._pump)

    def _failed(self, e: Exception):
        self.busy = None
        self.say(str(e) or type(e).__name__, "bad")
        self.refresh()

    def say(self, text: str, tone: str = ""):
        self.busy_detail = text
        self.log.configure(state="normal")
        self.log.insert("end", time.strftime("%H:%M  "), "time")
        self.log.insert("end", text + "\n", tone or ())
        self.log.see("end")
        self.log.configure(state="disabled")
        if self.busy:
            self.detail.configure(text=text)

    def say_bg(self, text: str, tone: str = ""):
        self.q.put(("say", text, tone))

    # -- status ------------------------------------------------------------------------------------------

    def refresh(self):
        """Looks at the game folder again (fast) and redraws."""
        try:
            self.status = core.build_status(self.settings, self.remote)
        except Exception as e:
            self.say(f"Couldn't read the game folder: {e}", "bad")
            return
        if self.status.settings_changed and self.can_save:
            settingsmod.save(self.settings)
        self.render()

    def check_updates(self):
        if self.checking or self.busy:
            return
        self.checking = True
        self.render()

        def done(remote):
            self.checking = False
            if isinstance(remote, Exception):
                remote = core.Remote(errors=[str(remote)], at=time.time())
            self.remote = remote if remote.ok or self.remote is None else self.remote
            for err in remote.errors:
                self.say(f"Couldn't check: {err}", "warn")
            if remote.app_update:
                self.say(f"Launcher {remote.app_update.version} is out (you have {__version__}): "
                         f"click Launcher {remote.app_update.version}, top right.", "info")
            elif remote.app_error and remote.ok:
                self.say(f"Couldn't check for a launcher update: {remote.app_error}")
            self.refresh()
            if remote.ok:
                n = len(self.status.updates)
                self.say("Everything is up to date." if not n else
                         f"{n} update{'s' if n != 1 else ''} available: " +
                         ", ".join(m.mod.name for m in self.status.updates), "ok" if not n else "warn")
        self.run_bg(self.fetch_remote, done, done)

    def _poll_downloads(self):
        st = self.status
        if st and not self.busy:
            folder = Path(self.settings.downloads_dir) if self.settings.downloads_dir else steam.downloads_dir()
            found = False
            for m in st.updates:
                if not m.asset and not m.archive:
                    hit = installer.find_download(m.mod, m.nexus_file, folder)
                    if hit:
                        m.archive, found = hit, True
                        self.say(f"Found {hit.name} in Downloads: {m.mod.name} is ready to install.", "ok")
            if found:
                self.dismissed = False
                self.render()
        self.root.after(2500, self._poll_downloads)

    def _poll_game(self):
        def done(running):
            if isinstance(running, Exception):
                running = False
            was, self.game_running = self.game_running, bool(running)
            if running:
                self.starting_until = 0
            if was != self.game_running:
                self.say("Fallout 4 is running." if running else "Fallout 4 closed.")
                if not running:
                    self.refresh()                   # a crash log may have appeared
                else:
                    self.render()
            elif self.starting_until and time.time() > self.starting_until:
                self.starting_until = 0
                self.render()
            self.root.after(4000, self._poll_game)
        self.run_bg(self.is_running_fn, done, done)

    def _how(self, mod_id: str) -> str:
        if not self.status:
            return ""
        inst = self.status.by_id(mod_id).installed
        return {"file": "Read from the installed file.",
                "date": "The file doesn't say its version. Matched by its build date against the files on Nexus.",
                "recorded": "The file doesn't say its version. Recorded when it was installed or chosen.",
                }.get(inst.how, "" if not inst.present else "The file doesn't say its version.")

    # -- drawing -----------------------------------------------------------------------------------------

    def render(self):
        st = self.status
        if not st:
            return
        px, look = self.look.px, self.look
        self.subtitle.configure(text=f"Fallout 4 {st.game.version or '?'}   ·   {st.game.dir}")
        self.check_btn.configure(state="disabled" if (self.checking or self.busy) else "normal",
                                 text="Checking…" if self.checking else "Check again")
        app = self.remote.app_update if self.remote else None
        if app:
            self.app_btn.configure(text=f"↑  Launcher {app.version}", state="disabled" if self.busy else "normal")
            self.app_btn.grid()
        else:
            self.app_btn.grid_remove()

        # mods
        for m in st.mods:
            row = self.rows[m.mod.id]
            tone = {"ok": OK, "update": WARN, "missing": BAD, "unknown": WARN, "newer": INFO, "unchecked": FAINT}[m.state]
            row["dot"].configure(fg=tone)
            inst = versions.pretty(m.installed.version) if m.installed.present else "not installed"
            row["inst"].configure(text=inst if m.installed.version or not m.installed.present else "unknown",
                                  fg=TEXT if m.state in ("update", "missing", "unknown") else MUTED)
            changing = m.state in ("update", "missing")
            row["arrow"].configure(text="→" if changing else "")
            row["latest"].configure(text=versions.pretty(m.latest) if m.latest else ("…" if self.checking else "-"),
                                    fg=WARN if changing else MUTED, font=look.f["bold"] if changing else look.f["body"])
            row["date"].configure(text=time.strftime("%d %b %Y", time.localtime(m.latest_date)).lstrip("0")
                                  if m.latest_date else "")
            for w in row["action"].winfo_children():
                w.destroy()
            self._row_action(row["action"], m)

        self._render_banner()
        self._render_play()
        self._render_checks()

        if self.checking:
            foot = "Checking Nexus Mods and GitHub…"
        elif self.remote and self.remote.ok:
            foot = "Checked " + time.strftime("%H:%M", time.localtime(self.remote.at)) + " against Nexus Mods and GitHub"
            if self.remote.errors:
                foot += " (partly: see Activity)"
        else:
            foot = "Not checked: showing what's installed"
        self.footer.configure(text=foot)

    def _row_action(self, parent, m: core.ModStatus):
        look, off = self.look, "disabled" if (self.busy or self.game_running) else "normal"
        if m.state in ("update", "missing"):
            word = "Update" if m.state == "update" else "Install"
            if m.can_install:
                b = ttk.Button(parent, text=word, style="Accent.TButton", state=off, command=lambda: self.install([m]))
                Tooltip(b, lambda: ("Downloads the release from GitHub and checks its checksum." if m.asset
                                    else f"Installs {m.archive.name} from your Downloads folder."), look)
            else:
                b = ttk.Button(parent, text="Get from Nexus", state=off, command=lambda: self._get_from_nexus(m))
                Tooltip(b, lambda: "Opens the mod's Files page. Use Manual download there; the file is picked up "
                                   "from your Downloads folder and this button becomes Install.", look)
            b.pack(side="right")
        elif m.state == "unknown":
            ttk.Button(parent, text="Which version?", state=off, command=lambda: self._pick_version(m)).pack(side="right")
        else:
            text, fg = {"ok": ("Up to date", MUTED), "newer": ("Newer than Nexus", INFO),
                        "unchecked": ("", FAINT)}[m.state]
            label(parent, text, look.f["small"], fg).pack(side="right", pady=look.px(5))

    def _banner(self):
        """(tone, headline, detail, [(button text, command, style)])"""
        st = self.status
        ups = st.updates
        if self.busy:
            return "info", self.busy, self.busy_detail, []
        if st.blockers:
            return ("bad", "The game needs attention before it will run right",
                    "  ·  ".join(b.title for b in st.blockers) + "\nSee Game checks and the mod list below.", [])
        if ups:
            ready = [m for m in ups if m.can_install]
            manual = [m for m in ups if not m.can_install]
            lines = "   ·   ".join(f"{m.mod.name}  {versions.pretty(m.installed.version) if m.installed.present else 'not installed'}"
                                   f" → {versions.pretty(m.latest)}" for m in ups)
            if any(m.mod.id == "f4mp" for m in ups):
                lines += "\nEveryone in a co-op session needs the same F4Multiplayer version."
            if manual:
                lines += ("\nNeeds a download from Nexus first: " + ", ".join(m.mod.name for m in manual)
                          + ". Use Get from Nexus in its row.")
            n = len(ups)
            buttons = []
            if ready:
                buttons.append((f"Install update{'s' if len(ready) != 1 else ''}", lambda: self.install(ready), "Accent.TButton"))
            if self.dismissed:
                return "warn", f"Ready to play  ·  {n} update{'s' if n != 1 else ''} waiting", lines, buttons
            if ready:
                buttons.append(("Not now", self._dismiss, "TButton"))
            q = "Install it now?" if n == 1 else "Install them now?"
            return "warn", f"{n} update{'s' if n != 1 else ''} available. {q if ready else ''}".strip(), lines, buttons
        unknown = [m for m in st.mods if m.state == "unknown"]
        if self.checking and not self.remote:
            return "info", "Checking for updates…", "Asking Nexus Mods and GitHub what's newest.", []
        if not (self.remote and self.remote.ok):
            why = "; ".join(self.remote.errors) if self.remote and self.remote.errors else "No answer."
            return ("warn", "Couldn't check for updates", why + "\nYou can still play with what's installed.",
                    [("Try again", self.check_updates, "TButton")])
        if unknown:
            return ("warn", "One installed version couldn't be worked out",
                    ", ".join(m.mod.name for m in unknown) + ": use Which version? in its row.", [])
        if st.problems:
            n = len(st.problems)
            return ("warn", f"Ready to play, with {n} thing{'s' if n != 1 else ''} to look at",
                    "  ·  ".join(c.title for c in st.problems), [])
        return ("ok", "Everything is up to date",
                f"{len(st.mods)} mods current   ·   Fallout 4 {st.game.version}   ·   all game checks passed", [])

    def _render_banner(self):
        px = self.look.px
        tone, headline, detail, buttons = self._banner()
        self.stripe.configure(bg=TONES[tone])
        self.headline.configure(text=headline)
        self.detail.configure(text=detail)
        if self.busy:
            self.progress.grid(row=2, column=0, sticky="ew", pady=(px(10), 0))
        else:
            self.progress.grid_remove()
            self.progress.configure(value=0)
        for w in self.banner_buttons.winfo_children():
            w.destroy()
        for text, command, style in buttons:
            ttk.Button(self.banner_buttons, text=text, style=style, command=command).pack(side="left", padx=(0, px(8)))
        if buttons:
            self.banner_buttons.grid()
        else:
            self.banner_buttons.grid_remove()

    def _render_play(self):
        st = self.status
        if self.game_running:
            text, state, note, fg = "RUNNING", "disabled", "Fallout 4 is running", MUTED
        elif self.starting_until:
            text, state, note, fg = "STARTING…", "disabled", "Waiting for the game", MUTED
        elif self.busy:
            text, state, note, fg = "▶   PLAY", "disabled", "Installing first…", MUTED
        elif st.blockers:
            text, state, note, fg = "▶   PLAY", "normal", "Needs attention first", BAD
        else:
            via = "through Steam, with F4SE" if any(c.id == "swap" and c.state == "ok" for c in st.checks) \
                else "with the F4SE loader"
            text, state, note, fg = "▶   PLAY", "normal", f"Starts {via}", MUTED
        self.play_btn.configure(text=text, state=state)
        self.play_note.configure(text=note, fg=fg)

    def _render_checks(self):
        look, px, frame = self.look, self.look.px, self.checks_frame
        for w in frame.winfo_children():
            w.destroy()
        frame.columnconfigure(1, weight=1)
        order = {"bad": 0, "warn": 1, "info": 2}
        shown = sorted((c for c in self.status.checks if c.state != "ok"), key=lambda c: order[c.state])
        passed = [c for c in self.status.checks if c.state == "ok"]
        r = 0
        for c in shown:
            mark = {"bad": "✕", "warn": "!", "info": "i"}[c.state]
            label(frame, mark, look.f["bold"], TONES[c.state], width=2).grid(row=r, column=0, sticky="n", pady=(px(1), 0))
            text = tk.Frame(frame, bg=PANEL)
            text.grid(row=r, column=1, sticky="ew", pady=(0, px(8)))
            label(text, c.title, look.f["bold"], anchor="w").pack(fill="x")
            if c.detail:
                d = label(text, c.detail, look.f["small"], MUTED, anchor="w", justify="left")
                d.pack(fill="x")
                wrap_to_width(d)
            if c.fix:
                ttk.Button(frame, text=c.fix_label, state="disabled" if self.busy else "normal",
                           command=lambda c=c: self.fix(c)).grid(row=r, column=2, sticky="ne", padx=(px(8), 0))
            r += 1
        if passed:
            head = f"{len(passed)} passed" if shown else f"All {len(passed)} checks passed"
            label(frame, head, look.f["bold"], OK, anchor="w").grid(row=r, column=0, columnspan=3, sticky="w")
            cols = tk.Frame(frame, bg=PANEL)
            cols.grid(row=r + 1, column=0, columnspan=3, sticky="ew", pady=(px(4), 0))
            cols.columnconfigure(0, weight=1, uniform="p")
            cols.columnconfigure(1, weight=1, uniform="p")
            half = (len(passed) + 1) // 2
            for i, c in enumerate(passed):
                cell = tk.Frame(cols, bg=PANEL)
                cell.grid(row=i % half, column=i // half, sticky="w", pady=px(1))
                label(cell, "✓", look.f["small"], OK).pack(side="left", padx=(0, px(6)))
                label(cell, c.title, look.f["small"], MUTED, anchor="w").pack(side="left")

    # -- actions -----------------------------------------------------------------------------------------

    def _dismiss(self):
        self.dismissed = True
        self.render()

    def _get_from_nexus(self, m: core.ModStatus):
        gamemod.open_url(sources.nexus_files_url(m.mod.nexus_id))
        self.say(f"Opened {m.mod.name} on Nexus. Download \"{m.nexus_file.name if m.nexus_file else m.mod.name}\" "
                 f"with Manual download; it will be picked up from Downloads.")

    def _pick_version(self, m: core.ModStatus):
        var = tk.StringVar(value=(m.installed.candidates or [m.latest or ""])[0])

        def build(frame, dialog):
            ttk.Combobox(frame, textvariable=var, values=m.installed.candidates, width=24).pack(anchor="w")
        d = Dialog(self.root, self.look, m.mod.name, f"Which version of {m.mod.name} is installed?",
                   "Its files don't say, and their dates didn't settle it. Pick the version of the file you "
                   "downloaded. If you're not sure, pick the oldest one: the app will then offer the update.",
                   ok="Save", build=build)
        if d.show() and var.get().strip():
            modlist.record_version(self.settings, m.mod, self.status.game, var.get().strip())
            if self.can_save:
                settingsmod.save(self.settings)
            self.refresh()

    def install(self, items: list, archive: Optional[Path] = None):
        if self.busy or not items:
            return
        st = self.status
        lines, notes, nexus = [], [], False
        for m in items:
            src = archive.name if archive else ("GitHub release, checksum verified" if m.asset else m.archive.name)
            nexus = nexus or not m.asset or bool(archive)
            was = versions.pretty(m.installed.version) if m.installed.present else "not installed"
            lines.append(f"{m.mod.name}:  {was}  →  {versions.pretty(m.latest) if not archive else 'the chosen file'}   ({src})")
            if m.release and m.release.notes and not archive:
                notes.append(f"What's new in {m.mod.name} {m.release.version}\n\n{m.release.notes}")
        text = "\n".join(lines) + "\n\nReplaced files are backed up in local/backups, and your own settings files (.ini, .toml) are kept."
        if nexus:
            text += f"\nCheck on the mod's page that this version supports Fallout 4 {st.game.version}."
        if any(m.mod.id == "f4mp" for m in items):
            text += "\nEveryone in a co-op session needs the same F4Multiplayer version."
        title = "Install update" + ("s" if len(items) != 1 else "")
        head = f"Install {len(items)} updates?" if len(items) != 1 else f"Install {items[0].mod.name}?"
        if not Dialog(self.root, self.look, title, head, text, "\n\n\n".join(notes), ok="Install", tone="warn").show():
            return

        self.busy = "Installing…"
        self.dismissed = False
        self.render()

        def work():
            results = []
            for m in items:
                self.q.put(("progress", 0, 0))
                try:
                    msg = core.install(m, st, self.settings, self.say_bg,
                                       lambda done, total: self.q.put(("progress", done, total)), archive)
                    results.append((msg, "ok"))
                except core.ActionError as e:
                    results.append((f"{m.mod.name}: {e}", "bad"))
            return results

        def done(results):
            self.busy = None
            for msg, tone in results:
                self.say(msg, tone)
            if st.settings_changed and self.can_save:
                settingsmod.save(self.settings)
            self.refresh()
            failed = [msg for msg, tone in results if tone == "bad"]
            if failed:
                Dialog(self.root, self.look, "Install", "Not everything was installed",
                       "\n\n".join(failed), cancel=None, tone="bad").show()
        self.run_bg(work, done)

    def install_from_file(self):
        if self.busy:
            return
        folder = self.settings.downloads_dir or str(steam.downloads_dir())
        name = filedialog.askopenfilename(parent=self.root, initialdir=folder, title="Choose a mod archive",
                                          filetypes=[("Mod archives", "*.zip *.7z *.rar"), ("All files", "*.*")])
        if not name:
            return
        archive = Path(name)
        self.busy = "Looking at the archive…"
        self.render()

        def done(found):
            self.busy = None
            self.render()
            if isinstance(found, Exception) or found is None:
                reason = str(found) if found else "It isn't one of the mods in this setup's list."
                Dialog(self.root, self.look, "Install from a file", "That archive can't be installed here",
                       reason, cancel=None, tone="bad").show()
            else:
                self.install([found], archive)
        self.run_bg(lambda: core.identify(archive, self.status), done, done)

    def fix(self, c):
        if c.id == "swap" and c.state in ("info", "bad"):
            if not Dialog(self.root, self.look, "Launcher swap", "Make Steam's Play button start F4SE?",
                          "Fallout4Launcher.exe is renamed to Fallout4Launcher.original.exe and a copy of the F4SE "
                          "loader takes its place. Steam's Play button and invites from friends then start the "
                          "game with mods.\n\nSide effects: the vanilla launcher's Options window is gone, and "
                          "every Steam update or file check undoes this (the app offers to redo it).",
                          ok="Set up").show():
                return
        try:
            self.say(core.fix(c.fix, self.status), "ok")
        except core.ActionError as e:
            self.say(str(e), "bad")
            Dialog(self.root, self.look, "Fix", "That didn't work", str(e), cancel=None, tone="bad").show()
        self.refresh()

    def play(self):
        st = self.status
        if st.blockers:
            if not Dialog(self.root, self.look, "Play", "Start the game anyway?",
                          "It probably won't run right:\n\n" + "\n".join("•  " + b.title for b in st.blockers),
                          ok="Start anyway", tone="bad").show():
                return
        try:
            self.say(core.play(st), "ok")
            self.starting_until = time.time() + 45
        except core.ActionError as e:
            self.say(str(e), "bad")
        self.render()

    def backup_saves(self):
        n, size = gamemod.saves_size(self.status.dirs)
        if not n:
            self.say("There are no saves to back up.")
            return
        if not Dialog(self.root, self.look, "Back up saves", "Back up your saves now?",
                      f"{n} files, {size / 1048576:.0f} MB, zipped into local/backups/saves. The newest "
                      f"{gamemod.KEEP_SAVE_BACKUPS} backups are kept.", ok="Back up").show():
            return
        self.busy = "Backing up saves…"
        self.render()

        def done(path):
            self.busy = None
            if isinstance(path, Exception):
                self.say(f"Backup failed: {path}", "bad")
            else:
                self.say(f"Saves backed up to {path.name}.", "ok")
            self.render()
        self.run_bg(lambda: gamemod.backup_saves(self.status.dirs, core.BACKUPS_DIR), done, done)

    def update_launcher(self):
        u = self.remote.app_update if self.remote else None
        if not u or self.busy:
            return
        notes = f"What's new in {u.version}\n\n{u.notes}" if u.notes else ""
        if selfupdate.is_git_checkout(settingsmod.REPO_ROOT):
            if Dialog(self.root, self.look, "Launcher update", f"Launcher {u.version} is out",
                      f"You have {__version__}. This copy is a git clone, so it's updated with git: run git pull in "
                      f"{settingsmod.REPO_ROOT}, then start the launcher again.", notes,
                      ok="Open release page", cancel="Close", tone="info").show():
                gamemod.open_url(u.page)
            return
        if not Dialog(self.root, self.look, "Launcher update", f"Update the launcher to {u.version}?",
                      f"You have {__version__}. This downloads the release from GitHub, replaces the launcher's files "
                      "and restarts it. Your settings, backups and log in local/ stay as they are, and the old files "
                      "are backed up in local/backups/launcher.", notes, ok="Update and restart").show():
            return
        self.busy = "Updating the launcher…"
        self.dismissed = False
        self.render()

        def work():
            self.q.put(("progress", 0, 0))
            return core.update_launcher(u, self.say_bg, lambda done, total: self.q.put(("progress", done, total)))

        def done(msg):
            self.say(msg, "ok")
            try:
                selfupdate.restart(settingsmod.REPO_ROOT)
            except OSError as e:
                self.busy = None
                self.render()
                Dialog(self.root, self.look, "Launcher update", "Updated, but it couldn't restart itself",
                       f"{msg}\n\nClose this window and start the launcher again. ({e})", cancel=None,
                       tone="warn").show()
                self.root.destroy()
                return
            self.root.after(300, self.root.destroy)

        def failed(e):
            self.busy = None
            self.say(str(e), "bad")
            self.render()
            Dialog(self.root, self.look, "Launcher update", "The launcher wasn't updated", str(e), cancel=None,
                   tone="bad").show()
        self.run_bg(work, done, failed)

    def undo_install(self):
        backups = installer.list_backups(core.BACKUPS_DIR)
        if not backups:
            self.say("There's no install to undo.")
            return
        b = backups[0]
        if not Dialog(self.root, self.look, "Undo", f"Undo the last install of {b.get('name')}?",
                      f"Puts back version {b.get('from') or 'from before'} (installed {b.get('time', '')[:16].replace('T', ' ')}): "
                      f"{len(b.get('replaced', []))} files restored, {len(b.get('added', []))} removed.", ok="Undo",
                      tone="warn").show():
            return
        try:
            self.say(core.undo_last_install(self.status), "ok")
        except core.ActionError as e:
            self.say(str(e), "bad")
        self.refresh()

    def open_settings(self, headline="Settings", text="", highlight=()) -> bool:
        if not settings_dialog(self.root, self.look, self.settings, headline, text, highlight):
            return False
        self.can_save = True
        settingsmod.save(self.settings)
        self.say("Settings saved.", "ok")
        self.refresh()
        return True

    def _open(self, path):
        try:
            gamemod.open_path(path)
        except OSError as e:
            self.say(str(e), "warn")

    def _more_menu(self):
        st = self.status
        m = tk.Menu(self.root, tearoff=0, bg=RAISED, fg=TEXT, activebackground=OK, activeforeground=ON_ACCENT,
                    bd=0, relief="flat", font=self.look.f["body"], disabledforeground=FAINT)
        busy = "disabled" if self.busy else "normal"
        m.add_command(label="Open game folder", command=lambda: self._open(st.game.dir))
        m.add_command(label="Open logs folder", command=lambda: self._open(st.dirs.f4se_logs))
        m.add_command(label="Open saves folder", command=lambda: self._open(st.dirs.saves))
        m.add_command(label="Open backups folder", command=lambda: self._open(core.BACKUPS_DIR))
        m.add_separator()
        m.add_command(label="Back up saves now…", command=self.backup_saves, state=busy)
        m.add_command(label="Install a mod from a file…", command=self.install_from_file, state=busy)
        m.add_command(label="Undo last mod install…", command=self.undo_install, state=busy)
        m.add_separator()
        m.add_command(label="F4Multiplayer's own guide",
                      command=lambda: self._open(steam.resolve_ci(st.game.dir, "Data/F4Multiplayer/INSTALL.md")))
        m.add_command(label="Setup guide (this project)", command=lambda: self._open(settingsmod.REPO_ROOT / "docs" / "setup.md"))
        m.add_separator()
        m.add_command(label="Settings…", command=self.open_settings, state=busy)
        b = self.more_btn
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height() + self.look.px(2))

    def _close(self):
        if self.busy and not Dialog(self.root, self.look, "Quit", "Quit while it's still working?",
                                    "An install or backup is running. Quitting now can leave it half done.",
                                    ok="Quit anyway", tone="bad").show():
            return
        self.root.destroy()


# ---------------------------------------------------------------------------------------------------------
# start


def make_root() -> tk.Tk:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)      # crisp text on scaled displays
        except Exception:
            pass
    root = tk.Tk()
    root.withdraw()
    return root


def run() -> int:
    try:
        root = make_root()
    except tk.TclError as e:
        print(f"Can't open a window ({e}). Use the terminal mode instead: python f4m.py --check", file=sys.stderr)
        return 2
    look = Look(root)
    root.title(APP_TITLE)

    try:
        settings = settingsmod.load()
    except settingsmod.SettingsError as e:
        root.deiconify()
        Dialog(root, look, APP_TITLE, "The settings can't be used", str(e), cancel=None, tone="bad").show()
        return 2

    first = settings.loaded_schema == 0
    upgraded = 0 < settings.loaded_schema < settingsmod.SETTINGS_SCHEMA
    game_gone = not first and not steam.is_game_dir(settings.game_dir)
    if first or game_gone:
        found = steam.find_game()
        if found and (first or game_gone):
            settings.game_dir = str(found)

    app = App(root, settings, can_save=not first)
    w, h = look.px(940), look.px(800)
    x = (root.winfo_screenwidth() - w) // 2
    y = max(0, (root.winfo_screenheight() - h) // 2 - look.px(20))
    root.geometry(f"{w}x{min(h, root.winfo_screenheight() - look.px(90))}+{x}+{y}")
    root.deiconify()
    root.update()

    if first or upgraded or game_gone:
        if first:
            head = "Welcome. Check these two folders"
            text = ("Found Fallout 4 through Steam." if steam.is_game_dir(settings.game_dir) else
                    "Fallout 4 wasn't found through Steam: choose its folder.") + \
                   " These settings stay on this PC, in local/settings.json."
        elif game_gone:
            head = "The Fallout 4 folder has moved"
            text = "The saved folder no longer has Fallout4.exe. Check the folder below."
        else:
            head = "This version has new settings"
            text = "Check the ones marked NEW, then save."
        saved = app.open_settings(head, text, tuple(settings.to_confirm()) if upgraded else ())
        if not saved and not steam.is_game_dir(settings.game_dir):
            return 2
    app.start()
    root.mainloop()
    return 0
