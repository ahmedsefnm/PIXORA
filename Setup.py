#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PIXORA Setup  -  Made by div0ah
Installs PIXORA, the browser extension, and downloads everything it needs
(yt-dlp, VLC).
"""

import os
import ctypes
import hashlib
import hmac
import math
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.request
from tkinter import filedialog, ttk

APP_NAME = "PIXORA"
LEGACY_APP_NAME = "LinkToVLC"
AUTHOR = "div0ah"
VERSION = "3.0.0"

YTDLP_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
VLC_LIST_URL = "https://get.videolan.org/vlc/last/win64/"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\PIXORA"
LEGACY_UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\LinkToVLC"

BG = "#0f1117"
PANEL = "#191b23"
FIELD = "#1f2330"
EDGE = "#30303a"
FG = "#e6e8ef"
MUTED = "#8b91a5"
ACCENT = "#7c5cff"
ACCENT_HOVER = "#9279ff"
GOOD = "#3ddc97"
BAD = "#ff5c7a"

NO_WINDOW = 0x08000000


def process_running_at(executable):
    """Check one exact executable path; never stop processes by name."""
    target = os.path.normcase(os.path.abspath(executable)).replace("'", "''")
    script = (f"$target='{target}'; $name=[IO.Path]::GetFileName($target); "
              "$found=Get-CimInstance Win32_Process -Filter \"Name='$name'\" | "
              "Where-Object { $_.ExecutablePath -and ([IO.Path]::GetFullPath($_.ExecutablePath) -ieq $target) }; "
              "if($found){'yes'}else{'no'}")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW)
    if result.returncode != 0:
        raise RuntimeError("Could not safely check whether PIXORA is still running. Close it and retry.")
    return result.stdout.strip().lower() == "yes"


def resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def find_vlc():
    for p in (r"C:\Program Files\VideoLAN\VLC\vlc.exe",
              r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe"):
        if os.path.isfile(p):
            return p
    return shutil.which("vlc") or ""


def ps(script):
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True, text=True, creationflags=NO_WINDOW)


def _mix_color(first, second, amount):
    """Blend two Tk colors without relying on platform theme support."""
    amount = max(0.0, min(1.0, amount))
    a = tuple(int(first[i:i + 2], 16) for i in (1, 3, 5))
    b = tuple(int(second[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b))


def _rounded_points(x1, y1, x2, y2, radius=10):
    radius = max(2, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = []
    for cx, cy, start in ((x2 - radius, y1 + radius, -90),
                          (x2 - radius, y2 - radius, 0),
                          (x1 + radius, y2 - radius, 90),
                          (x1 + radius, y1 + radius, 180)):
        for step in range(7):
            angle = math.radians(start + step * 15)
            points.extend((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return points


class RoundedPanel(tk.Frame):
    """A lightweight panel with a curved canvas outline and inset content."""
    def __init__(self, parent, bg=PANEL, border=EDGE, radius=14, inset=8):
        self.panel_bg = bg
        self.border = border
        self.radius = radius
        self.inset = inset
        outside = parent.cget("bg")
        super().__init__(parent, bg=outside, bd=0, highlightthickness=0)
        self.canvas = tk.Canvas(self, bg=outside, bd=0, highlightthickness=0)
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.surface = tk.Frame(self, bg=bg, bd=0, highlightthickness=0)
        self.surface.pack(fill="both", expand=True, padx=inset, pady=inset)
        self.bind("<Configure>", self._paint, add="+")

    def _paint(self, _event=None):
        if not self.winfo_exists():
            return
        width, height = self.winfo_width(), self.winfo_height()
        if width < 4 or height < 4:
            return
        self.canvas.delete("panel")
        self.canvas.create_polygon(_rounded_points(1, 1, width - 1, height - 1, self.radius),
                                  smooth=True, splinesteps=20, fill=self.panel_bg,
                                  outline=self.border, width=1, tags="panel")


class RoundedProgressBar(tk.Canvas):
    """Borderless pill track with a rounded PIXORA progress fill."""
    def __init__(self, parent, maximum=100, height=10):
        self.maximum = maximum
        self.value = 0
        super().__init__(parent, height=height, bg=parent.cget("bg"),
                         bd=0, highlightthickness=0)
        self.bind("<Configure>", self._draw)
        self._draw()

    def configure(self, cnf=None, **kwargs):
        if isinstance(cnf, dict):
            kwargs = {**cnf, **kwargs}
            cnf = None
        value = kwargs.pop("value", None)
        maximum = kwargs.pop("maximum", None)
        if maximum is not None:
            self.maximum = max(1, float(maximum))
        if value is not None:
            self.value = max(0.0, min(float(value), self.maximum))
        result = super().configure(cnf, **kwargs) if cnf is not None else super().configure(**kwargs)
        self._draw()
        return result

    config = configure

    def _draw(self, _event=None):
        if not self.winfo_exists():
            return
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 8 or height < 5:
            return
        left, top, right, bottom = 1, 2, width - 1, height - 2
        radius = max(2, (bottom - top) / 2)
        track = _rounded_points(left, top, right, bottom, radius)
        self.create_polygon(track, smooth=True, splinesteps=18, fill=FIELD, outline="")
        ratio = max(0.0, min(1.0, self.value / self.maximum))
        fill_right = left + (right - left) * ratio
        if ratio > 0:
            if fill_right - left < radius * 2:
                fill_right = left + radius * 2
            fill = _rounded_points(left, top, min(right, fill_right), bottom,
                                   min(radius, (fill_right - left) / 2))
            self.create_polygon(fill, smooth=True, splinesteps=18, fill=ACCENT, outline="")


class AnimatedButton(tk.Canvas):
    """Rounded PIXORA button with a short eased hover transition."""
    def __init__(self, parent, text, command, primary=False, height=50):
        self.primary = primary
        self.label = text
        self.command = command
        self.enabled = True
        self.hovered = False
        self._from = 0.0
        self._target = 0.0
        self._started = time.monotonic()
        super().__init__(parent, height=height, bg=parent.cget("bg"),
                         highlightthickness=0, bd=0, cursor="hand2")
        self.bind("<Configure>", self._draw)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonRelease-1>", self._click)
        self._draw()

    def _set_hover(self, value):
        if self.hovered != value and self.enabled:
            self._from = self._progress()
            self._target = 1.0 if value else 0.0
            self._started = time.monotonic()
            self.hovered = value
            self._draw()

    def _progress(self):
        part = min(1.0, (time.monotonic() - self._started) / 0.16)
        part = 1 - (1 - part) ** 3
        return self._from + (self._target - self._from) * part

    def _enter(self, _event):
        self._set_hover(True)

    def _leave(self, _event):
        self._set_hover(False)

    def _click(self, event):
        if self.enabled and 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self.command()

    def _draw(self, _event=None):
        if not self.winfo_exists():
            return
        self.delete("all")
        width, height = max(1, self.winfo_width()), max(1, self.winfo_height())
        blend = self._progress()
        if self.primary:
            base, over = ACCENT, ACCENT_HOVER
            text_color = "#ffffff"
            border = ACCENT
        else:
            base, over = FIELD, "#2b2d3b"
            text_color = FG
            border = EDGE
        fill = _mix_color(base, over, blend) if self.enabled else FIELD
        if not self.enabled:
            text_color = MUTED
        points = _rounded_points(1, 1, width - 1, height - 1, 14)
        self.create_polygon(points, smooth=True, splinesteps=24, fill=fill,
                            outline=border, width=1)
        if self.label:
            self.create_text(width / 2, height / 2, text=self.label,
                             fill=text_color, font=("Segoe UI", 11, "bold" if self.primary else "normal"))
        if abs(self._target - blend) > 0.01:
            self.after(16, self._draw)

    def configure(self, cnf=None, **kwargs):
        if isinstance(cnf, dict):
            kwargs = {**cnf, **kwargs}
            cnf = None
        if "text" in kwargs:
            self.label = kwargs.pop("text")
        if "style" in kwargs:
            self.primary = kwargs.pop("style") == "Accent.TButton"
        if "state" in kwargs:
            self.enabled = kwargs.pop("state") not in ("disabled", tk.DISABLED)
            self.configure(cursor="hand2" if self.enabled else "arrow")
        result = super().configure(cnf, **kwargs) if cnf is not None else super().configure(**kwargs)
        self._draw()
        return result

    config = configure

    def state(self, flags=None):
        if flags is None:
            return () if self.enabled else ("disabled",)
        for flag in flags:
            if flag == "disabled":
                self.enabled = False
                self.configure(cursor="arrow")
            elif flag == "!disabled":
                self.enabled = True
                self.configure(cursor="hand2")
        self._draw()
        return self.state()


class AnimatedCheckbutton(tk.Frame):
    """A compact PIXORA checkbox with a drawn check and hover feedback."""
    def __init__(self, parent, text, variable):
        self.variable = variable
        self.enabled = True
        self.hovered = False
        self._started = time.monotonic()
        self._from = 0.0
        self._target = 0.0
        self.label_text = text
        super().__init__(parent, bg=parent.cget("bg"), cursor="hand2")
        self.box = tk.Canvas(self, width=20, height=20, bg=parent.cget("bg"),
                             highlightthickness=0, bd=0, cursor="hand2")
        self.box.pack(side="left", padx=(2, 9), pady=5)
        self.label = tk.Label(self, text=text, bg=parent.cget("bg"), fg=FG,
                              font=("Segoe UI", 10), cursor="hand2", anchor="w")
        self.label.pack(side="left", fill="x", expand=True, pady=5)
        for widget in (self, self.box, self.label):
            widget.bind("<Enter>", self._enter)
            widget.bind("<Leave>", self._leave)
            widget.bind("<Button-1>", self._toggle)
        self._draw()

    def _enter(self, _event):
        self._from = self._hover_progress()
        self._target = 1.0
        self._started = time.monotonic()
        self.hovered = True
        self._draw()

    def _leave(self, _event):
        self._from = self._hover_progress()
        self._target = 0.0
        self._started = time.monotonic()
        self.hovered = False
        self._draw()

    def _hover_progress(self):
        part = min(1.0, (time.monotonic() - self._started) / 0.14)
        part = 1 - (1 - part) ** 3
        return self._from + (self._target - self._from) * part

    def _toggle(self, _event=None):
        if self.enabled:
            self.variable.set(not self.variable.get())
            self._draw()

    def _draw(self):
        if not self.winfo_exists():
            return
        self.box.delete("all")
        checked = bool(self.variable.get())
        color = ACCENT if checked else _mix_color(EDGE, "#6d6687", self._hover_progress())
        if not self.enabled:
            color = FIELD
        points = _rounded_points(1, 1, 19, 19, 5)
        self.box.create_polygon(points, smooth=True, splinesteps=16,
                                fill=ACCENT if checked else BG,
                                outline=color, width=1.6)
        if checked:
            self.box.create_line(5, 10, 8, 13, 14, 7, fill="white", width=2.1,
                                 capstyle="round", joinstyle="round")
        if abs(self._target - self._hover_progress()) > 0.01:
            self.after(16, self._draw)

    def state(self, flags=None):
        if flags is None:
            return () if self.enabled else ("disabled",)
        for flag in flags:
            if flag == "disabled":
                self.enabled = False
            elif flag == "!disabled":
                self.enabled = True
        self.configure(cursor="hand2" if self.enabled else "arrow")
        self._draw()
        return self.state()


class Setup(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} Setup")
        self.geometry("900x650")
        self.minsize(820, 560)
        self.resizable(True, True)
        self.configure(bg=BG)
        try:
            self.iconbitmap(resource(os.path.join("assets", "app.ico")))
        except tk.TclError:
            pass

        local_data = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
        default_dir = os.path.join(local_data, APP_NAME)
        legacy_dir = os.path.join(local_data, LEGACY_APP_NAME)
        if os.path.isfile(os.path.join(legacy_dir, f"{LEGACY_APP_NAME}.exe")) and not os.path.isfile(os.path.join(default_dir, f"{APP_NAME}.exe")):
            default_dir = legacy_dir
        self.dir_var = tk.StringVar(value=default_dir)
        self.opt_desktop = tk.BooleanVar(value=True)
        self.opt_start = tk.BooleanVar(value=True)
        self.opt_vlc = tk.BooleanVar(value=True)
        self.opt_ext = tk.BooleanVar(value=True)
        self.opt_launch = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Ready")
        self.installing = False
        self.finished = False
        self.updating = False
        self.advanced_open = False
        self.q = queue.Queue()

        self._style()
        self._build()
        self.update_idletasks()
        self.geometry(f"+{max(0, (self.winfo_screenwidth() - self.winfo_width()) // 2)}+"
                      f"{max(0, (self.winfo_screenheight() - self.winfo_height()) // 2)}")
        try:
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        self.after(120, self._set_dark_titlebar)
        self.after(180, self._fade_in)
        self.after(180, self._animate_hero)
        self.after(100, self._pump)

    def _set_dark_titlebar(self):
        """Use the normal Windows frame with a dark caption and app icon."""
        try:
            user32 = ctypes.windll.user32
            user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            user32.GetAncestor.restype = ctypes.c_void_p
            hwnd = user32.GetAncestor(ctypes.c_void_p(self.winfo_id()), 2) or self.winfo_id()
            dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute
            dwm.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
            dwm.restype = ctypes.c_long
            dark = ctypes.c_int(1)
            # Attribute 19 is supported by older Windows 10 builds; 20 is the current value.
            for attribute in (19, 20):
                dwm(ctypes.c_void_p(hwnd), attribute, ctypes.byref(dark), ctypes.sizeof(dark))
            # Newer Windows versions can also match caption, border and caption text to PIXORA.
            for attribute, color in ((35, 0x17110f), (34, 0x3a3030), (36, 0xefe8e6)):
                color_ref = ctypes.c_int(color)
                dwm(ctypes.c_void_p(hwnd), attribute, ctypes.byref(color_ref), ctypes.sizeof(color_ref))
            corners = ctypes.c_int(2)
            dwm(ctypes.c_void_p(hwnd), 33, ctypes.byref(corners), ctypes.sizeof(corners))
        except (AttributeError, OSError, tk.TclError):
            pass

    def _fade_in(self, step=0):
        try:
            self.attributes("-alpha", min(1.0, step / 12))
        except tk.TclError:
            return
        if step < 12:
            self.after(18, self._fade_in, step + 1)

    def _animate_hero(self):
        if not hasattr(self, "hero_canvas") or not self.hero_canvas.winfo_exists():
            return
        canvas = self.hero_canvas
        width, height = max(canvas.winfo_width(), 200), max(canvas.winfo_height(), 70)
        elapsed = time.monotonic()
        canvas.delete("all")
        for i in range(18):
            x = 12 + ((i * 83 + elapsed * (4 + i % 5)) % max(1, width - 24))
            y = 15 + (height - 30) * (0.5 + 0.42 * math.sin(i * 1.71 + elapsed * 0.42))
            radius = 1.2 + (i % 3) * 0.55
            color = ("#302854", "#352c5b", "#292444")[i % 3]
            canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                               fill=color, outline="")
        cx, cy = width / 2, height / 2
        pulse = (math.sin(elapsed * 1.35) + 1) / 2
        length = 68 + pulse * 48
        canvas.create_text(cx, cy - 5, text="A smoother way to play your media",
                           fill=FG, font=("Segoe UI", 12, "bold"))
        canvas.create_line(cx - length / 2, cy + 20, cx + length / 2, cy + 20,
                           fill=ACCENT_HOVER, width=2, capstyle="round")
        self.after(40, self._animate_hero)

    # ---------- thread-safe UI queue ----------
    def ui(self, fn, *a):
        self.q.put((fn, a))

    def _pump(self):
        try:
            while True:
                fn, a = self.q.get_nowait()
                fn(*a)
        except queue.Empty:
            pass
        self.after(100, self._pump)

    # ---------- ui ----------
    def _style(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except Exception:
            pass
        s.configure("TFrame", background=BG)
        s.configure("TLabel", background=BG, foreground=FG, font=("Segoe UI", 10))
        s.configure("TSeparator", background=EDGE)
        s.configure("Muted.TLabel", foreground=MUTED)
        s.configure("Title.TLabel", font=("Segoe UI", 22, "bold"))
        s.configure("TitleSmall.TLabel", font=("Segoe UI", 12, "bold"))
        s.configure("Advanced.TButton", background=BG, foreground=FG,
                    font=("Segoe UI", 10), padding=(4, 6), borderwidth=0)
        s.map("Advanced.TButton", background=[("active", BG)])
        s.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=FIELD,
                    borderwidth=0, thickness=7, pbarrelief="flat", troughrelief="flat")

    def _build(self):
        shell = tk.Frame(self, bg=BG, highlightthickness=1, highlightbackground=EDGE)
        shell.pack(fill="both", expand=True)
        workspace = tk.Frame(shell, bg=BG)
        workspace.pack(fill="both", expand=True)
        sidebar = tk.Frame(workspace, bg=PANEL, width=170)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        tk.Label(sidebar, text="INSTALLER", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold"), anchor="w").pack(fill="x", padx=22, pady=(25, 12))
        tk.Frame(sidebar, bg=ACCENT, height=3).pack(fill="x", padx=20, pady=(0, 17))
        sidebar_bottom = tk.Frame(sidebar, bg=PANEL)
        sidebar_bottom.pack(side="bottom", fill="x", padx=19, pady=17)
        tk.Label(sidebar_bottom, text=f"Version {VERSION}", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w")

        page = tk.Frame(workspace, bg=BG)
        page.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(page, bg=BG)
        self.body.pack(fill="both", expand=True, padx=20, pady=(16, 6))
        heading = tk.Frame(self.body, bg=BG)
        heading.pack(fill="x", pady=(0, 13))
        heading_text = tk.Frame(heading, bg=BG)
        heading_text.pack(side="left", fill="x", expand=True)
        self.page_title = ttk.Label(heading_text, text="Get started", style="Title.TLabel")
        self.page_title.pack(anchor="w")
        ttk.Label(heading_text, text="Select an action, then choose setup options.",
                  style="Muted.TLabel").pack(anchor="w", pady=(4, 0))
        self.status_lbl = ttk.Label(heading, textvariable=self.status, style="Muted.TLabel")
        self.status_lbl.pack(side="right", pady=(8, 0))

        self.hero_canvas = tk.Canvas(self.body, height=76, bg=BG,
                                     highlightthickness=0, bd=0)
        self.hero_canvas.pack(fill="x", pady=(0, 7))

        action_card = RoundedPanel(self.body, bg=PANEL, border=EDGE, radius=15, inset=8)
        action_card.pack(fill="x", pady=(0, 11))
        action_row = tk.Frame(action_card.surface, bg=PANEL)
        action_row.pack(fill="x", padx=4, pady=3)
        self.install_btn = AnimatedButton(action_row, "Install PIXORA", lambda: self.begin(False),
                                          primary=True, height=44)
        self.install_btn.pack(side="left", fill="x", expand=True, padx=5)
        self.update_btn = AnimatedButton(action_row, "Update PIXORA", lambda: self.begin(True),
                                         primary=False, height=44)
        self.update_btn.pack(side="left", fill="x", expand=True, padx=5)

        options_card = RoundedPanel(self.body, bg=PANEL, border=EDGE, radius=15, inset=8)
        options_card.pack(fill="x", pady=(0, 10))
        tk.Label(options_card.surface, text="Installation options", bg=PANEL, fg=FG,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=9, pady=(3, 4))
        options = tk.Frame(options_card.surface, bg=PANEL)
        options.pack(fill="x", padx=6, pady=(0, 5))
        option_vars = [
            ("Create desktop shortcut", self.opt_desktop),
            ("Pin to Start Menu", self.opt_start),
            ("Launch after installation", self.opt_launch),
            ("Install browser extension", self.opt_ext),
        ]
        self.checks = []
        for index, (text, variable) in enumerate(option_vars):
            options.grid_columnconfigure(index % 2, weight=1, uniform="options")
            check = AnimatedCheckbutton(options, text, variable)
            check.grid(row=index // 2, column=index % 2, sticky="ew",
                       padx=(2 if index % 2 == 0 else 14, 8), pady=5)
            self.checks.append(check)

        advanced_row = tk.Frame(self.body, bg=BG)
        advanced_row.pack(fill="x", pady=(0, 4))
        self.advanced_btn = ttk.Button(advanced_row, text="Advanced options",
                                       style="Advanced.TButton", command=self.toggle_advanced)
        self.advanced_btn.pack(side="left")
        self.advanced_frame = RoundedPanel(self.body, bg=PANEL, border=EDGE, radius=13, inset=8)
        advanced_inner = self.advanced_frame.surface
        advanced_inner.pack(fill="x", padx=13, pady=10)
        ttk.Label(advanced_inner, text="Install location", style="Muted.TLabel").pack(anchor="w", pady=(0, 4))
        path_row = tk.Frame(advanced_inner, bg=PANEL)
        path_row.pack(fill="x")
        self.dir_entry = tk.Entry(path_row, textvariable=self.dir_var, bg=FIELD, fg=FG,
                                  insertbackground=FG, relief="flat", font=("Segoe UI", 10),
                                  highlightthickness=1, highlightbackground=EDGE,
                                  highlightcolor=ACCENT)
        self.dir_entry.pack(side="left", fill="x", expand=True, ipady=6)
        self.browse_btn = AnimatedButton(path_row, "Browse", self.browse,
                                         primary=False, height=34)
        self.browse_btn.pack(side="left", padx=(8, 0))
        self.vlc_check = AnimatedCheckbutton(advanced_inner,
                                             "Install VLC if it is not installed", self.opt_vlc)
        self.vlc_check.pack(anchor="w", pady=(5, 0))
        self.checks.append(self.vlc_check)

        self.progress = RoundedProgressBar(page, maximum=100, height=10)
        self.progress.pack(fill="x", padx=25, pady=(0, 10))
        self.log = tk.Text(page, height=4, bg=FIELD, fg=MUTED, relief="flat",
                           font=("Consolas", 8), highlightthickness=1,
                           highlightbackground=EDGE, padx=9, pady=6,
                           state="disabled", wrap="word")
        self.log.pack(fill="x", padx=25, pady=(0, 6))
        self.log.pack_forget()

        footer = tk.Frame(page, bg=BG)
        footer.pack(fill="x", padx=23, pady=(0, 14))
        self._footer = footer
        tk.Frame(footer, bg=EDGE, height=1).pack(fill="x", pady=(0, 9))
        footer_buttons = tk.Frame(footer, bg=BG)
        footer_buttons.pack(fill="x")
        self.details_btn = ttk.Button(footer_buttons, text="Show details", style="Advanced.TButton",
                                      command=self.toggle_details)
        self.details_btn.pack(side="left", pady=(7, 0))
        self.close_btn = AnimatedButton(footer_buttons, "Cancel", self.destroy,
                                        primary=False, height=42)
        self.close_btn.pack(side="right", padx=(8, 0))

    def toggle_advanced(self):
        self.advanced_open = not self.advanced_open
        if self.advanced_open:
            self.advanced_frame.pack(fill="x", padx=0, pady=(2, 0))
            self.advanced_btn.configure(text="Hide advanced options")
        else:
            self.advanced_frame.pack_forget()
            self.advanced_btn.configure(text="Advanced options")

    def toggle_details(self):
        if self.log.winfo_manager():
            self.log.pack_forget()
            self.details_btn.configure(text="Show details")
        else:
            self.log.pack(fill="x", padx=28, pady=(4, 6), before=self._footer)
            self.details_btn.configure(text="Hide details")

    # ---------- helpers ----------
    def say(self, text, color=None):
        self.ui(self._say, text, color)

    def _say(self, text, color):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")
        self.status.set(text.splitlines()[0][:90])
        self.status_lbl.configure(foreground=color or MUTED)

    def set_progress(self, value):
        self.ui(lambda: self.progress.configure(value=value))

    def browse(self):
        p = filedialog.askdirectory(title="Choose install folder")
        if p:
            self.dir_var.set(os.path.join(p, APP_NAME) if os.path.basename(p) != APP_NAME else p)

    def download(self, url, dest, label, lo, hi, checksum_url="", asset_name=""):
        self.say(f"Downloading {label}...")
        expected = ""
        if checksum_url:
            check_req = urllib.request.Request(checksum_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(check_req, timeout=30) as response:
                manifest = response.read(1024 * 1024).decode("utf-8", "replace")
            for line in manifest.splitlines():
                parts = line.strip().split()
                if len(parts) >= 2 and len(parts[0]) == 64 and os.path.basename(parts[-1].lstrip("*")) == asset_name:
                    expected = parts[0].lower()
                    break
            if not expected:
                raise RuntimeError(f"The official checksum list did not contain {asset_name}")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        tmp = dest + ".part"
        digest = hashlib.sha256()
        try:
            with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                done = 0
                while True:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    f.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    if total:
                        self.set_progress(lo + (hi - lo) * done / total)
            if not os.path.getsize(tmp):
                raise RuntimeError(f"The {label} download was empty")
            if expected and not hmac.compare_digest(digest.hexdigest(), expected):
                raise RuntimeError(f"The {label} checksum did not match the official release list")
            os.replace(tmp, dest)
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        self.set_progress(hi)

    # ---------- install ----------
    def start(self):
        self.begin(False)

    def start_update(self):
        self.begin(True)

    def begin(self, update):
        if self.finished:
            self.destroy()
            return
        if self.installing:
            return
        self.installing = True
        self.updating = update
        for w in [self.install_btn, self.update_btn, self.close_btn, self.browse_btn,
                  self.advanced_btn, self.details_btn] + self.checks:
            w.state(["disabled"])
        self.dir_entry.configure(state="disabled")
        threading.Thread(target=self._run, args=(update,), daemon=True).start()

    def _run(self, update=False):
        target = self.dir_var.get().strip()
        try:
            os.makedirs(target, exist_ok=True)
            exe_dest = os.path.join(target, f"{APP_NAME}.exe")

            self.say("Updating application files..." if update else "Installing application files...")
            src = resource("native")
            runtime_src = resource(os.path.join("runtime", "PIXORARuntime.exe"))
            if not os.path.isfile(os.path.join(src, f"{APP_NAME}.exe")):
                raise RuntimeError("Installer is missing the native application")
            if not os.path.isfile(runtime_src):
                raise RuntimeError("Installer is missing its media runtime")
            local_data = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
            runtime_dest = os.path.join(local_data, "PIXORAData", "Runtime")
            runtime_exe = os.path.join(runtime_dest, "PIXORARuntime.exe")
            old_exe = os.path.join(target, f"{LEGACY_APP_NAME}.exe")
            old_backend = os.path.join(target, f"{LEGACY_APP_NAME}_Backend.exe")
            old_runtime = os.path.join(local_data, f"{LEGACY_APP_NAME}Data", "Runtime", f"{LEGACY_APP_NAME}Runtime.exe")
            for process_path in (exe_dest, runtime_exe, old_exe, old_backend, old_runtime):
                if os.path.isfile(process_path) and process_running_at(process_path):
                    raise RuntimeError("Close PIXORA and any older LinkToVLC windows before updating. No running app was stopped.")
            shutil.copytree(src, target, dirs_exist_ok=True)
            os.makedirs(runtime_dest, exist_ok=True)
            shutil.copy2(runtime_src, os.path.join(runtime_dest, "PIXORARuntime.exe"))
            for obsolete in (old_exe, old_backend):
                if os.path.isfile(obsolete):
                    os.remove(obsolete)
            old_runtime_dir = os.path.dirname(old_runtime)
            if os.path.isdir(old_runtime_dir):
                shutil.rmtree(old_runtime_dir)
            self.set_progress(6)

            ext_dest = os.path.join(target, "extension")
            if self.opt_ext.get() or update:
                self.say("Updating browser extension files..." if update else "Installing browser extension files...")
                ext_src = resource("extension")
                if not os.path.isdir(ext_src):
                    raise RuntimeError("Installer is missing the browser extension")
                if update:
                    stage = ext_dest + ".update-stage"
                    previous = ext_dest + ".update-previous"
                    shutil.rmtree(stage, ignore_errors=True)
                    shutil.rmtree(previous, ignore_errors=True)
                    shutil.copytree(ext_src, stage)
                    if os.path.isdir(ext_dest):
                        os.replace(ext_dest, previous)
                    try:
                        os.replace(stage, ext_dest)
                    except Exception:
                        if os.path.isdir(previous) and not os.path.exists(ext_dest):
                            os.replace(previous, ext_dest)
                        raise
                    shutil.rmtree(previous, ignore_errors=True)
                else:
                    shutil.copytree(ext_src, ext_dest, dirs_exist_ok=True)
            self.set_progress(10)

            tools_dir = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP_NAME, "bin")
            os.makedirs(tools_dir, exist_ok=True)
            self.download(YTDLP_URL, os.path.join(tools_dir, "yt-dlp.exe"), "yt-dlp", 10, 45,
                          "https://github.com/yt-dlp/yt-dlp/releases/latest/download/SHA2-256SUMS",
                          "yt-dlp.exe")

            if self.opt_vlc.get() and (not update or not find_vlc()):
                self.install_vlc()
            self.set_progress(90)

            self.write_uninstaller(target)
            if self.opt_desktop.get():
                self.shortcut("Desktop", exe_dest, target)
            if self.opt_start.get():
                self.shortcut("StartMenu", exe_dest, target)
            self.register(target, exe_dest)
            self.set_progress(100)

            self.say("Update complete. Reload PIXORA in your browser extensions to activate the new version."
                     if update else "Installation complete", GOOD)
            if update:
                self.say("Open chrome://extensions or edge://extensions and click Reload for PIXORA.")
            elif self.opt_ext.get():
                self.say("Extension: open chrome://extensions (or edge://extensions), turn on "
                         "Developer mode, click 'Load unpacked' and choose:\n" + ext_dest)
                try:
                    os.startfile(ext_dest)
                except Exception:
                    pass
            if self.opt_launch.get():
                subprocess.Popen([exe_dest], cwd=target)
            self.finished = True
            self.ui(self._finish_ui)
        except Exception as e:
            self.say("Failed: " + str(e)[:160], BAD)
            self.installing = False
            self.ui(self._fail_ui)

    def _finish_ui(self):
        self.installing = False
        self.close_btn.state(["!disabled"])
        self.close_btn.configure(text="Close")
        self.status.set("Completed")

    def _fail_ui(self):
        self.install_btn.state(["!disabled"])
        self.update_btn.state(["!disabled"])
        self.close_btn.state(["!disabled"])
        self.browse_btn.state(["!disabled"])
        self.advanced_btn.state(["!disabled"])
        self.details_btn.state(["!disabled"])
        for check in self.checks:
            check.state(["!disabled"])
        self.dir_entry.configure(state="normal")

    def install_vlc(self):
        if find_vlc():
            self.say("VLC already installed, skipping")
            self.set_progress(88)
            return
        if shutil.which("winget"):
            self.say("Installing VLC with winget (approve the Windows prompt)...")
            try:
                r = subprocess.run(
                    ["winget", "install", "-e", "--id", "VideoLAN.VLC", "--silent",
                     "--accept-package-agreements", "--accept-source-agreements"],
                    capture_output=True, text=True, timeout=900, creationflags=NO_WINDOW)
                if r.returncode == 0 and find_vlc():
                    self.say("VLC installed")
                    self.set_progress(88)
                    return
            except Exception:
                pass
        self.say("Looking up latest VLC...")
        req = urllib.request.Request(VLC_LIST_URL, headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
        names = re.findall(r"vlc-[\d.]+-win64\.exe", html)
        if not names:
            raise RuntimeError("Could not find the VLC download")
        name = sorted(set(names))[-1]
        tmp = os.path.join(tempfile.gettempdir(), name)
        self.download(VLC_LIST_URL + name, tmp, "VLC", 45, 80)
        self.say("Installing VLC (approve the Windows prompt)...")
        ps(f"Start-Process -FilePath '{tmp}' -ArgumentList '/S' -Verb RunAs -Wait")
        try:
            os.remove(tmp)
        except Exception:
            pass
        if not find_vlc():
            raise RuntimeError("VLC installation did not complete")
        self.say("VLC installed")
        self.set_progress(88)

    def shortcut(self, where, exe, workdir):
        folder = ("[Environment]::GetFolderPath('Desktop')" if where == "Desktop"
                  else "[Environment]::GetFolderPath('Programs')")
        self.say(f"Creating {where} shortcut...")
        ps(
            f"$d = {folder}; Remove-Item -LiteralPath (Join-Path $d '{LEGACY_APP_NAME}.lnk') -Force -ErrorAction SilentlyContinue; "
            f"$lnk = Join-Path $d '{APP_NAME}.lnk'; "
            "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk); "
            f"$s.TargetPath = '{exe}'; $s.WorkingDirectory = '{workdir}'; "
            f"$s.Description = '{APP_NAME} by {AUTHOR}'; $s.Save()"
        )

    def write_uninstaller(self, target):
        content = (
            "@echo off\r\n"
            'set "L2V_TARGET=%~dp0"\r\n'
            'powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$target=[IO.Path]::GetFullPath($env:L2V_TARGET); '
            f'$runtimeDir=Join-Path $env:LOCALAPPDATA \'{APP_NAME}Data\\Runtime\'; '
            f'$oldRuntimeDir=Join-Path $env:LOCALAPPDATA \'{LEGACY_APP_NAME}Data\\Runtime\'; '
            f'$expected=@((Join-Path $target \'{APP_NAME}.exe\'),(Join-Path $target \'{LEGACY_APP_NAME}.exe\'),(Join-Path $target \'{LEGACY_APP_NAME}_Backend.exe\'),(Join-Path $runtimeDir \'PIXORARuntime.exe\'),(Join-Path $oldRuntimeDir \'{LEGACY_APP_NAME}Runtime.exe\')); '
            '$busy=Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $expected -contains $_.ExecutablePath }; '
            'if($busy){Write-Host \'Close PIXORA before uninstalling. No running process was stopped.\'; Read-Host \'Press Enter to exit\'; exit 1}; '
            f'Remove-Item -LiteralPath ([Environment]::GetFolderPath(\'Desktop\') + \'\\{APP_NAME}.lnk\') -ErrorAction SilentlyContinue; '
            f'Remove-Item -LiteralPath ([Environment]::GetFolderPath(\'Desktop\') + \'\\{LEGACY_APP_NAME}.lnk\') -ErrorAction SilentlyContinue; '
            f'Remove-Item -LiteralPath $runtimeDir -Recurse -Force -ErrorAction SilentlyContinue; '
            f'Remove-Item -LiteralPath $oldRuntimeDir -Recurse -Force -ErrorAction SilentlyContinue; '
            f'Remove-Item -LiteralPath ([Environment]::GetFolderPath(\'Programs\') + \'\\{APP_NAME}.lnk\') -ErrorAction SilentlyContinue; '
            f'Remove-Item -LiteralPath ([Environment]::GetFolderPath(\'Programs\') + \'\\{LEGACY_APP_NAME}.lnk\') -ErrorAction SilentlyContinue"\r\n'
            f'reg delete "HKCU\\{LEGACY_UNINSTALL_KEY}" /f >nul 2>&1\r\n'
            f'reg delete "HKCU\\{UNINSTALL_KEY}" /f >nul 2>&1\r\n'
            'start "" /b powershell.exe -NoProfile -Command "Start-Sleep -Seconds 2; Remove-Item -LiteralPath $env:L2V_TARGET -Recurse -Force -ErrorAction SilentlyContinue"\r\n'
            "exit\r\n"
        )
        with open(os.path.join(target, "uninstall.cmd"), "w", encoding="utf-8") as f:
            f.write(content)

    def register(self, target, exe):
        try:
            import winreg
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
                winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
                winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, VERSION)
                winreg.SetValueEx(k, "Publisher", 0, winreg.REG_SZ, AUTHOR)
                winreg.SetValueEx(k, "InstallLocation", 0, winreg.REG_SZ, target)
                winreg.SetValueEx(k, "DisplayIcon", 0, winreg.REG_SZ, exe)
                winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ,
                                  os.path.join(target, "uninstall.cmd"))
                winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, LEGACY_UNINSTALL_KEY)
            except OSError:
                pass
        except Exception:
            pass


if __name__ == "__main__":
    Setup().mainloop()




