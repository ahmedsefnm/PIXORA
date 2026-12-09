#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PIXORA 3.0.0  -  Made by div0ah

Paste a link (or send one from the browser extension), then:
  - play it in VLC
  - download it
  - stream it to a phone on the same network (phone page served by this app)

Resolution chain for a page link:
  1) yt-dlp (thousands of sites, auto-installed + auto-updated, with Deno for YouTube)
  2) streams detected by the browser extension while the video played
  3) scanning the page itself for .m3u8 / .mp4 / .mpd links
"""

import base64
import collections
import hmac
import hashlib
import html
import ipaddress
import json
import os
import queue
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

APP_NAME = "PIXORA"
LEGACY_APP_NAME = "LinkToVLC"
AUTHOR = "div0ah"
VERSION = "3.0.0"
DEFAULT_PORT = 8765

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".linktovlc.json")
LOCAL_APP_DATA = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
TOOLS_DIR = os.path.join(LOCAL_APP_DATA, APP_NAME, "bin")
LEGACY_TOOLS_DIR = os.path.join(LOCAL_APP_DATA, LEGACY_APP_NAME, "bin")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

YTDLP_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
DENO_URL = "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip"
FFMPEG_URL = "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/latest/download/ffmpeg-master-latest-win64-gpl.zip"
TEST_URL = "https://www.youtube.com/watch?v=jNQXAC9IVRw"

QUALITIES = {
    "Best (single file, fastest)": "best",
    "Best (separate video + audio)": "bv*+ba/b",
    "1080p": "bv*[height<=1080]+ba/b[height<=1080]",
    "720p": "bv*[height<=720]+ba/b[height<=720]",
    "480p": "bv*[height<=480]+ba/b[height<=480]",
    "360p": "bv*[height<=360]+ba/b[height<=360]",
    "Audio only": "ba/b",
}
CONVERT_FORMATS = {
    "mp3", "wav", "aac", "flac", "m4a", "ogg", "opus",
    "mp4", "mkv", "webm", "mov", "avi", "gif",
}
DOWNLOAD_AUDIO_FORMATS = {"mp3", "wav", "aac", "flac", "m4a", "ogg", "opus"}
BROWSERS = ["auto", "none", "firefox", "edge", "chrome", "brave", "opera", "vivaldi"]
SUBTITLE_LANG_PART = re.compile(r"^(?:all|[A-Za-z0-9_]+(?:-[A-Za-z0-9_]+)*(?:\.\*)?)$", re.I)


def normalize_subtitle_languages(value):
    if not isinstance(value, str):
        return None
    languages = ",".join(part.strip() for part in value.split(","))
    if not languages or len(languages) > 80:
        return None
    parts = languages.split(",")
    if any(not SUBTITLE_LANG_PART.fullmatch(part) for part in parts):
        return None
    return ",".join(dict.fromkeys(parts))

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
FROZEN = getattr(sys, "frozen", False)
_CONFIG_LOCK = threading.RLock()

BG = "#1c1c24"
SIDEBAR = "#111116"
PANEL = "#24242d"
FIELD = "#181820"
EDGE = "#30303a"
FG = "#e6e8ef"
MUTED = "#8b91a5"
ACCENT = "#7c5cff"
ACCENT_HOVER = "#9279ff"
GOOD = "#3ddc97"
BAD = "#ff5c7a"

HINTS = [
    (r"Could not copy .*cookie database|cookie database.*locked|COOKIE_DB_LOCKED",
     "The browser is holding its cookie database open. Fully exit Chrome (including background processes) and retry. Public videos can be tried with Browser cookies set to Off; for a signed-in video, use Firefox or select a valid cookies.txt file."),
    (r"manifestLoadError|bufferAppendError",
     "The site refused or expired a media segment. Retry Play Internally to fetch a fresh link; if it repeats, the site may require its own browser player."),
    (r"not a bot|Sign in to confirm|confirm you.re not",
     "The site needs an active browser session. Automatic local cookie access is tried when enabled in Settings."),
    (r"JavaScript runtime|n challenge|Signature solving|nsig",
     "Setup & Diagnostics > 'Install / fix everything' installs the JavaScript runtime and updates yt-dlp."),
    (r"Requested format is not available",
     "Choose another quality (for example 'Best (single file, fastest)') or install ffmpeg in Setup & Diagnostics."),
    (r"Unsupported URL",
     "yt-dlp does not know this site. Open the page in your regular browser, start the video, then use Play Internally in the PIXORA extension."),
    (r"DRM|protected",
     "This video is DRM-protected and cannot be played or saved this way."),
    (r"HTTP Error 403|Forbidden",
     "The site refused the request. If it needs a signed-in session, automatic browser cookies can be enabled in Settings."),
    (r"HTTP Error 429|Too Many Requests",
     "The site is rate-limiting requests. Wait a few minutes before retrying; cookies may not fix this."),
    (r"Video unavailable|Private video|members-only|age",
     "The video is unavailable, private, or restricted. A signed-in session may be required; protected streams remain unavailable."),
    (r"ffmpeg|ffprobe",
     "ffmpeg is needed for this. Setup & Diagnostics > Install / fix everything."),
    (r"yt-dlp is not installed",
     "Open Setup & Diagnostics and press 'Install / fix everything'."),
    (r"VLC not found",
     "Install VLC or set its path in Settings."),
]


# =====================================================================
#  helpers
# =====================================================================
def app_dir():
    base = sys.executable if FROZEN else os.path.abspath(__file__)
    return os.path.dirname(base)


def load_config():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
            if not isinstance(cfg, dict):
                backup_config_file()
                cfg = {}
            cfg.setdefault("theme", "dark")
            entries = cfg.get("items", [])
            if not isinstance(entries, list):
                backup_config_file()
                cfg["items"] = []
            elif any(not isinstance(it, dict) or not it.get("id") for it in entries):
                backup_config_file()
                cfg["items"] = [it for it in entries if isinstance(it, dict) and it.get("id")]
            return cfg
    except FileNotFoundError:
        return {"theme": "dark"}
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
        # Keep the damaged file for recovery instead of silently replacing user data.
        try:
            stamp = time.strftime("%Y%m%d-%H%M%S")
            backup = CONFIG_PATH + ".corrupt-" + stamp + ".bak"
            suffix = 1
            while os.path.exists(backup):
                backup = CONFIG_PATH + ".corrupt-" + stamp + f"-{suffix}.bak"
                suffix += 1
            os.replace(CONFIG_PATH, backup)
        except OSError:
            pass
        return {"theme": "dark"}


def save_config(cfg):
    with _CONFIG_LOCK:
        tmp = CONFIG_PATH + f".{os.getpid()}.{threading.get_ident()}.tmp"
        try:
            os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, CONFIG_PATH)
            return True
        except (OSError, TypeError, ValueError):
            try:
                os.remove(tmp)
            except OSError:
                pass
            return False


def find_tool(names):
    for d in (app_dir(), TOOLS_DIR, LEGACY_TOOLS_DIR):
        for n in names:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    for n in names:
        w = shutil.which(n)
        if w:
            return w
    return ""


def find_vlc():
    for p in (r"C:\Program Files\VideoLAN\VLC\vlc.exe",
              r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe",
              "/Applications/VLC.app/Contents/MacOS/VLC",
              "/usr/bin/vlc", "/snap/bin/vlc"):
        if os.path.isfile(p):
            return p
    return shutil.which("vlc") or ""


def deno_path():
    return find_tool(["deno.exe", "deno"])


def ffmpeg_path():
    return find_tool(["ffmpeg.exe", "ffmpeg"])


def ytdlp_cmd():
    p = find_tool(["yt-dlp.exe", "yt-dlp"])
    if p:
        return [p]
    if FROZEN:
        return None
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, "-m", "yt_dlp"]
    except Exception:
        return None


_ver = {"v": None}


def ytdlp_version(refresh=False):
    if _ver["v"] is not None and not refresh:
        return _ver["v"]
    cmd = ytdlp_cmd()
    v = ""
    if cmd:
        try:
            r = subprocess.run(cmd + ["--version"], capture_output=True, text=True, timeout=30,
                               creationflags=NO_WINDOW)
            v = (r.stdout or "").strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else ""
        except Exception:
            v = ""
    _ver["v"] = v
    return v


def looks_like_url(t):
    t = normalize_url(t).lower()
    return t.startswith("http://") or t.startswith("https://")


def normalize_url(value):
    """Clean copied/escaped URLs before validation and extraction."""
    value = html.unescape(str(value or "")).strip().strip("\"'")
    value = value.replace("\u200b", "").replace("\ufeff", "")
    match = re.match(r"^(https?)(.*)$", value, re.I)
    if match:
        tail = re.sub(r"^[\\/:\s]+", "", match.group(2))
        value = match.group(1).lower() + "://" + tail
    return value


def browser_page_url(value):
    """Use the site's server-picker page for CMS embed shells with no actual video player."""
    value = normalize_url(value)
    try:
        u = urllib.parse.urlsplit(value)
        if u.path.lower().endswith("/embed.php") and urllib.parse.parse_qs(u.query).get("vid"):
            value = urllib.parse.urlunsplit((u.scheme, u.netloc, u.path[:-len("embed.php")] + "play.php", u.query, u.fragment))
    except Exception:
        pass
    return value


def needs_site_player(value):
    try:
        u = urllib.parse.urlsplit(normalize_url(value))
        return u.path.lower().endswith("/embed.php") and bool(urllib.parse.parse_qs(u.query).get("vid"))
    except Exception:
        return False


def backup_config_file():
    """Preserve a readable copy before repairing structurally damaged settings."""
    try:
        if not os.path.isfile(CONFIG_PATH):
            return ""
        target = CONFIG_PATH + ".recovery-" + time.strftime("%Y%m%d-%H%M%S") + ".bak"
        suffix = 1
        while os.path.exists(target):
            target = CONFIG_PATH + ".recovery-" + time.strftime("%Y%m%d-%H%M%S") + f"-{suffix}.bak"
            suffix += 1
        shutil.copy2(CONFIG_PATH, target)
        return target
    except OSError:
        return ""


def is_googlevideo_url(value):
    try:
        return urllib.parse.urlsplit(normalize_url(value)).hostname.lower().endswith(".googlevideo.com")
    except Exception:
        return False


def media_link_expired(value, margin=20):
    """Detect expired signed media URLs before handing them to a player."""
    try:
        expires = int((urllib.parse.parse_qs(urllib.parse.urlsplit(normalize_url(value)).query).get("expire") or [0])[0])
        return bool(expires and expires <= int(time.time()) + margin)
    except (TypeError, ValueError):
        return False


def is_youtube_page(value):
    try:
        host = (urllib.parse.urlsplit(normalize_url(value)).hostname or "").lower()
        return host == "youtu.be" or host == "youtube.com" or host.endswith((".youtube.com", ".youtube-nocookie.com"))
    except Exception:
        return False


def _browser_cookie_roots(browser):
    """Return standard local profile roots for a supported browser."""
    home = os.path.expanduser("~")
    local = os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local"))
    roaming = os.environ.get("APPDATA", os.path.join(home, "AppData", "Roaming"))
    config = os.environ.get("XDG_CONFIG_HOME", os.path.join(home, ".config"))
    if os.name == "nt":
        roots = {
            "firefox": [os.path.join(roaming, "Mozilla", "Firefox", "Profiles")],
            "edge": [os.path.join(local, "Microsoft", "Edge", "User Data")],
            "chrome": [os.path.join(local, "Google", "Chrome", "User Data")],
            "brave": [os.path.join(local, "BraveSoftware", "Brave-Browser", "User Data")],
            "opera": [os.path.join(roaming, "Opera Software", "Opera Stable")],
            "vivaldi": [os.path.join(local, "Vivaldi", "User Data")],
        }
    elif sys.platform == "darwin":
        support = os.path.join(home, "Library", "Application Support")
        roots = {
            "firefox": [os.path.join(home, "Library", "Application Support", "Firefox", "Profiles")],
            "edge": [os.path.join(support, "Microsoft Edge")],
            "chrome": [os.path.join(support, "Google", "Chrome")],
            "brave": [os.path.join(support, "BraveSoftware", "Brave-Browser")],
            "opera": [os.path.join(support, "com.operasoftware.Opera")],
            "vivaldi": [os.path.join(support, "Vivaldi")],
        }
    else:
        roots = {
            "firefox": [os.path.join(home, ".mozilla", "firefox")],
            "edge": [os.path.join(config, "microsoft-edge"), os.path.join(config, "microsoft-edge-beta")],
            "chrome": [os.path.join(config, "google-chrome"), os.path.join(config, "chromium")],
            "brave": [os.path.join(config, "BraveSoftware", "Brave-Browser")],
            "opera": [os.path.join(config, "opera")],
            "vivaldi": [os.path.join(config, "vivaldi")],
        }
    return roots.get(browser, [])


def browser_has_cookie_profile(browser):
    """Detect a local browser cookie database without opening or copying it."""
    for root in _browser_cookie_roots(browser):
        if not os.path.isdir(root):
            continue
        if browser == "firefox":
            if os.path.isfile(os.path.join(root, "profiles.ini")):
                return True
            try:
                for entry in os.scandir(root):
                    if entry.is_dir(follow_symlinks=False) and os.path.isfile(os.path.join(entry.path, "cookies.sqlite")):
                        return True
            except OSError:
                continue
            continue
        profiles = [root]
        try:
            with os.scandir(root) as entries:
                profiles.extend(entry.path for entry in entries
                                if entry.is_dir(follow_symlinks=False)
                                and (entry.name == "Default" or entry.name.startswith("Profile ")))
        except OSError:
            pass
        for profile in profiles:
            if (os.path.isfile(os.path.join(profile, "Cookies"))
                    or os.path.isfile(os.path.join(profile, "Network", "Cookies"))):
                return True
    return False


def automatic_cookie_browsers():
    """List installed browser profiles in a stable preferred order."""
    order = ("firefox", "edge", "chrome", "brave", "opera", "vivaldi")
    return [browser for browser in order if browser_has_cookie_profile(browser)]


def domain(u):
    try:
        return urllib.parse.urlparse(u).netloc
    except Exception:
        return ""


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def b64(s):
    return base64.urlsafe_b64encode(s.encode()).decode()


def unb64(s):
    return base64.urlsafe_b64decode(s.encode()).decode()


def kind_of(url):
    u = (url or "").lower()
    return "hls" if (".m3u8" in u.split("?")[0] or "hls_playlist" in u or "/manifest/hls" in u) else "file"


def last_error(text):
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    for l in reversed(lines):
        if l.startswith("ERROR"):
            return l
    return lines[-1] if lines else "unknown error"


def hint_for(err):
    for pat, msg in HINTS:
        if re.search(pat, err or "", re.I):
            return msg
    return ""


def fetch_file(url, dest, cb=None):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    tmp = dest + ".part"
    digest = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(262144)
            if not chunk:
                break
            f.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if cb:
                cb(done, total)
    os.replace(tmp, dest)


def fetch_verified_file(url, dest, checksum_url, asset_name, cb=None):
    """Download an official checksum manifest and verify the named asset before use."""
    req = urllib.request.Request(checksum_url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as response:
        manifest = response.read(1024 * 1024).decode("utf-8", "replace")
    expected = ""
    for line in manifest.splitlines():
        match = re.match(r"^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", line)
        if match and os.path.basename(match.group(2).strip()) == asset_name:
            expected = match.group(1).lower()
            break
        # Deno's .sha256sum file contains only the digest and optional filename.
        match = re.match(r"^\s*([0-9a-fA-F]{64})(?:\s+\*?(.+?))?\s*$", line)
        if match and (not match.group(2) or os.path.basename(match.group(2).strip()) == asset_name):
            expected = match.group(1).lower()
            break
    if not expected:
        raise RuntimeError("The trusted checksum manifest did not list " + asset_name)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    digest = hashlib.sha256()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as response, open(tmp, "wb") as out:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = response.read(262144)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if cb:
                    cb(done, total)
        actual = digest.hexdigest()
        if not hmac.compare_digest(actual, expected):
            raise RuntimeError("Checksum verification failed for " + asset_name)
        os.replace(tmp, dest)
    finally:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass


MEDIA_RE = re.compile(r'https?://[^\s"\'<>\\]+?\.(?:m3u8|mp4|webm|mpd)(?:\?[^\s"\'<>\\]*)?', re.I)


def scrape_media(url, ua=UA):
    """Last-resort: look inside the page source for direct media links."""
    req = urllib.request.Request(url, headers={"User-Agent": ua or UA, "Accept-Language": "en-US,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=25) as r:
        html = r.read(3_000_000).decode("utf-8", "ignore")
    html = (html.replace("\\/", "/").replace("\\u0026", "&").replace("&amp;", "&")
            .replace("\\u002F", "/"))
    found = []
    for m in MEDIA_RE.findall(html):
        if m not in found and not re.search(r"(thumb|sprite|poster|preview|\.mp4\.jpg)", m, re.I):
            found.append(m)
    found.sort(key=lambda x: (0 if ".m3u8" in x.lower() else 1 if ".mpd" in x.lower() else 2))
    return found[:6]


# =====================================================================
#  core: library, tools, play, download
# =====================================================================
class Core:
    def __init__(self, cfg, notify):
        self.cfg = cfg
        if not self.cfg.get("_cookies_browser_mode_migrated"):
            if self.cfg.get("cookies_browser") in (None, "none"):
                self.cfg["cookies_browser"] = "auto"
            self.cfg["_cookies_browser_mode_migrated"] = True
        self.cfg.setdefault("cookies_browser", "auto")
        self.cfg.setdefault("default_download_format", "ask")
        self.cfg.setdefault("download_subtitles", False)
        self.cfg.setdefault("subtitle_languages", "ar,en")
        self.cfg.setdefault("save_thumbnail", False)
        self.notify = notify
        self.lock = threading.RLock()
        self.tools_lock = threading.Lock()
        self.items = {}
        self.order = []
        self.conversion_lock = threading.RLock()
        self.conversion = None
        self._tailscale_cache = (0.0, "")
        self._vlc_lock = threading.RLock()
        self._vlc_instance = None
        self._vlc_player = None
        self._vlc_media = None
        self._vlc_dll_dir = None
        self._vlc_active = False
        self._vlc_title = ""
        self._vlc_callbacks = []
        self._vlc_media_url = ""
        self._vlc_source_url = ""
        self._vlc_subtitle_delay_ms = 0
        self._vlc_item_id = ""
        self._vlc_via_proxy = False
        self._vlc_ua = UA
        self._vlc_referer = ""
        self._vlc_record_player = None
        self._vlc_record_media = None
        self._vlc_record_path = ""
        self._vlc_recording = False
        self._vlc_record_callbacks = []
        self.embedded_hwnd = ""
        self.logs = collections.deque(maxlen=1500)
        self.port = cfg.get("port", DEFAULT_PORT)
        self.server = None
        self.server_thread = None
        self.remote_access = bool(cfg.get("remote_access", False))
        self.shutdown_event = threading.Event()
        self.last_engine_seen = time.monotonic()
        self.engine_token = os.environ.get("PIXORA_ENGINE_TOKEN") or secrets.token_urlsafe(32)
        self.sessions = {}
        self.media_tokens = {}
        self.auth_failures = {}
        self.auth_lock = threading.RLock()
        # Rotate the short pairing PIN at each engine start; persist only a salted hash.
        legacy_pin = str(cfg.pop("pin", "") or "")
        self.pin = "".join(secrets.choice("0123456789") for _ in range(6))
        self.pin_salt = secrets.token_bytes(16)
        self.pin_hash = hashlib.pbkdf2_hmac("sha256", self.pin.encode(), self.pin_salt, 220000)
        cfg["pin_salt"] = base64.b64encode(self.pin_salt).decode("ascii")
        cfg["pin_hash"] = self.pin_hash.hex()
        self._restore_damaged = False
        self._restore_items(cfg.get("items", []))
        if self._restore_damaged:
            backup_config_file()
        cfg["items"] = self.dump()
        # Legacy plain PINs are intentionally discarded after migration/rotation.
        if not save_config(cfg):
            self.log("Could not persist the migrated settings safely")

    def _restore_items(self, entries):
        if not isinstance(entries, list):
            self._restore_damaged = True
            self.log("Saved library data was malformed; skipped it safely")
            return
        if len(entries) > 10000:
            self._restore_damaged = True
            entries = entries[:10000]
        seen = set()
        for raw in entries:
            if not isinstance(raw, dict):
                self._restore_damaged = True
                continue
            item_id = str(raw.get("id") or "")[:80]
            if not item_id:
                self._restore_damaged = True
                continue
            try:
                it = dict(raw)
                it["page"] = normalize_url(it.get("page"))
                it["media"] = normalize_url(it.get("media"))
                it["referer"] = normalize_url(it.get("referer"))
                it.setdefault("title", it["page"] or it["media"] or "Video")
                it.setdefault("added", time.time())
                it.setdefault("progress", 0)
                it["media_captured_at"] = float(it.get("media_captured_at") or it.get("added") or time.time())
                candidates = it.get("candidates") if isinstance(it.get("candidates"), list) else []
                it["candidates"] = [
                    {**c, "url": normalize_url(c.get("url")),
                     "referer": normalize_url(c.get("referer")),
                     "captured_at": float(c.get("captured_at") or time.time())}
                    for c in candidates[:10] if isinstance(c, dict) and c.get("url")
                ]
                # Saved jobs are restored as idle library entries, never as stale active work.
                it["status"] = it.get("status", "saved") if it.get("error") else "saved"
                key = it["media"] or it["page"]
                if not key or key in seen or item_id in self.items:
                    self._restore_damaged = True
                    continue
                seen.add(key)
                self.items[item_id] = it
                self.order.append(item_id)
            except (TypeError, ValueError, KeyError):
                self._restore_damaged = True
                continue

    def verify_pin(self, candidate, client_ip):
        now = time.time()
        with self.auth_lock:
            state = self.auth_failures.get(client_ip, {"count": 0, "until": 0, "window": now})
            if state["until"] > now:
                return False
            if now - state["window"] > 600:
                state = {"count": 0, "until": 0, "window": now}
            try:
                supplied = str(candidate or "").encode("utf-8")
                digest = hashlib.pbkdf2_hmac("sha256", supplied, self.pin_salt, 220000)
            except (TypeError, ValueError):
                digest = b""
            if len(digest) == len(self.pin_hash) and hmac.compare_digest(digest, self.pin_hash):
                self.auth_failures.pop(client_ip, None)
                return True
            state["count"] += 1
            if state["count"] >= 5:
                state["until"] = now + 120
                state["count"] = 0
            self.auth_failures[client_ip] = state
            return False

    def pair_extension(self, origin):
        token = secrets.token_urlsafe(32)
        with _CONFIG_LOCK:
            old = dict(self.cfg.get("extension_pairings") or {})
            pairings = dict(old)
            pairings[origin] = hashlib.sha256(token.encode("utf-8")).hexdigest()
            while len(pairings) > 12:
                pairings.pop(next(iter(pairings)))
            self.cfg["extension_pairings"] = pairings
            if not save_config(self.cfg):
                if old:
                    self.cfg["extension_pairings"] = old
                else:
                    self.cfg.pop("extension_pairings", None)
                raise RuntimeError("PIXORA could not save the browser pairing. Try again.")
        return token

    def unpair_extension(self, origin):
        with _CONFIG_LOCK:
            pairings = dict(self.cfg.get("extension_pairings") or {})
            if origin not in pairings:
                return True
            previous = dict(pairings)
            pairings.pop(origin, None)
            self.cfg["extension_pairings"] = pairings
            if not save_config(self.cfg):
                self.cfg["extension_pairings"] = previous
                return False
        return True

    def extension_token_ok(self, origin, token):
        if not origin or not isinstance(token, str) or not token or len(token) > 256:
            return False
        expected = (self.cfg.get("extension_pairings") or {}).get(origin, "")
        supplied = hashlib.sha256(token.encode("utf-8")).hexdigest()
        return bool(expected) and hmac.compare_digest(str(expected), supplied)

    def issue_media_token(self, item_id, media_url=None):
        token = secrets.token_urlsafe(32)
        media_url = normalize_url(media_url) if media_url else ""
        with self.auth_lock:
            now = time.time()
            self.media_tokens = {k: v for k, v in self.media_tokens.items() if v[1] > now}
            self.media_tokens[token] = (str(item_id), now + 3600, media_url)
        return token

    def media_token_ok(self, token, item_id):
        if not token:
            return False
        with self.auth_lock:
            entry = self.media_tokens.get(token)
            if not entry:
                return False
            if entry[1] < time.time():
                self.media_tokens.pop(token, None)
                return False
            return hmac.compare_digest(entry[0], str(item_id))

    def media_token_url(self, token, item_id):
        """Return the exact resolved media URL bound to a valid VLC proxy token."""
        if not token:
            return ""
        with self.auth_lock:
            entry = self.media_tokens.get(token)
            if not entry or entry[1] < time.time() or not hmac.compare_digest(entry[0], str(item_id)):
                if entry and entry[1] < time.time():
                    self.media_tokens.pop(token, None)
                return ""
            return entry[2] if len(entry) > 2 else ""

    # ----- logging -----
    def log(self, msg):
        def redact(match):
            raw = match.group(0).rstrip(".,);]")
            suffix = match.group(0)[len(raw):]
            try:
                parts = urllib.parse.urlsplit(raw)
                query = "&".join(urllib.parse.quote(k) + "=<redacted>" for k, _ in urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
                return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, query, "")) + suffix
            except ValueError:
                return "[redacted-url]" + suffix
        value = re.sub(r"https?://[^\s\"'<>]+", redact, str(msg))
        if getattr(self, "pin", ""):
            value = value.replace(self.pin, "[redacted]")
        for line in value.splitlines() or [""]:
            self.logs.append(time.strftime("%H:%M:%S  ") + line)

    # ----- library -----
    def dump(self):
        out = []
        with self.lock:
            for i in self.order:
                out.append({k: v for k, v in self.items[i].items() if not k.startswith("_")})
        return out

    def add_item(self, d):
        page = normalize_url(d.get("page"))
        media = normalize_url(d.get("media"))
        if page and not looks_like_url(page):
            raise ValueError("bad page url")
        if media and not looks_like_url(media):
            raise ValueError("bad media url")
        if not page and not media:
            raise ValueError("no url")
        media_captured_at = d.get("captured_at", 0)
        try:
            media_captured_at = float(media_captured_at or 0)
            if media_captured_at > 100000000000:
                media_captured_at /= 1000
        except (TypeError, ValueError):
            media_captured_at = 0
        cands = []
        for c in (d.get("candidates") or [])[:10]:
            if isinstance(c, dict) and looks_like_url(str(c.get("url", ""))):
                captured_at = c.get("captured_at", c.get("ts", 0))
                try:
                    captured_at = float(captured_at or 0)
                    if captured_at > 100000000000:
                        captured_at /= 1000
                except (TypeError, ValueError):
                    captured_at = 0
                cands.append({"url": normalize_url(c["url"])[:2000], "referer": normalize_url(c.get("referer") or page)[:500],
                              "type": str(c.get("type") or "")[:60], "captured_at": captured_at or time.time()})
        existing = False
        with self.lock:
            for i in self.order:
                it = self.items[i]
                if (media and it["media"] == media) or (not media and not it["media"] and it["page"] == page):
                    if cands:
                        it["candidates"] = cands
                    if media and media_captured_at:
                        it["media_captured_at"] = media_captured_at
                    existing = True
                    break
            if not existing:
                it = {
                    "id": uuid.uuid4().hex[:8],
                    "title": str(d.get("title") or page or media)[:200],
                    "page": page,
                    "media": media,
                    "media_captured_at": media_captured_at or time.time(),
                    "referer": str(d.get("referer") or page or "")[:500],
                    "ua": str(d.get("ua") or "")[:300],
                    "candidates": cands,
                    "added": time.time(),
                    "status": "ready",
                    "progress": 0,
                }
                self.items[it["id"]] = it
                self.order.insert(0, it["id"])
        if not self.persist_items():
            raise OSError("Could not save the library. Check that the settings folder is writable.")
        self.notify()
        return it

    def persist_items(self):
        self.cfg["items"] = self.dump()
        saved = save_config(self.cfg)
        if not saved:
            self.log("Could not save the library to disk")
        return saved

    def get(self, i):
        with self.lock:
            return self.items.get(i)

    def remove(self, i):
        with self.lock:
            self.items.pop(i, None)
            if i in self.order:
                self.order.remove(i)
        self.notify()
        if not self.persist_items():
            raise OSError("Could not save the library. Check that the settings folder is writable.")

    def public(self, it):
        return {
            "id": it["id"], "title": it["title"],
            "source": domain(it["media"] or it["page"]),
            "status": it.get("status", ""), "progress": it.get("progress", 0),
            "kind": kind_of(it["media"]), "error": it.get("error", ""),
            "added": it.get("added", 0),
        }

    def phone_url(self):
        return f"http://{lan_ip()}:{self.port}"

    def tailscale_ip(self):
        cached_at, cached_ip = self._tailscale_cache
        if time.time() - cached_at < 15:
            return cached_ip
        candidates = [shutil.which("tailscale")]
        for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
            if root:
                candidates.append(os.path.join(root, "Tailscale", "tailscale.exe"))
        candidates.append(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Tailscale", "tailscale.exe"))
        ip = ""
        for exe in dict.fromkeys(x for x in candidates if x and os.path.isfile(x)):
            try:
                result = subprocess.run([exe, "ip", "-4"], capture_output=True, text=True,
                                        timeout=3, creationflags=NO_WINDOW)
                for value in (result.stdout or "").split():
                    try:
                        address = ipaddress.ip_address(value.strip())
                        if address.version == 4 and address in ipaddress.ip_network("100.64.0.0/10"):
                            ip = str(address)
                            break
                    except ValueError:
                        continue
                if ip:
                    break
            except Exception:
                continue
        self._tailscale_cache = (time.time(), ip)
        return ip

    def share_endpoints(self, it=None):
        if not self.remote_access:
            return []
        path = f"?id={urllib.parse.quote(it['id'])}" if it else ""
        endpoints = [{"name": "Wi-Fi", "url": self.phone_url() + path, "available": True}]
        ip = self.tailscale_ip()
        if ip:
            endpoints.append({"name": "Tailscale", "url": f"http://{ip}:{self.port}{path}", "available": True})
        return endpoints

    def plugin_dir(self):
        folder = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP_NAME, "plugins")
        os.makedirs(folder, exist_ok=True)
        return folder

    def set(self, it, status, error=None):
        it["status"] = status
        if error is not None:
            it["error"] = error
        if status.startswith("error:") or status in ("downloaded", "opened in VLC", "playing internally", "cancelled"):
            self.persist_items()
        self.notify()

    # ----- tools (yt-dlp, deno, ffmpeg) -----
    def tools_status(self):
        return {
            "yt-dlp": (ytdlp_version() or ("installed" if ytdlp_cmd() else ""), (ytdlp_cmd() or [""])[0]),
            "deno": ("installed" if deno_path() else "", deno_path()),
            "ffmpeg": ("installed" if ffmpeg_path() else "", ffmpeg_path()),
            "vlc": ("installed" if (self.cfg.get("vlc") or find_vlc()) else "", self.cfg.get("vlc") or find_vlc()),
        }

    def _progress_cb(self, label, st):
        last = {"p": -1}

        def cb(done, total):
            if total:
                p = int(done * 100 / total)
                if p != last["p"] and p % 5 == 0:
                    last["p"] = p
                    st(f"Downloading {label}... {p}%")
        return cb

    def update_ytdlp(self, st=None):
        st = st or (lambda t: None)
        st("Updating yt-dlp...")
        try:
            installed = os.path.join(TOOLS_DIR, "yt-dlp.exe")
            fetch_verified_file(YTDLP_URL, installed,
                                "https://github.com/yt-dlp/yt-dlp/releases/latest/download/SHA2-256SUMS",
                                "yt-dlp.exe", self._progress_cb("yt-dlp", st))
            self.log("yt-dlp updated after SHA-256 verification")
        except Exception as e:
            self.log("yt-dlp -U failed: " + str(e))
            raise
        _ver["v"] = None
        self.cfg["last_update"] = time.time()
        if not save_config(self.cfg):
            self.log("Could not save the yt-dlp update timestamp")

    def ensure_components(self, st=None, force=False, with_ffmpeg=False):
        """Download what is missing: yt-dlp, Deno (YouTube), optionally ffmpeg. Returns list of errors."""
        st = st or (lambda t: None)
        errors = []
        if os.name != "nt":
            return errors
        with self.tools_lock:
            os.makedirs(TOOLS_DIR, exist_ok=True)
            try:
                if not find_tool(["yt-dlp.exe"]):
                    st("Downloading yt-dlp...")
                    fetch_verified_file(YTDLP_URL, os.path.join(TOOLS_DIR, "yt-dlp.exe"),
                                        "https://github.com/yt-dlp/yt-dlp/releases/latest/download/SHA2-256SUMS",
                                        "yt-dlp.exe", self._progress_cb("yt-dlp", st))
                    _ver["v"] = None
                    self.log("yt-dlp installed: " + ytdlp_version(True))
                elif force or time.time() - self.cfg.get("last_update", 0) > 86400:
                    self.update_ytdlp(st)
            except Exception as e:
                errors.append("yt-dlp: " + str(e))
                self.log("yt-dlp install failed: " + str(e))
            try:
                if not deno_path():
                    st("Downloading JavaScript runtime (Deno)...")
                    tmp = os.path.join(TOOLS_DIR, "deno.zip")
                    fetch_verified_file(DENO_URL, tmp, DENO_URL + ".sha256sum",
                                        os.path.basename(DENO_URL), self._progress_cb("Deno", st))
                    with zipfile.ZipFile(tmp) as z:
                        with z.open("deno.exe") as src, open(os.path.join(TOOLS_DIR, "deno.exe"), "wb") as dst:
                            shutil.copyfileobj(src, dst)
                    os.remove(tmp)
                    self.log("Deno installed")
            except Exception as e:
                errors.append("deno: " + str(e))
                self.log("Deno install failed: " + str(e))
            if with_ffmpeg and not ffmpeg_path():
                try:
                    st("Downloading ffmpeg (about 200 MB, one time)...")
                    tmp = os.path.join(TOOLS_DIR, "ffmpeg.zip")
                    fetch_verified_file(FFMPEG_URL, tmp,
                                        "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/latest/download/checksums.sha256",
                                        os.path.basename(FFMPEG_URL), self._progress_cb("ffmpeg", st))
                    with zipfile.ZipFile(tmp) as z:
                        for name in z.namelist():
                            base = name.rsplit("/", 1)[-1].lower()
                            if "/bin/" in name and base in ("ffmpeg.exe", "ffprobe.exe"):
                                with z.open(name) as src, open(os.path.join(TOOLS_DIR, base), "wb") as dst:
                                    shutil.copyfileobj(src, dst)
                    os.remove(tmp)
                    self.log("ffmpeg installed")
                except Exception as e:
                    errors.append("ffmpeg: " + str(e))
                    self.log("ffmpeg install failed: " + str(e))
        return errors

    def ensure_ffmpeg(self, st=None):
        """Install the FFmpeg tools on first conversion, without requiring other tools."""
        st = st or (lambda t: None)
        existing = ffmpeg_path()
        if existing:
            return existing
        if os.name != "nt":
            raise RuntimeError("FFmpeg is not installed. Install FFmpeg and add it to PATH.")
        with self.tools_lock:
            existing = ffmpeg_path()
            if existing:
                return existing
            os.makedirs(TOOLS_DIR, exist_ok=True)
            archive = os.path.join(TOOLS_DIR, "ffmpeg.zip")
            try:
                st("Downloading FFmpeg for conversion (one-time setup)...")
                fetch_verified_file(FFMPEG_URL, archive,
                                    "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/latest/download/checksums.sha256",
                                    os.path.basename(FFMPEG_URL), self._progress_cb("FFmpeg", st))
                copied = set()
                with zipfile.ZipFile(archive) as z:
                    for name in z.namelist():
                        base = name.rsplit("/", 1)[-1].lower()
                        if "/bin/" in name.lower() and base in ("ffmpeg.exe", "ffprobe.exe"):
                            with z.open(name) as src, open(os.path.join(TOOLS_DIR, base), "wb") as dst:
                                shutil.copyfileobj(src, dst)
                            copied.add(base)
                if "ffmpeg.exe" not in copied:
                    raise RuntimeError("The FFmpeg download did not contain ffmpeg.exe")
                self.log("FFmpeg installed for media conversion")
            finally:
                try:
                    os.remove(archive)
                except OSError:
                    pass
        return ffmpeg_path()

    def start_conversion(self, request):
        """Queue one local media conversion and return its status id."""
        source = os.path.abspath(os.path.expandvars(os.path.expanduser(str(request.get("input") or ""))))
        if not os.path.isfile(source):
            raise ValueError("Choose an existing video or audio file")
        fmt = str(request.get("format") or "").lower().lstrip(".")
        if fmt not in CONVERT_FORMATS:
            raise ValueError("Choose a supported output format")
        quality = str(request.get("quality") or "balanced")
        if quality not in ("high", "balanced", "small"):
            quality = "balanced"
        resolution = str(request.get("resolution") or "original")
        if resolution not in ("original", "2160", "1440", "1080", "720", "480", "360"):
            resolution = "original"
        bitrate = str(request.get("bitrate") or "192")
        if bitrate not in ("64", "96", "128", "192", "256", "320"):
            bitrate = "192"
        folder = os.path.abspath(os.path.expandvars(os.path.expanduser(
            str(request.get("output_dir") or os.path.join(os.path.expanduser("~"), "Videos", APP_NAME)))))
        os.makedirs(folder, exist_ok=True)
        supplied_name = os.path.basename(str(request.get("output_name") or "").strip())
        stem = os.path.splitext(supplied_name or os.path.basename(source))[0]
        stem = re.sub(r'[\\/:*?"<>|]+', " ", stem).strip(" .")[:120] or "converted_video"
        dest = os.path.join(folder, f"{stem}.{fmt}")
        suffix = 2
        while os.path.exists(dest):
            dest = os.path.join(folder, f"{stem} ({suffix}).{fmt}")
            suffix += 1
        with self.conversion_lock:
            if self.conversion and self.conversion.get("status") in ("queued", "preparing", "converting"):
                raise ValueError("A conversion is already running")
            job = {
                "id": uuid.uuid4().hex[:10], "input": source, "output": dest,
                "format": fmt, "status": "queued", "progress": 0,
                "message": "Waiting to convert", "error": "", "process": None,
                "cancel": False,
            }
            self.conversion = job
        threading.Thread(target=self._convert_worker, args=(job, request, quality, resolution, bitrate),
                         name="PIXORA-converter", daemon=True).start()
        return self.conversion_status()

    def conversion_status(self):
        with self.conversion_lock:
            if not self.conversion:
                return {"status": "idle", "progress": 0, "message": "Choose a file to get started"}
            return {k: v for k, v in self.conversion.items() if k not in ("process", "cancel")}

    def cancel_conversion(self, job_id):
        with self.conversion_lock:
            job = self.conversion
            if not job or job.get("id") != job_id or job.get("status") not in ("queued", "preparing", "converting"):
                return False
            job["cancel"] = True
            proc = job.get("process")
        if proc and proc.poll() is None:
            proc.terminate()
        return True

    def _convert_worker(self, job, request, quality, resolution, bitrate):
        proc = None
        try:
            with self.conversion_lock:
                job["status"] = "preparing"
                job["message"] = "Preparing FFmpeg..."
            ffmpeg = self.ensure_ffmpeg(lambda msg: self._conversion_update(job, message=msg))
            with self.conversion_lock:
                if job.get("cancel"):
                    job["status"] = "cancelled"
                    job["message"] = "Conversion cancelled"
                    return
            args = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", job["input"]]
            audio_formats = {"mp3", "wav", "aac", "flac", "m4a", "ogg", "opus"}
            if request.get("metadata", True):
                args += ["-map_metadata", "0"]
            else:
                args += ["-map_metadata", "-1"]
            if job["format"] in audio_formats:
                args += ["-vn"]
                if request.get("normalize", False):
                    args += ["-af", "loudnorm"]
                if job["format"] == "mp3":
                    args += ["-c:a", "libmp3lame", "-b:a", bitrate + "k"]
                elif job["format"] == "wav":
                    args += ["-c:a", "pcm_s16le"]
                elif job["format"] == "flac":
                    args += ["-c:a", "flac"]
                elif job["format"] in ("aac", "m4a"):
                    args += ["-c:a", "aac", "-b:a", bitrate + "k"]
                elif job["format"] == "ogg":
                    args += ["-c:a", "libvorbis", "-b:a", bitrate + "k"]
                else:
                    args += ["-c:a", "libopus", "-b:a", bitrate + "k"]
            elif job["format"] == "gif":
                args += ["-an", "-vf", "fps=15,scale=960:-1:flags=lanczos"]
            elif job["format"] == "webm":
                crf = {"high": "26", "balanced": "32", "small": "38"}[quality]
                args += ["-c:v", "libvpx-vp9", "-deadline", "good", "-cpu-used", "4",
                         "-crf", crf, "-b:v", "0", "-c:a", "libopus", "-b:a", bitrate + "k"]
            elif job["format"] == "avi":
                qv = {"high": "2", "balanced": "4", "small": "7"}[quality]
                args += ["-c:v", "mpeg4", "-q:v", qv, "-c:a", "libmp3lame", "-b:a", bitrate + "k"]
            else:
                crf = {"high": "18", "balanced": "23", "small": "29"}[quality]
                preset = {"high": "slow", "balanced": "medium", "small": "fast"}[quality]
                args += ["-c:v", "libx264", "-preset", preset, "-crf", crf,
                         "-c:a", "aac", "-b:a", bitrate + "k"]
            if job["format"] not in audio_formats and job["format"] != "gif" and resolution != "original":
                args += ["-vf", f"scale=-2:min(ih\\,{resolution})"]
            args += ["-progress", "pipe:1", "-nostats", job["output"]]
            duration = 0.0
            probe = find_tool(["ffprobe.exe", "ffprobe"])
            if probe:
                try:
                    check = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration",
                                            "-of", "default=noprint_wrappers=1:nokey=1", job["input"]],
                                           capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
                    duration = float(check.stdout.strip()) if check.returncode == 0 else 0.0
                except Exception:
                    duration = 0.0
            self.log("FFmpeg conversion: " + " ".join(args[:12]) + " ... " + os.path.basename(job["output"]))
            proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                    encoding="utf-8", errors="replace", bufsize=1,
                                    creationflags=NO_WINDOW)
            with self.conversion_lock:
                job["process"] = proc
                job["status"] = "converting"
                job["message"] = "Converting media..."
            tail = collections.deque(maxlen=12)
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                if "=" not in line:
                    tail.append(line)
                    continue
                key, value = line.split("=", 1)
                if key == "out_time_ms" and duration > 0:
                    try:
                        pct = max(0, min(99, int((int(value) / 1_000_000) / duration * 100)))
                        self._conversion_update(job, progress=pct, message=f"Converting media... {pct}%")
                    except ValueError:
                        pass
                elif key == "progress" and value == "end":
                    self._conversion_update(job, progress=100, message="Finishing file...")
            code = proc.wait()
            with self.conversion_lock:
                cancelled = bool(job.get("cancel"))
            if cancelled:
                try:
                    os.remove(job["output"])
                except OSError:
                    pass
                self._conversion_update(job, status="cancelled", message="Conversion cancelled", progress=0)
            elif code != 0 or not os.path.isfile(job["output"]) or not os.path.getsize(job["output"]):
                error = "\n".join(tail) or f"FFmpeg exited with code {code}"
                self._conversion_update(job, status="error", error=error, message="Conversion failed")
                self.log("Conversion failed: " + error[-500:])
            else:
                self._conversion_update(job, status="complete", progress=100, message="Conversion complete")
                self.log("Conversion complete: " + job["output"])
        except Exception as e:
            self._conversion_update(job, status="error", error=str(e), message="Conversion failed")
            self.log("Conversion setup failed: " + str(e))
        finally:
            with self.conversion_lock:
                job["process"] = None

    def _conversion_update(self, job, **values):
        with self.conversion_lock:
            job.update(values)
        self.notify()

    # ----- yt-dlp plumbing -----
    def ytdlp_args(self, cookie_browser=None):
        cmd = ytdlp_cmd()
        if not cmd:
            raise RuntimeError("yt-dlp is not installed yet (it downloads automatically on first run; "
                               "or open Setup & Diagnostics > Install / fix everything)")
        a = list(cmd) + ["--no-playlist", "--retries", "3", "--socket-timeout", "20"]
        if ytdlp_version()[:10] >= "2025.11.12":
            dn = deno_path()
            if dn:
                a += ["--js-runtimes", "deno:" + dn]
        ff = ffmpeg_path()
        if ff:
            a += ["--ffmpeg-location", ff]
        b = cookie_browser if cookie_browser is not None else self.cfg.get("cookies_browser", "auto")
        if b and b != "none":
            if b != "auto":
                a += ["--cookies-from-browser", b]
        cf = self.cfg.get("cookies_file")
        if cf and os.path.isfile(cf):
            a += ["--cookies", cf]
        return a

    @staticmethod
    def _needs_browser_cookies(error):
        return bool(re.search(
            r"sign[ -]?in|logged[ -]?in|log[ -]?in|cookies?|HTTP Error 401|HTTP Error 403|Forbidden|"
            r"private video|members.only|age.?restricted|not a bot|confirm.{0,30}not|authentication",
            error or "", re.I))

    @staticmethod
    def _cookie_database_copy_error(error):
        return bool(re.search(
            r"Could not copy .*cookie database|PermissionError:\s*\[Errno 13\].{0,300}(?:Cookies|Network[\\/]Cookies)",
            error or "", re.I | re.S))

    @staticmethod
    def _without_browser_cookie_args(args):
        cleaned = []
        skip_value = False
        for arg in args:
            if skip_value:
                skip_value = False
                continue
            if arg == "--cookies-from-browser":
                skip_value = True
                continue
            if arg.startswith("--cookies-from-browser="):
                continue
            cleaned.append(arg)
        return cleaned

    @staticmethod
    def _cookie_database_error_note(browser, original_error=""):
        match = re.search(r"Could not copy ([^\s]+) cookie database", original_error or "", re.I)
        name = match.group(1) if match else (browser or "browser").capitalize()
        return (f"ERROR: Could not copy {name} cookie database because it is locked. "
                "Fully exit that browser, including background processes, and retry.")

    @staticmethod
    def _append_ytdlp_note(result, note, on_line=None):
        if on_line:
            on_line(note)
            result.stdout = (result.stdout or "").rstrip() + "\n" + note
        else:
            result.stderr = (result.stderr or "").rstrip() + "\n" + note

    @staticmethod
    def _ytdlp_attempt(args, timeout=None, on_line=None):
        if on_line is None:
            return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout, creationflags=NO_WINDOW)
        process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        lines = []
        for line in process.stdout:
            line = line.rstrip("\r\n")
            lines.append(line)
            on_line(line)
        process.wait()
        return subprocess.CompletedProcess(args, process.returncode, "\n".join(lines), "")

    def run_ytdlp(self, args, timeout=None, on_line=None):
        """Retry auth failures with local browser cookies only in automatic mode."""
        result = self._ytdlp_attempt(args, timeout, on_line)
        if result.returncode == 0:
            return result
        initial_error = result.stderr + "\n" + result.stdout
        if self._cookie_database_copy_error(initial_error):
            # A browser can lock its SQLite cookie file. Retry once without browser
            # cookies so public links still work; never terminate the user's browser.
            clean_args = self._without_browser_cookie_args(args)
            if clean_args != args:
                browser = self.cfg.get("cookies_browser", "chrome")
                self.log(f"{browser.capitalize()} cookie database is locked; retrying once without browser cookies")
                retry = self._ytdlp_attempt(clean_args, timeout, on_line)
                if retry.returncode == 0:
                    return retry
                note = self._cookie_database_error_note(browser, initial_error)
                self._append_ytdlp_note(retry, note, on_line)
                return retry
        cookie_file = self.cfg.get("cookies_file") or ""
        if (self.cfg.get("cookies_browser", "auto") != "auto"
                or (cookie_file and os.path.isfile(cookie_file))
                or not self._needs_browser_cookies(result.stderr + "\n" + result.stdout)):
            return result
        candidates = automatic_cookie_browsers()
        if not candidates:
            self.log("Automatic cookie retry skipped: no supported local browser profile was found")
            return result
        locked_cookie_notes = []
        for browser in candidates:
            self.log(f"Retrying with the local {browser} session; cookies are read on this device only")
            retry_args = [args[0], "--cookies-from-browser", browser] + args[1:]
            retry = self._ytdlp_attempt(retry_args, timeout, on_line)
            if retry.returncode == 0:
                return retry
            if self._cookie_database_copy_error(retry.stderr + "\n" + retry.stdout):
                self.log(f"Skipping {browser}: its cookie database is locked by the open browser")
                note = self._cookie_database_error_note(browser, retry.stderr + "\n" + retry.stdout)
                locked_cookie_notes.append(note)
            result = retry
        if locked_cookie_notes:
            self._append_ytdlp_note(result, locked_cookie_notes[-1], on_line)
        return result

    def download_option_args(self):
        """Build opt-in metadata sidecar arguments for downloads only."""
        args = []
        if self.cfg.get("download_subtitles") is True:
            languages = normalize_subtitle_languages(self.cfg.get("subtitle_languages")) or "ar,en"
            args += ["--write-subs", "--write-auto-subs", "--sub-langs", languages]
        if self.cfg.get("save_thumbnail") is True:
            args.append("--write-thumbnail")
        return args

    def ytdlp_links(self, url, fmt, single=False, timeout=150, retried=False):
        url = normalize_url(url)
        fmts = [fmt] + (["b", "best"] if single else ["bv*+ba/b", "b"])
        seen, last_err = set(), ""
        for f in fmts:
            if f in seen:
                continue
            seen.add(f)
            args = self.ytdlp_args() + ["-g", "-f", f, url]
            self.log("RUN " + " ".join(a if " " not in a else '"' + a + '"' for a in args))
            p = self.run_ytdlp(args, timeout=timeout)
            if p.stderr.strip():
                self.log(p.stderr.strip()[-2000:])
            if p.returncode == 0:
                links = [l.strip() for l in p.stdout.splitlines() if l.strip()]
                if links:
                    return links
                last_err = "no direct link returned"
                continue
            last_err = last_error(p.stderr)
            if "Requested format is not available" not in last_err:
                break
        if not retried and is_youtube_page(url) and re.search(
                r"JavaScript runtime|n challenge|signature|nsig|HTTP Error 403|Forbidden", last_err, re.I):
            self.log("YouTube playback failed with a known extractor/runtime issue; updating yt-dlp and Deno before one retry")
            component_errors = self.ensure_components(lambda msg: self.log(msg), force=True)
            for error in component_errors:
                self.log("YouTube repair: " + error)
            return self.ytdlp_links(url, fmt, single, timeout, retried=True)
        raise RuntimeError(last_err)

    # ----- resolve with fallbacks -----
    def resolve(self, it, fmt, single=False, timeout=150):
        """Return a list of direct links (1, or 2 = video+audio). Sets it['_via_media'] if a raw stream is used."""
        it["page"] = normalize_url(it.get("page"))
        it["media"] = normalize_url(it.get("media"))
        it["referer"] = normalize_url(it.get("referer"))
        media_age = time.time() - float(it.get("media_captured_at") or 0)
        if it["media"] and media_age > 600 and not is_youtube_page(it.get("page") or it.get("referer")):
            self.log("Detected media URL is older than ten minutes; resolving a fresh link from its page")
            it["media"] = ""
        if it["media"]:
            youtube_page = it.get("page") or it.get("referer")
            if is_googlevideo_url(it["media"]) and is_youtube_page(youtube_page):
                # Googlevideo URLs are short-lived and can depend on the browser's
                # request headers. Let yt-dlp refresh them from the actual watch page.
                it["referer"] = it.get("referer") or youtube_page
                try:
                    self.log("Refreshing temporary YouTube media URL from the page...")
                    links = self.ytdlp_links(youtube_page, fmt, single, timeout=timeout)
                    # VLC must fetch Googlevideo through our local proxy so the
                    # extension's browser headers and byte-range requests survive.
                    it["_via_media"] = True
                    it["_cache"] = ((fmt, single), time.time(), links, True)
                    return links
                except Exception as e:
                    self.log("YouTube refresh failed; using captured stream through local proxy: " + str(e))
                    if media_link_expired(it["media"]):
                        raise RuntimeError("The captured YouTube stream has expired and could not be refreshed. Start the video again, then use Play Internally.") from e
            it["_via_media"] = True
            it["referer"] = it.get("referer") or it["page"]
            it["_cache"] = ((fmt, single), time.time(), [it["media"]], True)
            return [it["media"]]
        key = (fmt, single)
        c = it.get("_cache")
        cache_ttl = 45 if c and (c[3] or any(is_googlevideo_url(x) for x in c[2])) else 180
        if c and c[0] == key and time.time() - c[1] < cache_ttl and not any(media_link_expired(x) for x in c[2]):
            it["_via_media"] = c[3]
            return c[2]
        errors = []
        try:
            links = self.ytdlp_links(it["page"], fmt, single, timeout=timeout)
            it["_via_media"] = False
            it["_cache"] = (key, time.time(), links, False)
            return links
        except Exception as e:
            errors.append(str(e))
            self.log("yt-dlp failed: " + str(e))
        fresh_candidates = [cand for cand in (it.get("candidates") or [])
                            if not cand.get("captured_at") or time.time() - cand["captured_at"] <= 600]
        for cand in fresh_candidates:
            if media_link_expired(cand["url"]):
                continue
            self.log("Falling back to detected stream: " + cand["url"][:150])
            it["referer"] = cand.get("referer") or it["page"]
            it["_via_media"] = True
            it["_cache"] = (key, time.time(), [cand["url"]], True)
            return [cand["url"]]
        if it["page"]:
            try:
                self.log("Scanning the page for media links...")
                found = scrape_media(it["page"], it.get("ua"))
                if found:
                    self.log("Found in page: " + found[0][:150])
                    it["referer"] = it["page"]
                    it["_via_media"] = True
                    it["_cache"] = (key, time.time(), [found[0]], True)
                    return [found[0]]
                errors.append("no media links found in the page")
            except Exception as e:
                errors.append("page scan: " + str(e))
        raise RuntimeError(errors[0] if errors else "could not resolve")

    def fmt(self):
        return QUALITIES.get(self.cfg.get("quality"), "best")

    # ----- actions -----
    def run_async(self, it, action):
        threading.Thread(target=self._bg, args=(it, action), daemon=True).start()

    def _bg(self, it, action):
        try:
            if action == "quick_play":
                self.set(it, "preparing internal playback...", "")
                self.play_vlc_embedded(it, it.get("_vlc_hwnd") or self.embedded_hwnd)
                self.set(it, "playing internally")
            elif action in ("play", "vlc_play"):
                self.set(it, "opening in VLC...", "")
                self.play(it)
                self.set(it, "opened in VLC")
            elif action == "download":
                self.download(it)
        except Exception as e:
            msg = str(e)
            hint = hint_for(msg)
            if re.search(r"Unsupported URL", msg, re.I) and not (it.get("candidates") or []):
                hint = ("Open the video page in your regular browser, press Play, wait for the stream to appear "
                        "in the PIXORA extension, then choose Play Internally there. The app uses its "
                        "built-in VLC engine; no in-app browser is used.")
            self.log(f"[{it['title'][:40]}] {action} failed: {msg}")
            self.set(it, "error: " + msg[:90], msg + (("\n\nWhat to try: " + hint) if hint else ""))

    def play(self, it):
        vlc = self.cfg.get("vlc") or find_vlc()
        if not vlc or not os.path.isfile(vlc):
            raise RuntimeError("VLC not found (set its path in Settings)")
        links = self.resolve(it, self.fmt())
        args = [vlc, "--network-caching=3000", "--no-video-title-show"]
        via_proxy = bool(it.get("_via_media") or (links and is_googlevideo_url(links[0])))
        if via_proxy:
            if len(links) > 1:
                # The local VLC proxy represents one stream. Prefer a muxed
                # format here so a separate video-only URL is not opened silent.
                try:
                    muxed = self.resolve(it, "b", single=True)
                    if muxed:
                        links = muxed
                except Exception as e:
                    self.log("Could not resolve a muxed VLC proxy stream; using the first available stream: " + str(e))
            access = self.issue_media_token(it["id"], links[0])
            proxy = f"http://127.0.0.1:{self.port}/stream/{urllib.parse.quote(it['id'])}?a={urllib.parse.quote(access)}"
            args.append(proxy)
        else:
            args.append("--http-user-agent=" + (it.get("ua") or UA))
            referer = it.get("referer") or it.get("page")
            if referer:
                args.append("--http-referrer=" + referer)
            args.append(links[0])
        if len(links) > 1 and not via_proxy:
            args.append("--input-slave=" + links[1])
        self.log("VLC: " + " ".join(args)[:400])
        subprocess.Popen(args)

    def _load_python_vlc(self):
        """Load python-vlc against the installed VLC runtime, keeping the DLL path alive."""
        vlc_exe = self.cfg.get("vlc") or find_vlc()
        if not vlc_exe or not os.path.isfile(vlc_exe):
            raise RuntimeError("VLC is not installed. Install the VLC desktop player in Settings or through Setup.")
        vlc_dir = os.path.dirname(os.path.abspath(vlc_exe))
        if os.name == "nt":
            os.environ["PATH"] = vlc_dir + os.pathsep + os.environ.get("PATH", "")
            plugins = os.path.join(vlc_dir, "plugins")
            if os.path.isdir(plugins):
                os.environ["VLC_PLUGIN_PATH"] = plugins
            if hasattr(os, "add_dll_directory") and self._vlc_dll_dir is None:
                self._vlc_dll_dir = os.add_dll_directory(vlc_dir)
        try:
            import vlc
        except Exception as e:
            raise RuntimeError("The embedded VLC engine could not load python-vlc: " + str(e)) from e
        return vlc

    def play_vlc_embedded(self, it, hwnd):
        """Play through libVLC inside the native UI's video surface."""
        if not hwnd:
            raise RuntimeError("The VLC player surface is not connected. Restart PIXORA and try again.")
        vlc = self._load_python_vlc()
        try:
            window_handle = int(str(hwnd), 16) if isinstance(hwnd, str) else int(hwnd)
        except (TypeError, ValueError):
            raise RuntimeError("The embedded VLC video surface handle is invalid")
        links = self.resolve(it, self.fmt(), single=True, timeout=60)
        if not links:
            raise RuntimeError("No playable stream was found")

        # Let libVLC read regular HLS/DASH/media URLs natively. Keep YouTube's
        # short-lived, IP-bound URLs behind the local range-aware proxy.
        media_url = links[0]
        if is_googlevideo_url(media_url):
            access = self.issue_media_token(it["id"], links[0])
            media_url = (f"http://127.0.0.1:{self.port}/stream/"
                         f"{urllib.parse.quote(it['id'])}?a={urllib.parse.quote(access)}")
        with self._vlc_lock:
            try:
                if self._vlc_record_player is not None:
                    try:
                        self.stop_vlc_recording()
                    except Exception as e:
                        self.log("Previous internal recording could not be finalized: " + str(e))
                if self._vlc_player is not None:
                    self._vlc_player.stop()
                    self._vlc_player.release()
                    self._vlc_player = None
                if self._vlc_media is not None:
                    self._vlc_media.release()
                    self._vlc_media = None
                if self._vlc_instance is None:
                    self._vlc_instance = vlc.Instance(
                        "--no-video-title-show", "--no-osd", "--quiet")
                    if self._vlc_instance is None:
                        raise RuntimeError("libVLC could not be initialized")
                player = self._vlc_instance.media_player_new()
                player.set_hwnd(window_handle)
                media = self._vlc_instance.media_new(media_url)
                media.add_option(":network-caching=3000")
                media.add_option(":http-user-agent=" + (it.get("ua") or UA))
                media.add_option(":http-reconnect")
                referer = it.get("referer") or it.get("page")
                if referer:
                    media.add_option(":http-referrer=" + referer)
                player.set_media(media)
                self._vlc_subtitle_delay_ms = 0
                events = player.event_manager()
                def ended(_event):
                    self._vlc_active = False
                def failed(_event):
                    self._vlc_active = False
                    self.log("Embedded VLC reported a media playback error")
                    self.set(it, "error: internal playback failed", "VLC could not read this stream. It may have expired or the source may reject external players.")
                callbacks = [ended, failed]
                events.event_attach(vlc.EventType.MediaPlayerEndReached, ended)
                events.event_attach(vlc.EventType.MediaPlayerEncounteredError, failed)
                if player.play() == -1:
                    raise RuntimeError("libVLC could not start this stream")
                self._vlc_player = player
                self._vlc_media = media
                self._vlc_callbacks = callbacks
                self._vlc_active = True
                self._vlc_title = it.get("title", "Video")
                self._vlc_media_url = media_url
                self._vlc_source_url = links[0]
                self._vlc_item_id = it.get("id", "")
                self._vlc_via_proxy = is_googlevideo_url(links[0])
                self._vlc_ua = it.get("ua") or UA
                self._vlc_referer = it.get("referer") or it.get("page") or ""
            except Exception as e:
                self._vlc_active = False
                if isinstance(e, RuntimeError):
                    raise
                raise RuntimeError("Embedded VLC playback failed: " + str(e)) from e
        self.log("Embedded VLC started: " + self._vlc_title[:100])
        self.set(it, "playing internally")

    def stop_vlc_embedded(self):
        with self._vlc_lock:
            if self._vlc_record_player is not None:
                try:
                    self.stop_vlc_recording()
                except Exception as e:
                    self.log("Could not finalize the internal recording: " + str(e))
            player = self._vlc_player
            media = self._vlc_media
            self._vlc_player = None
            self._vlc_media = None
            self._vlc_active = False
            self._vlc_title = ""
            self._vlc_callbacks = []
            self._vlc_media_url = ""
            self._vlc_source_url = ""
            self._vlc_item_id = ""
            self._vlc_via_proxy = False
            self._vlc_referer = ""
            if player is not None:
                try:
                    player.stop()
                    player.release()
                except Exception as e:
                    self.log("Embedded VLC stop failed: " + str(e))
            if media is not None:
                try:
                    media.release()
                except Exception:
                    pass

    def pause_vlc_embedded(self):
        with self._vlc_lock:
            if self._vlc_player is None:
                raise RuntimeError("There is no embedded VLC playback to pause")
            self._vlc_player.pause()

    @staticmethod
    def _track_list(values):
        tracks = []
        for track_id, raw_name in values or []:
            if isinstance(raw_name, bytes):
                name = raw_name.decode("utf-8", "replace")
            else:
                name = str(raw_name or "")
            tracks.append({"id": int(track_id), "name": name or f"Track {track_id}"})
        return tracks

    def vlc_playback_state(self):
        with self._vlc_lock:
            player = self._vlc_player
            if player is None:
                return {"active": False, "paused": False, "time_ms": 0, "length_ms": 0,
                        "volume": 100, "muted": False, "rate": 1.0, "audio_tracks": [],
                        "audio_track": -1, "subtitle_tracks": [], "subtitle_track": -1,
                        "subtitle_delay_ms": 0, "recording": False, "recording_path": ""}
            def read(call, fallback):
                try:
                    return call()
                except Exception:
                    return fallback
            state = str(read(player.get_state, "")).lower()
            try:
                audio_tracks = self._track_list(player.audio_get_track_description())
            except Exception:
                audio_tracks = []
            try:
                subtitle_tracks = self._track_list(player.video_get_spu_description())
            except Exception:
                subtitle_tracks = []
            return {
                "active": bool(self._vlc_active),
                "paused": "paused" in state,
                "time_ms": max(0, int(read(player.get_time, 0) or 0)),
                "length_ms": max(0, int(read(player.get_length, 0) or 0)),
                "volume": (lambda value: 100 if value < 0 else min(100, value))(int(read(player.audio_get_volume, 100))),
                "muted": bool(read(player.audio_get_mute, False) == 1),
                "rate": float(read(player.get_rate, 1.0) or 1.0),
                "audio_tracks": audio_tracks,
                "audio_track": int(read(player.audio_get_track, -1)),
                "subtitle_tracks": subtitle_tracks,
                "subtitle_track": int(read(player.video_get_spu, -1)),
                "subtitle_delay_ms": int(self._vlc_subtitle_delay_ms),
                "recording": bool(self._vlc_recording),
                "recording_path": self._vlc_record_path,
            }

    def seek_vlc_embedded(self, time_ms):
        with self._vlc_lock:
            if self._vlc_player is None:
                raise RuntimeError("There is no embedded VLC playback to seek")
            length = max(0, int(self._vlc_player.get_length() or 0))
            target = max(0, min(int(time_ms), length)) if length else max(0, int(time_ms))
            self._vlc_player.set_time(target)
            return target

    def seek_vlc_relative(self, seconds):
        try:
            seconds = int(seconds)
        except (TypeError, ValueError):
            raise ValueError("Seek distance must be a number of seconds")
        if not -3600 <= seconds <= 3600:
            raise ValueError("Seek distance is out of range")
        with self._vlc_lock:
            if self._vlc_player is None:
                raise RuntimeError("There is no embedded VLC playback to seek")
            current = max(0, int(self._vlc_player.get_time() or 0))
            return self.seek_vlc_embedded(current + seconds * 1000)

    def set_vlc_volume(self, volume):
        volume = int(volume)
        if not 0 <= volume <= 100:
            raise ValueError("Volume must be between 0 and 100")
        with self._vlc_lock:
            if self._vlc_player is None:
                raise RuntimeError("There is no embedded VLC playback")
            if self._vlc_player.audio_set_volume(volume) == -1:
                raise RuntimeError("VLC could not change the volume")
        return volume

    def set_vlc_mute(self, muted):
        if not isinstance(muted, bool):
            raise ValueError("Mute must be enabled or disabled")
        with self._vlc_lock:
            if self._vlc_player is None:
                raise RuntimeError("There is no embedded VLC playback")
            if self._vlc_player.audio_set_mute(muted) == -1:
                raise RuntimeError("VLC could not change mute")

    def set_vlc_rate(self, rate):
        try:
            rate = float(rate)
        except (TypeError, ValueError):
            raise ValueError("Choose a supported playback speed")
        if rate not in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
            raise ValueError("Choose a supported playback speed")
        with self._vlc_lock:
            if self._vlc_player is None:
                raise RuntimeError("There is no embedded VLC playback")
            if self._vlc_player.set_rate(rate) == -1:
                raise RuntimeError("This stream does not support playback-speed changes")

    def select_vlc_track(self, kind, track_id):
        try:
            track_id = int(track_id)
        except (TypeError, ValueError):
            raise ValueError("Invalid track")
        with self._vlc_lock:
            if self._vlc_player is None:
                raise RuntimeError("There is no embedded VLC playback")
            if kind == "audio":
                available = {item["id"] for item in self._track_list(self._vlc_player.audio_get_track_description())}
                available.add(-1)
                if track_id not in available:
                    raise ValueError("That audio track is not available")
                result = self._vlc_player.audio_set_track(track_id)
            elif kind == "subtitle":
                available = {item["id"] for item in self._track_list(self._vlc_player.video_get_spu_description())}
                available.add(-1)
                if track_id not in available:
                    raise ValueError("That subtitle track is not available")
                result = self._vlc_player.video_set_spu(track_id)
            else:
                raise ValueError("Choose an audio or subtitle track")
            if result == -1:
                raise RuntimeError("VLC could not switch to that track")

    def set_vlc_aspect_ratio(self, aspect):
        if aspect not in ("auto", "16:9", "4:3", "21:9"):
            raise ValueError("Choose a supported video aspect ratio")
        with self._vlc_lock:
            if self._vlc_player is None:
                raise RuntimeError("There is no embedded VLC playback")
            self._vlc_player.video_set_aspect_ratio(None if aspect == "auto" else aspect)
        return aspect

    def step_vlc_frame(self):
        with self._vlc_lock:
            if self._vlc_player is None or not self._vlc_active:
                raise RuntimeError("Start video playback before stepping a frame")
            if self._vlc_player.next_frame() == -1:
                raise RuntimeError("This stream does not support frame stepping")

    def adjust_vlc_subtitle_delay(self, delta_ms):
        try:
            delta_ms = int(delta_ms)
        except (TypeError, ValueError):
            raise ValueError("Invalid subtitle delay adjustment")
        if delta_ms not in (-250, 250):
            raise ValueError("Subtitle delay changes must be 250 ms")
        with self._vlc_lock:
            if self._vlc_player is None or not self._vlc_active:
                raise RuntimeError("Start video playback before adjusting subtitles")
            self._vlc_subtitle_delay_ms = max(-10000, min(10000, self._vlc_subtitle_delay_ms + delta_ms))
            result = self._vlc_player.video_set_spu_delay(self._vlc_subtitle_delay_ms * 1000)
            if result == -1:
                self._vlc_subtitle_delay_ms -= delta_ms
                raise RuntimeError("VLC could not adjust subtitle timing")
            return self._vlc_subtitle_delay_ms

    def take_vlc_snapshot(self, path):
        if not isinstance(path, str) or not os.path.isabs(path) or not path.lower().endswith(".png"):
            raise ValueError("Choose an absolute PNG screenshot path")
        path = os.path.abspath(path)
        if not os.path.isdir(os.path.dirname(path)):
            raise ValueError("The screenshot folder does not exist")
        with self._vlc_lock:
            if self._vlc_player is None or not self._vlc_active:
                raise RuntimeError("Start video playback before taking a snapshot")
            if self._vlc_player.video_take_snapshot(0, path, 0, 0) == -1:
                raise RuntimeError("VLC could not capture a frame from this stream")
        return path

    @staticmethod
    def vlc_record_option(path):
        safe_path = os.path.abspath(path).replace("\\", "/").replace("'", "\\'")
        return ":sout=#std{access=file,mux=ts,dst='" + safe_path + "'}"

    def start_vlc_recording(self, path):
        with self._vlc_lock:
            if self._vlc_player is None or not self._vlc_active:
                raise RuntimeError("Start internal playback before recording")
            if self._vlc_record_player is not None:
                raise RuntimeError("A recording is already active")
            if not isinstance(path, str) or not os.path.isabs(path) or not path.lower().endswith(".ts"):
                raise ValueError("Choose an absolute MPEG-TS recording path ending in .ts")
            root_path = os.path.realpath(self.download_dir())
            target = os.path.realpath(path)
            try:
                if os.path.normcase(os.path.commonpath((root_path, target))) != os.path.normcase(root_path):
                    raise ValueError("Recordings must be saved inside the configured download folder")
            except ValueError:
                raise ValueError("Recordings must be saved inside the configured download folder")
            if os.path.exists(target):
                raise ValueError("That recording file already exists")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            media_url = self._vlc_media_url
            if self._vlc_via_proxy and self._vlc_item_id:
                access = self.issue_media_token(self._vlc_item_id, self._vlc_source_url)
                media_url = (f"http://127.0.0.1:{self.port}/stream/"
                             f"{urllib.parse.quote(self._vlc_item_id)}?a={urllib.parse.quote(access)}")
            if not media_url:
                raise RuntimeError("VLC has no active media source to record")
            media = self._vlc_instance.media_new(media_url)
            media.add_option(self.vlc_record_option(target))
            media.add_option(":sout-keep")
            media.add_option(":http-user-agent=" + self._vlc_ua)
            if self._vlc_referer:
                media.add_option(":http-referrer=" + self._vlc_referer)
            recorder = self._vlc_instance.media_player_new()
            events = recorder.event_manager()
            def ended(_event):
                self._vlc_recording = False
                self.log("The recorded media reached its end")
            def failed(_event):
                self._vlc_recording = False
                self.log("VLC reported a recording stream error")
            callbacks = [ended, failed]
            try:
                import vlc
                events.event_attach(vlc.EventType.MediaPlayerEndReached, ended)
                events.event_attach(vlc.EventType.MediaPlayerEncounteredError, failed)
                if recorder.play() == -1:
                    raise RuntimeError("VLC could not start the recording stream")
                current_time = max(0, int(self._vlc_player.get_time() or 0))
                duration = max(0, int(self._vlc_player.get_length() or 0))
                if duration > 0 and current_time > 0:
                    recorder.set_time(min(current_time, duration))
            except Exception:
                recorder.release()
                media.release()
                raise
            self._vlc_record_player = recorder
            self._vlc_record_media = media
            self._vlc_record_path = target
            self._vlc_recording = True
            self._vlc_record_callbacks = callbacks
            self.log("Internal recording started: " + os.path.basename(target))
            return target

    def stop_vlc_recording(self):
        with self._vlc_lock:
            recorder = self._vlc_record_player
            media = self._vlc_record_media
            path = self._vlc_record_path
            self._vlc_record_player = None
            self._vlc_record_media = None
            self._vlc_recording = False
            self._vlc_record_callbacks = []
            if recorder is not None:
                try:
                    recorder.stop()
                finally:
                    recorder.release()
            if media is not None:
                media.release()
            self._vlc_record_path = ""
            if not path or not os.path.isfile(path) or os.path.getsize(path) == 0:
                if path:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
                raise RuntimeError("VLC did not produce a recording file. This stream may not support MPEG-TS recording.")
            self.log("Internal recording saved: " + path)
            return path

    def play_internal(self, it):
        """Legacy internal-player entry point."""
        self.play_vlc_embedded(it, it.get("_vlc_hwnd") or self.embedded_hwnd)

    def phone_link(self, it):
        return self.resolve(it, "b", single=True)[0]

    def download_dir(self):
        d = self.cfg.get("download_dir") or os.path.join(os.path.expanduser("~"), "Downloads", APP_NAME)
        os.makedirs(d, exist_ok=True)
        return d

    def download(self, it):
        with self.lock:
            if it.get("_download_active"):
                return
            it["_download_active"] = True
        try:
            self._download_impl(it)
        finally:
            with self.lock:
                it.pop("_download_active", None)

    def _download_impl(self, it):
        self.set(it, "preparing...", "")
        output_format = str(it.get("_download_format") or "").lower().lstrip(".")
        if output_format:
            if output_format not in CONVERT_FORMATS:
                raise RuntimeError("Choose a supported download format")
            if not ffmpeg_path():
                self.ensure_ffmpeg(lambda t: self.set(it, t))
        targets = []
        if it["media"]:
            targets.append((it["media"], it["referer"]))
        else:
            targets.append((it["page"], None))
            for c in it.get("candidates") or []:
                targets.append((c["url"], c.get("referer") or it["page"]))
        needs_ffmpeg = "+" in self.fmt() or any(kind_of(url) == "hls" for url, _ in targets)
        if needs_ffmpeg and not ffmpeg_path() and os.name == "nt":
            errs = self.ensure_components(lambda t: self.set(it, t), with_ffmpeg=True)
            if errs:
                self.log("component errors: " + "; ".join(errs))
        errors, scanned = [], False
        i = 0
        while i < len(targets):
            url, ref = targets[i]
            i += 1
            try:
                self._download_one(it, url, ref)
                return
            except Exception as e:
                errors.append(str(e))
                self.log(f"download attempt failed ({url[:80]}): {e}")
            if i >= len(targets) and not scanned and it["page"] and not it["media"]:
                scanned = True
                try:
                    for u in scrape_media(it["page"], it.get("ua")):
                        targets.append((u, it["page"]))
                except Exception as e:
                    self.log("page scan failed: " + str(e))
        raise RuntimeError(errors[0] if errors else "download failed")

    def _download_one(self, it, url, referer):
        folder = self.download_dir()
        output_format = str(it.get("_download_format") or "").lower().lstrip(".")
        last = ""
        selectors = ["ba/b"] if output_format in DOWNLOAD_AUDIO_FORMATS else list(dict.fromkeys([self.fmt(), "b"]))
        for f in dict.fromkeys(selectors):
            args = self.ytdlp_args() + self.download_option_args() + ["-f", f, "-o", os.path.join(folder, "%(title).150s [%(id)s].%(ext)s"),
                                        "--newline", "--windows-filenames"]
            args += ["--print", "after_move:__LTV_OUTPUT__%(filepath)s"]
            if output_format in DOWNLOAD_AUDIO_FORMATS:
                args += ["-x", "--audio-format", output_format, "--audio-quality", "0"]
            elif output_format and output_format != "gif":
                args += ["--recode-video", output_format]
            if referer:
                args += ["--referer", referer, "--user-agent", it.get("ua") or UA]
            args.append(url)
            self.log("RUN " + " ".join(args)[:600])
            self.set(it, "downloading 0%")
            lastpct, buf, output_path = -1, [], ""

            def on_download_line(line):
                nonlocal lastpct, output_path
                buf.append(line)
                if "__LTV_OUTPUT__" in line:
                    output_path = line.split("__LTV_OUTPUT__", 1)[1].strip()
                m = re.search(r"\[download\]\s+([\d.]+)%", line)
                if m:
                    pct = float(m.group(1))
                    it["progress"] = pct
                    if int(pct) != lastpct:
                        lastpct = int(pct)
                        self.set(it, f"downloading {lastpct}%")
                elif "[VideoConvertor]" in line or "[ExtractAudio]" in line:
                    self.set(it, "converting...")

            p = self.run_ytdlp(args, on_line=on_download_line)
            self.log("\n".join(buf[-12:]))
            if p.returncode == 0:
                if output_format == "gif":
                    if not output_path or not os.path.isfile(output_path):
                        raise RuntimeError("Download finished but the output file could not be located for GIF conversion")
                    self._convert_downloaded_file(it, output_path, output_format)
                it["progress"] = 100
                self.set(it, "downloaded", "")
                return
            last = last_error("\n".join(buf))
            if "Requested format is not available" not in last:
                break
        direct_ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower()
        if direct_ext in {".mp4", ".m4v", ".mov", ".webm", ".mkv", ".mp3", ".m4a", ".aac", ".wav"}:
            self._download_direct_media(it, url, referer, direct_ext)
            return
        raise RuntimeError(last)

    def _download_direct_media(self, it, url, referer, ext):
        folder = self.download_dir()
        title = re.sub(r'[\\/:*?"<>|]+', " ", it.get("title") or "video").strip()[:120] or "video"
        dest = os.path.join(folder, f"{title} [{it['id']}]{ext}")
        tmp = dest + ".part"
        headers = {"User-Agent": it.get("ua") or UA, "Accept": "*/*"}
        if referer:
            headers["Referer"] = referer
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as response, open(tmp, "wb") as out:
                content_type = (response.headers.get("Content-Type") or "").lower()
                if "text/html" in content_type:
                    raise RuntimeError("The site returned a web page instead of a video file")
                total = int(response.headers.get("Content-Length") or 0)
                done, last_pct = 0, -1
                self.set(it, "downloading 0%")
                while True:
                    block = response.read(262144)
                    if not block:
                        break
                    out.write(block)
                    done += len(block)
                    if total:
                        pct = int(done * 100 / total)
                        if pct != last_pct:
                            last_pct = pct
                            it["progress"] = pct
                            self.set(it, f"downloading {pct}%")
                if not done:
                    raise RuntimeError("The video response was empty")
            os.replace(tmp, dest)
            output_format = str(it.get("_download_format") or "").lower().lstrip(".")
            if output_format and output_format != ext.lstrip("."):
                dest = self._convert_downloaded_file(it, dest, output_format)
            it["progress"] = 100
            self.set(it, "downloaded", "")
            self.log("Saved direct media file: " + dest)
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise

    def _convert_downloaded_file(self, it, source, fmt):
        """Finish a selected-format download as one operation and remove its temporary source."""
        ffmpeg = self.ensure_ffmpeg(lambda t: self.set(it, t))
        folder = self.download_dir()
        stem = os.path.splitext(os.path.basename(source))[0]
        stem = re.sub(r"\s*\[[^\]]+\]$", "", stem).strip() or "video"
        dest = os.path.join(folder, f"{stem}.{fmt}")
        suffix = 2
        while os.path.exists(dest) and os.path.abspath(dest) != os.path.abspath(source):
            dest = os.path.join(folder, f"{stem} ({suffix}).{fmt}")
            suffix += 1
        tmp = dest + ".part"
        args = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", source]
        if fmt in DOWNLOAD_AUDIO_FORMATS:
            args += ["-vn"]
            if fmt == "mp3": args += ["-c:a", "libmp3lame", "-q:a", "2"]
            elif fmt == "wav": args += ["-c:a", "pcm_s16le"]
            elif fmt == "flac": args += ["-c:a", "flac"]
            elif fmt in ("aac", "m4a"): args += ["-c:a", "aac", "-b:a", "192k"]
            elif fmt == "ogg": args += ["-c:a", "libvorbis", "-q:a", "5"]
            else: args += ["-c:a", "libopus", "-b:a", "160k"]
        elif fmt == "gif":
            args += ["-an", "-vf", "fps=15,scale=960:-1:flags=lanczos"]
        elif fmt == "webm":
            args += ["-c:v", "libvpx-vp9", "-deadline", "good", "-cpu-used", "4", "-crf", "32", "-b:v", "0", "-c:a", "libopus", "-b:a", "160k"]
        elif fmt == "avi":
            args += ["-c:v", "mpeg4", "-q:v", "4", "-c:a", "libmp3lame", "-b:a", "160k"]
        else:
            args += ["-c:v", "libx264", "-preset", "medium", "-crf", "23", "-c:a", "aac", "-b:a", "192k"]
        args.append(tmp)
        self.set(it, "converting...")
        result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=60 * 60, creationflags=NO_WINDOW)
        if result.returncode != 0 or not os.path.isfile(tmp) or os.path.getsize(tmp) == 0:
            try: os.remove(tmp)
            except OSError: pass
            raise RuntimeError(last_error((result.stderr or "") + "\n" + (result.stdout or "")) or "FFmpeg conversion failed")
        os.replace(tmp, dest)
        if os.path.abspath(source) != os.path.abspath(dest):
            try: os.remove(source)
            except OSError: pass
        self.log(f"Downloaded and converted to {fmt}: {dest}")
        return dest


# =====================================================================
#  local server (extension API + phone page + stream proxy)
# =====================================================================
PHONE_HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#0f1117">
<meta name="apple-mobile-web-app-capable" content="yes">
<link rel="manifest" href="/manifest.webmanifest">
<title>PIXORA</title>
<style>
:root{--bg:#0f1117;--panel:#171a23;--field:#1f2330;--fg:#e6e8ef;--muted:#8b91a5;--ac:#7c5cff;--good:#3ddc97;--bad:#ff5c7a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px system-ui,Segoe UI,sans-serif;
padding:env(safe-area-inset-top) 14px env(safe-area-inset-bottom)}
header{padding:18px 0 10px;display:flex;align-items:baseline;gap:10px}
h1{margin:0;font-size:22px}header span{color:var(--muted);font-size:13px}
input{width:100%;background:var(--field);border:2px solid var(--field);border-radius:12px;color:var(--fg);padding:12px;font-size:15px}
input:focus{outline:0;border-color:var(--ac)}
select{background:var(--field);border:1px solid #343846;border-radius:8px;color:var(--fg);padding:9px;font-size:14px}
button{background:var(--field);color:var(--fg);border:0;border-radius:10px;padding:9px 13px;font-size:14px}
button.p{background:var(--ac);color:#fff;font-weight:600}
.card{background:var(--panel);border-radius:14px;padding:12px 14px;margin:10px 0}
.t{font-weight:600;word-break:break-word}.s{color:var(--muted);font-size:12px;margin:3px 0 9px}
.b{display:flex;flex-wrap:wrap;gap:7px}
video{width:100%;border-radius:12px;background:#000;max-height:60vh}
.row{display:flex;gap:8px;margin:10px 0}.row input{flex:1}
.msg{color:var(--bad);font-size:13px;margin-top:8px}.muted{color:var(--muted);font-size:13px}
</style></head><body>
<header><h1>PIXORA</h1><span>made by div0ah</span></header>
<div id="login" hidden><div class="card"><div class="t">Enter the PIN shown in the PC app</div>
<div class="row"><input id="pin" inputmode="numeric" placeholder="PIN"><button class="p" id="go">Connect</button></div>
<div class="msg" id="lmsg"></div></div></div>
<div id="main" hidden>
<div id="player" hidden class="card"><div class="t" id="pt"></div>
<video id="v" controls playsinline></video><div class="msg" id="perr"></div></div>
<div class="row"><input id="newurl" placeholder="Paste a video link to stream"><button class="p" id="add">Add</button></div>
<div class="row"><label for="dlformat" class="muted">Download as</label><select id="dlformat"><option value="">Original format</option><option>MP4</option><option>MKV</option><option>WEBM</option><option>MOV</option><option>AVI</option><option>MP3</option><option>WAV</option><option>AAC</option><option>FLAC</option><option>M4A</option><option>OGG</option><option>OPUS</option><option>GIF</option></select></div>
<div id="list"></div><div class="muted" id="empty"></div></div>
<script>
const $=s=>document.querySelector(s);
let items=[],hlsP=null,hlsObj=null;
const ua=navigator.userAgent,isAnd=/Android/i.test(ua),isIos=/iPhone|iPad|iPod/i.test(ua);
function api(p,o={}){return fetch(p,Object.assign({credentials:"same-origin"},o,{headers:{"Content-Type":"application/json",...(o.headers||{})}}))
.then(r=>{if(r.status==401)throw new Error("auth");return r.json()})}
function showLogin(m){$("#main").hidden=true;$("#login").hidden=false;$("#lmsg").textContent=m||""}
$("#go").onclick=async()=>{const pin=$("#pin").value.trim();$("#pin").value="";try{await api("/api/session",{method:"POST",body:JSON.stringify({pin})});await load(false)}catch(e){$("#lmsg").textContent=e.message==="auth"?"PIN is incorrect or temporarily locked. Try again shortly.":"Could not connect to the PC app"}};
async function load(first){try{const d=await api("/api/items");items=d.items;$("#login").hidden=true;$("#main").hidden=false;render();const wanted=new URLSearchParams(location.search).get("id");if(wanted){const it=items.find(x=>x.id===wanted);if(it){history.replaceState({},"",location.pathname);playHere(it)}}}
catch(e){if(e.message=="auth")showLogin(first?"Enter the PIN shown in the PC app":"Session expired. Enter the PIN again.");else if(first)showLogin("Cannot reach the PC app")}}
function btn(l,f,c){const b=document.createElement("button");b.textContent=l;if(c)b.className=c;b.onclick=f;return b}
function streamUrl(it,dl){return "/stream/"+it.id+(dl?"?dl=1":"")}
function absUrl(it){return location.origin+streamUrl(it)}
function playerUrl(it){return location.origin+"/?id="+encodeURIComponent(it.id)}
function ensureHls(){if(window.Hls)return Promise.resolve();if(hlsP)return hlsP;
hlsP=new Promise(r=>{const s=document.createElement("script");s.src="https://cdn.jsdelivr.net/npm/hls.js@1.7.4/dist/hls.min.js";
s.onload=r;s.onerror=r;document.head.appendChild(s)});return hlsP}
function useSitePlayer(){const v=$("#v");v.pause();v.hidden=false;$("#perr").textContent="Playback failed: no compatible stream detected."}
async function playHere(it){const v=$("#v");$("#player").hidden=false;v.hidden=false;$("#pt").textContent=it.title;$("#perr").textContent="Preparing...";
v.pause();if(hlsObj){hlsObj.destroy();hlsObj=null}
let k;try{k=await api("/api/kind?id="+it.id)}catch(e){$("#perr").textContent="Connection problem";return}
if(k.kind==="page"){useSitePlayer();return}
if(k.error){$("#perr").textContent=k.error;return}
$("#perr").textContent="";v.onerror=()=>{$("#perr").textContent="Playback failed: unsupported video format."};
const u=streamUrl(it);
if(k.kind==="hls"){
 if(v.canPlayType("application/vnd.apple.mpegurl")){v.src=u;v.play().catch(()=>{})}
 else{await ensureHls();if(window.Hls&&Hls.isSupported()){hlsObj=new Hls({lowLatencyMode:false,backBufferLength:90,maxBufferLength:30,maxMaxBufferLength:60,appendErrorMaxRetry:3});let mr=0,nr=0;hlsObj.on(Hls.Events.MANIFEST_PARSED,()=>{$("#perr").textContent="";v.play().catch(()=>{})});hlsObj.on(Hls.Events.ERROR,(_,d)=>{if(!d.fatal)return;if(d.type===Hls.ErrorTypes.MEDIA_ERROR&&mr<2){mr++;$("#perr").textContent="Recovering video...";hlsObj.recoverMediaError();return}if(d.type===Hls.ErrorTypes.NETWORK_ERROR&&nr<2){nr++;$("#perr").textContent="Retrying stream...";hlsObj.startLoad();return}$("#perr").textContent="Playback failed: "+(d.details||d.type||"HLS")+"."});hlsObj.loadSource(u);hlsObj.attachMedia(v)}else $("#perr").textContent="Playback failed: HLS is not supported by this browser."}}
else{v.src=u;v.play().catch(()=>{})}window.scrollTo({top:0,behavior:"smooth"})}
async function openVlc(it){try{const k=await api("/api/kind?id="+it.id);if(k.kind==="page"){location.href=playerUrl(it);return}}catch(e){}let path;try{path=(await api("/api/media-link?id="+encodeURIComponent(it.id))).path}catch(e){alert("Could not prepare stream link");return}const u=location.origin+path;if(isAnd){location.href="intent://"+location.host+path+"#Intent;scheme=http;package=org.videolan.vlc;type=video/*;end"}
else if(isIos){location.href="vlc-x-callback://x-callback-url/stream?url="+encodeURIComponent(u)}
else{navigator.clipboard&&navigator.clipboard.writeText(u);alert("Stream link copied. Open it in VLC > Network Stream.")}}
function copyLink(it){const u=playerUrl(it);navigator.clipboard?navigator.clipboard.writeText(u).then(()=>alert("Copied")):prompt("Copy:",u)}
function saveFile(it){const a=document.createElement("a");a.href=streamUrl(it,true);a.download="";document.body.appendChild(a);a.click();a.remove()}
function act(it,action,format=""){api("/api/action",{method:"POST",body:JSON.stringify({id:it.id,action,download_format:format})}).then(load)}
function render(){const l=$("#list");l.innerHTML="";$("#empty").textContent=items.length?"":"Nothing yet. Send a video from the browser extension or paste a link above.";
items.forEach(it=>{const d=document.createElement("div");d.className="card";
const t=document.createElement("div");t.className="t";t.textContent=it.title;
const s=document.createElement("div");s.className="s";s.textContent=it.source+" \u00b7 "+it.status;
const b=document.createElement("div");b.className="b";
b.append(btn("\u25b6 Play here",()=>playHere(it),"p"),btn("Open in VLC",()=>openVlc(it)),btn("Copy link",()=>copyLink(it)),
btn("Save to phone",()=>saveFile(it)),btn("Play on PC",()=>act(it,"play")),btn("Download on PC",()=>act(it,"download",$("#dlformat").value)),btn("Remove",()=>act(it,"remove")));
d.append(t,s,b);l.append(d)})}
$("#add").onclick=async()=>{const u=$("#newurl").value.trim();if(!u)return;
await api("/api/add",{method:"POST",body:JSON.stringify({page:u,action:"none"})});$("#newurl").value="";load()};
load(true);setInterval(()=>{if(!$("#main").hidden)load(false)},4000);
</script></body></html>"""

MANIFEST = json.dumps({
    "name": "PIXORA", "short_name": "PIXORA", "start_url": "/", "display": "standalone",
    "background_color": "#0f1117", "theme_color": "#7c5cff"})

PLAYER_HTML = r'''<!doctype html><html lang="ar"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PIXORA Player</title><style>
body{margin:0;background:#0f1117;color:#e6e8ef;font:15px system-ui,"Segoe UI",sans-serif;min-height:100vh;display:grid;place-items:center}
main{width:min(1000px,94vw)}header{margin:0 0 12px}h1{font-size:18px;margin:0}#msg{color:#ff8394;min-height:22px;padding:10px 2px}video{width:100%;max-height:82vh;background:#000;border-radius:12px}
</style></head><body><main><header><h1 id="title">PIXORA</h1></header>
<video id="v" controls playsinline></video><div id="msg">Loading video...</div></main>
<script src="https://cdn.jsdelivr.net/npm/hls.js@1.7.4/dist/hls.min.js"></script><script>
const id="__ITEM__",v=document.querySelector('#v'),msg=document.querySelector('#msg');
const src='/stream/'+encodeURIComponent(id);
fetch('/api/items').then(r=>r.json()).then(j=>{const it=(j.items||[]).find(x=>x.id===id);if(it)document.querySelector('#title').textContent=it.title;}).catch(()=>{});
v.onerror=()=>{if(!msg.textContent.startsWith('Playback failed'))msg.textContent='Playback failed: unsupported video format.'};
async function start(){
 try{
   const r=await fetch('/api/kind?id='+encodeURIComponent(id));
  const k=await r.json();if(!r.ok||k.error)throw new Error(k.error||('HTTP '+r.status));
  if(k.kind==='page'){msg.textContent='Playback failed: no compatible stream detected.';return;}
  if(k.kind==='hls'){
   if(v.canPlayType('application/vnd.apple.mpegurl')){v.src=src;v.play().catch(()=>{});return}
   if(!window.Hls||!Hls.isSupported()){msg.textContent='Playback failed: HLS is not supported by this browser.';return}
   const h=new Hls({lowLatencyMode:false,backBufferLength:90,maxBufferLength:30,maxMaxBufferLength:60,appendErrorMaxRetry:3});let mediaRetries=0,networkRetries=0;
   h.on(Hls.Events.MANIFEST_PARSED,()=>{msg.textContent='';v.play().catch(()=>{});});
   h.on(Hls.Events.ERROR,(_,d)=>{if(!d.fatal)return;if(d.type===Hls.ErrorTypes.MEDIA_ERROR&&mediaRetries<2){mediaRetries++;msg.textContent='Recovering video...';h.recoverMediaError();return}if(d.type===Hls.ErrorTypes.NETWORK_ERROR&&networkRetries<2){networkRetries++;msg.textContent='Retrying stream...';h.startLoad();return}msg.textContent='Playback failed: '+(d.details||d.type||'HLS')+'.';});
   h.loadSource(src);h.attachMedia(v);
  }else{v.src=src;v.play().catch(()=>{});}
 }catch(e){msg.textContent='Playback failed: '+e.message;}
}
start();
</script></body></html>'''

LOCAL_IPS = ("127.0.0.1", "::1")


def rewrite_m3u8(body, base, item_id, token="", access=""):
    def px(u):
        absu = urllib.parse.urljoin(base, u)
        return (f"/p?id={urllib.parse.quote(item_id)}"
                + ("&a=" + urllib.parse.quote(access) if access else "")
                + "&u="
                + urllib.parse.quote(b64(absu)))
    out = []
    for line in body.splitlines():
        s = line.strip()
        if not s:
            out.append(line)
        elif s.startswith("#"):
            out.append(re.sub(r'URI="([^"]+)"', lambda m: 'URI="' + px(m.group(1)) + '"', line))
        else:
            out.append(px(s))
    return "\n".join(out) + "\n"


class Handler(BaseHTTPRequestHandler):
    core = None

    def log_message(self, *a):
        pass

    # ----- security helpers -----
    def host_ok(self):
        host = (self.headers.get("Host") or "").strip()
        if host.startswith("["):
            h = host[1:host.find("]")] if "]" in host else host
        else:
            h = host.rsplit(":", 1)[0] if ":" in host else host
        return h == "localhost" or h == "::1" or re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", h) is not None

    def origin_kind(self):
        o = self.headers.get("Origin")
        if not o:
            return "none"
        try:
            parsed = urllib.parse.urlsplit(o)
            if parsed.scheme == "chrome-extension" and re.fullmatch(r"[a-p]{32}", parsed.netloc):
                return "ext"
            if parsed.scheme == "edge-extension" and re.fullmatch(r"[a-p]{32}", parsed.netloc):
                return "ext"
            if parsed.scheme == "moz-extension" and re.fullmatch(r"[A-Za-z0-9._@{}-]{1,100}", parsed.netloc):
                return "ext"
        except ValueError:
            pass
        return "web"

    def extension_origin(self):
        raw = self.headers.get("Origin") or ""
        try:
            parsed = urllib.parse.urlsplit(raw)
            if self.origin_kind() == "ext":
                return f"{parsed.scheme}://{parsed.netloc}"
        except ValueError:
            pass
        return ""

    def extension_ok(self):
        if self.origin_kind() != "ext" or self.client_address[0] not in LOCAL_IPS:
            return False
        return self.core.extension_token_ok(
            self.extension_origin(), self.headers.get("X-PIXORA-Extension") or "")

    def engine_ok(self):
        tok = self.headers.get("X-Engine-Token") or ""
        ok = bool(tok) and hmac.compare_digest(tok.encode(), self.core.engine_token.encode())
        if ok:
            self.core.last_engine_seen = time.monotonic()
        return ok

    def session_ok(self):
        raw = self.headers.get("Cookie") or ""
        token = ""
        for part in raw.split(";"):
            key, sep, value = part.strip().partition("=")
            if sep and key == "ltvlc_session":
                token = value
                break
        if not token:
            return False
        with self.core.auth_lock:
            session = self.core.sessions.get(token)
            if not session:
                return False
            ip, expiry = session
            if expiry < time.time():
                self.core.sessions.pop(token, None)
                return False
            return ip == self.client_address[0]

    def api_ok(self, qs=None, path=None):
        if self.engine_ok() or self.session_ok():
            return True
        if self.origin_kind() != "ext":
            return False
        if path == "/api/ping":
            return True
        allowed_extension_paths = {"/api/add", "/api/extension/status", "/api/extension/unpair"}
        return path in allowed_extension_paths and self.extension_ok()

    # ----- output helpers -----
    def cors(self):
        if self.origin_kind() == "ext":
            self.send_header("Access-Control-Allow-Origin", self.headers.get("Origin"))
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-PIXORA-Extension")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Private-Network", "true")

    def send_bytes(self, code, data, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.cors()
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, obj, code=200, extra_headers=None):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.cors()
        self.end_headers()
        self.wfile.write(data)

    def body_json(self):
        n = min(int(self.headers.get("Content-Length") or 0), 262144)
        try:
            return json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:
            return {}

    # ----- verbs -----
    def do_OPTIONS(self):
        if not self.host_ok():
            return self.send_json({"error": "bad host"}, 403)
        self.send_response(204)
        self.cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if not self.host_ok():
            return self.send_json({"error": "bad host"}, 403)
        u = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(u.query)
        path = u.path
        try:
            if path == "/":
                return self.send_bytes(200, PHONE_HTML.encode(), "text/html; charset=utf-8")
            if path == "/manifest.webmanifest":
                return self.send_bytes(200, MANIFEST.encode(), "application/manifest+json")
            if path == "/player":
                if not self.session_ok():
                    return self.send_json({"error": "auth"}, 401)
                item_id = (qs.get("id") or [""])[0]
                it = self.core.get(item_id)
                if not it:
                    return self.send_json({"error": "not found"}, 404)
                page = PLAYER_HTML.replace("__ITEM__", html.escape(item_id, quote=True))
                return self.send_bytes(200, page.encode(), "text/html; charset=utf-8")
            if path == "/api/ping":
                return self.send_json({"app": APP_NAME, "version": VERSION, "ok": True,
                                       "pid": os.getpid(), "port": self.core.port,
                                       "ytdlp": bool(ytdlp_cmd())})
            if path == "/api/desktop/state":
                if not self.engine_ok():
                    return self.send_json({"error": "engine authentication required"}, 401)
                with self.core.lock:
                    items = [self.core.public(self.core.items[i]) for i in self.core.order[:100]]
                return self.send_json({
                    "app": APP_NAME, "version": VERSION, "port": self.core.port,
                    "pin": self.core.pin, "phone": self.core.phone_url(),
                    "share_endpoints": self.core.share_endpoints(),
                    "tailscale_ip": self.core.tailscale_ip(), "plugin_dir": self.core.plugin_dir(), "items": items,
                    "vlc_active": self.core._vlc_active, "vlc_title": self.core._vlc_title,
                    "vlc_playback": self.core.vlc_playback_state(),
                    "quality": self.core.cfg.get("quality", list(QUALITIES)[0]),
                    "default_download_format": self.core.cfg.get("default_download_format", "ask"),
                    "download_subtitles": self.core.cfg.get("download_subtitles", False),
                    "subtitle_languages": self.core.cfg.get("subtitle_languages", "ar,en"),
                    "save_thumbnail": self.core.cfg.get("save_thumbnail", False),
                    "download_dir": self.core.cfg.get("download_dir", self.core.download_dir()),
                    "vlc": self.core.cfg.get("vlc", ""),
                    "cookies_browser": self.core.cfg.get("cookies_browser", "auto"),
                    "cookies_file": self.core.cfg.get("cookies_file", ""),
                    "accent": self.core.cfg.get("accent", ACCENT),
                    "autoplay_clip": self.core.cfg.get("autoplay_clip", False),
                    "on_top": self.core.cfg.get("on_top", False),
                    "theme": self.core.cfg.get("theme", "dark"),
                    "remote_access": self.core.remote_access,
                    "conversion": self.core.conversion_status(),
                })
            if path == "/api/share":
                if not self.api_ok(qs, path):
                    return self.send_json({"error": "auth"}, 401)
                it = self.core.get((qs.get("id") or [""])[0])
                if not it:
                    return self.send_json({"error": "not found"}, 404)
                return self.send_json({"share_links": self.core.share_endpoints(it)})
            if path == "/api/convert/status":
                if not self.engine_ok():
                    return self.send_json({"error": "engine authentication required"}, 401)
                return self.send_json(self.core.conversion_status())
            if path == "/api/extension/status":
                if not self.api_ok(qs, path):
                    return self.send_json({"error": "pair this extension in PIXORA settings first"}, 401)
                item = self.core.get((qs.get("id") or [""])[0])
                if not item:
                    return self.send_json({"error": "not found"}, 404)
                return self.send_json({"id": item["id"], "title": item.get("title", "Video"),
                                       "status": item.get("status", "Ready"),
                                       "progress": int(item.get("progress", 0) or 0),
                                       "failed": bool(item.get("error"))})
            if path == "/api/items":
                if not self.api_ok(qs, path):
                    return self.send_json({"error": "auth"}, 401)
                with self.core.lock:
                    items = [self.core.public(self.core.items[i]) for i in self.core.order]
                return self.send_json({"items": items})
            if path == "/api/kind":
                if not self.api_ok(qs, path):
                    return self.send_json({"error": "auth"}, 401)
                it = self.core.get((qs.get("id") or [""])[0])
                if not it:
                    return self.send_json({"error": "not found"}, 404)
                if needs_site_player(it.get("page")) and not (it.get("media") or it.get("candidates")):
                    return self.send_json({"kind": "page", "url": browser_page_url(it.get("page"))})
                try:
                    return self.send_json({"kind": kind_of(self.core.phone_link(it)),
                                           "url": browser_page_url(it.get("page"))})
                except Exception as e:
                    msg = str(e)
                    if re.search(r"Unsupported URL", msg, re.I) and not (it.get("candidates") or []):
                        return self.send_json({"kind": "page", "url": browser_page_url(it.get("page"))})
                    hint = hint_for(msg)
                    return self.send_json({"error": msg[:200] + ((" - " + hint) if hint else "")})
            if path == "/api/media-link":
                if not self.api_ok(qs, path):
                    return self.send_json({"error": "auth"}, 401)
                item_id = (qs.get("id") or [""])[0]
                # Accept the item id from the JSON query only for compatibility with existing clients.
                if not item_id:
                    return self.send_json({"error": "missing item id"}, 400)
                if not self.core.get(item_id):
                    return self.send_json({"error": "not found"}, 404)
                access = self.core.issue_media_token(item_id)
                return self.send_json({"path": f"/stream/{urllib.parse.quote(item_id)}?a={urllib.parse.quote(access)}"})
            if path.startswith("/stream/"):
                it = self.core.get(path[len("/stream/"):])
                if not it:
                    return self.send_json({"error": "not found"}, 404)
                access = (qs.get("a") or [""])[0]
                if not self.session_ok() and not self.core.media_token_ok(access, it["id"]):
                    return self.send_json({"error": "auth"}, 401)
                try:
                    media_url = self.core.media_token_url(access, it["id"])
                    if not media_url:
                        media_url = self.core.phone_link(it)
                except Exception as e:
                    msg = str(e)
                    hint = hint_for(msg)
                    if re.search(r"Unsupported URL", msg, re.I) and not (it.get("candidates") or []):
                        if "text/html" in (self.headers.get("Accept") or "").lower():
                            self.send_response(302)
                            self.send_header("Location", f"/player?id={urllib.parse.quote(it['id'])}")
                            self.end_headers()
                            return
                        hint = ("No stream was detected yet. Open the page in PIXORA Browser, start the video, "
                                "wait until the stream is detected, then choose Play detected stream. "
                                "If the extension still detects 0 streams, the site may not expose a compatible stream.")
                    self.core.set(it, "error: " + msg[:90], msg + (("\n\nWhat to try: " + hint) if hint else ""))
                    return self.send_json({"error": msg[:240]}, 502)
                return self.proxy(it, media_url, qs.get("dl"), access=access)
            if path == "/p":
                it = self.core.get((qs.get("id") or [""])[0])
                if not it:
                    return self.send_json({"error": "not found"}, 404)
                access = (qs.get("a") or [""])[0]
                if not self.session_ok() and not self.core.media_token_ok(access, it["id"]):
                    return self.send_json({"error": "auth"}, 401)
                return self.proxy(it, unb64((qs.get("u") or [""])[0]), None, access=access)
            self.send_json({"error": "not found"}, 404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:
            self.core.log("server error: " + str(e))
            try:
                self.send_json({"error": str(e)[:200]}, 502)
            except Exception:
                pass

    def do_POST(self):
        if not self.host_ok():
            return self.send_json({"error": "bad host"}, 403)
        u = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(u.query)
        d = self.body_json()
        if u.path == "/api/session":
            if not self.core.remote_access and self.client_address[0] not in LOCAL_IPS:
                return self.send_json({"error": "remote access is disabled"}, 403)
            if not self.core.verify_pin(d.get("pin"), self.client_address[0]):
                return self.send_json({"error": "invalid PIN or temporarily locked"}, 401)
            token = secrets.token_urlsafe(32)
            with self.core.auth_lock:
                self.core.sessions[token] = (self.client_address[0], time.time() + 43200)
            return self.send_json({"ok": True}, extra_headers={
                "Set-Cookie": f"ltvlc_session={token}; Path=/; Max-Age=43200; HttpOnly; SameSite=Strict"
            })
        if u.path == "/api/logout":
            raw = self.headers.get("Cookie") or ""
            with self.core.auth_lock:
                for part in raw.split(";"):
                    key, sep, value = part.strip().partition("=")
                    if sep and key == "ltvlc_session":
                        self.core.sessions.pop(value, None)
            return self.send_json({"ok": True}, extra_headers={
                "Set-Cookie": "ltvlc_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict"
            })
        if u.path == "/api/extension/pair":
            origin = self.extension_origin()
            if self.origin_kind() != "ext" or not origin or self.client_address[0] not in LOCAL_IPS:
                return self.send_json({"error": "extension pairing is allowed only from this PC"}, 403)
            if not self.core.verify_pin(d.get("pin"), self.client_address[0]):
                return self.send_json({"error": "incorrect PIN or temporarily locked"}, 401)
            try:
                token = self.core.pair_extension(origin)
                return self.send_json({"ok": True, "token": token})
            except Exception as e:
                return self.send_json({"error": str(e)[:160]}, 500)
        if not self.api_ok(qs, u.path):
            return self.send_json({"error": "auth"}, 401)
        try:
            if u.path == "/api/extension/unpair":
                if not self.core.unpair_extension(self.extension_origin()):
                    return self.send_json({"error": "PIXORA could not save the security change"}, 500)
                return self.send_json({"ok": True})
            if u.path == "/api/desktop/handshake":
                if not self.engine_ok():
                    return self.send_json({"error": "engine authentication required"}, 401)
                challenge = str(d.get("challenge") or "")
                if not re.fullmatch(r"[0-9a-f]{32,128}", challenge):
                    return self.send_json({"error": "invalid challenge"}, 400)
                proof = hmac.new(self.core.engine_token.encode(),
                                 f"{challenge}:{os.getpid()}".encode(), hashlib.sha256).hexdigest()
                return self.send_json({"ok": True, "pid": os.getpid(), "proof": proof})
            if u.path == "/api/desktop/shutdown":
                if not self.engine_ok():
                    return self.send_json({"error": "engine authentication required"}, 401)
                self.core.stop_vlc_embedded()
                self.core.shutdown_event.set()
                threading.Thread(target=self.core.server.shutdown, daemon=True).start()
                return self.send_json({"ok": True})
            if u.path in ("/api/convert/start", "/api/convert/cancel"):
                if not self.engine_ok():
                    return self.send_json({"error": "engine authentication required"}, 401)
                if u.path == "/api/convert/start":
                    return self.send_json(self.core.start_conversion(d), 202)
                cancelled = self.core.cancel_conversion(str(d.get("id") or ""))
                return self.send_json({"ok": cancelled})
            if u.path == "/api/desktop/vlc":
                if not self.engine_ok():
                    return self.send_json({"error": "engine authentication required"}, 401)
                if d.get("action") == "stop":
                    self.core.stop_vlc_embedded()
                    return self.send_json({"ok": True})
                if d.get("action") == "pause":
                    self.core.pause_vlc_embedded()
                    return self.send_json({"ok": True})
                if d.get("action") == "seek":
                    position = self.core.seek_vlc_embedded(d.get("time_ms"))
                    return self.send_json({"ok": True, "time_ms": position})
                if d.get("action") == "seek_relative":
                    position = self.core.seek_vlc_relative(d.get("seconds"))
                    return self.send_json({"ok": True, "time_ms": position})
                if d.get("action") == "volume":
                    volume = self.core.set_vlc_volume(d.get("volume"))
                    return self.send_json({"ok": True, "volume": volume})
                if d.get("action") == "mute":
                    self.core.set_vlc_mute(d.get("muted"))
                    return self.send_json({"ok": True})
                if d.get("action") == "rate":
                    self.core.set_vlc_rate(d.get("rate"))
                    return self.send_json({"ok": True})
                if d.get("action") == "audio_track":
                    self.core.select_vlc_track("audio", d.get("track_id"))
                    return self.send_json({"ok": True})
                if d.get("action") == "subtitle_track":
                    self.core.select_vlc_track("subtitle", d.get("track_id"))
                    return self.send_json({"ok": True})
                if d.get("action") == "aspect_ratio":
                    aspect = self.core.set_vlc_aspect_ratio(d.get("aspect"))
                    return self.send_json({"ok": True, "aspect": aspect})
                if d.get("action") == "next_frame":
                    self.core.step_vlc_frame()
                    return self.send_json({"ok": True})
                if d.get("action") == "subtitle_delay":
                    delay = self.core.adjust_vlc_subtitle_delay(d.get("delta_ms"))
                    return self.send_json({"ok": True, "subtitle_delay_ms": delay})
                if d.get("action") == "snapshot":
                    path = self.core.take_vlc_snapshot(d.get("path"))
                    return self.send_json({"ok": True, "path": path})
                if d.get("action") == "start_recording":
                    path = self.core.start_vlc_recording(d.get("path"))
                    return self.send_json({"ok": True, "path": path})
                if d.get("action") == "stop_recording":
                    path = self.core.stop_vlc_recording()
                    return self.send_json({"ok": True, "path": path})
                if d.get("action") == "bind":
                    handle = str(d.get("window_handle") or "")
                    try:
                        native_handle = int(handle, 16)
                        if native_handle <= 0:
                            raise ValueError("empty native handle")
                    except ValueError:
                        return self.send_json({"error": "invalid player surface"}, 400)
                    try:
                        with self.core._vlc_lock:
                            self.core.embedded_hwnd = format(native_handle, "x")
                            if self.core._vlc_player is not None:
                                self.core._vlc_player.set_hwnd(native_handle)
                    except Exception as e:
                        return self.send_json({"error": "could not reconnect the internal video surface: " + str(e)}, 500)
                    return self.send_json({"ok": True})
                return self.send_json({"error": "unsupported action"}, 400)
            if u.path == "/api/add":
                it = self.core.add_item(d)
                action = d.get("action", "none")
                if action == "download":
                    output_format = str(d.get("download_format") or "").lower().lstrip(".")
                    if output_format and output_format not in CONVERT_FORMATS:
                        return self.send_json({"error": "Choose a supported download format"}, 400)
                    it["_download_format"] = output_format
                self.core.log(f"API add ({action}) from {domain(it['page'] or it['media'])} "
                              f"[{len(it.get('candidates') or [])} detected streams]")
                if action == "vlc_play":
                    if not self.engine_ok():
                        return self.send_json({"error": "embedded VLC is available from the desktop app only"}, 403)
                if action in ("play", "download", "quick_play", "vlc_play"):
                    self.core.run_async(it, action)
                share_links = self.core.share_endpoints(it)
                return self.send_json({"ok": True, "id": it["id"], "phone": self.core.phone_url(),
                                       "share_url": share_links[0]["url"] if share_links else "", "share_links": share_links,
                                       "ytdlp": bool(ytdlp_cmd())})
            if u.path == "/api/action":
                it = self.core.get(str(d.get("id") or ""))
                if not it:
                    return self.send_json({"error": "not found"}, 404)
                action = d.get("action")
                if action == "remove":
                    self.core.remove(it["id"])
                elif action in ("play", "download", "quick_play"):
                    if action == "download":
                        output_format = str(d.get("download_format") or "").lower().lstrip(".")
                        if output_format and output_format not in CONVERT_FORMATS:
                            return self.send_json({"error": "Choose a supported download format"}, 400)
                        it["_download_format"] = output_format
                    self.core.run_async(it, action)
                return self.send_json({"ok": True})
            if u.path == "/api/desktop/settings":
                if not self.engine_ok():
                    return self.send_json({"error": "engine authentication required"}, 401)
                allowed = {"quality", "download_dir", "vlc", "cookies_browser", "cookies_file",
                           "accent", "autoplay_clip", "on_top", "theme", "remote_access",
                           "default_download_format", "download_subtitles", "subtitle_languages", "save_thumbnail"}
                updates = {key: d[key] for key in allowed.intersection(d)}
                if "quality" in updates and updates["quality"] not in QUALITIES:
                    return self.send_json({"error": "Choose one of the listed video quality options"}, 400)
                if "theme" in updates and updates["theme"] not in ("dark", "light"):
                    return self.send_json({"error": "Choose dark or light appearance"}, 400)
                if "cookies_browser" in updates and updates["cookies_browser"] not in BROWSERS:
                    return self.send_json({"error": "Choose a supported browser"}, 400)
                if "accent" in updates and updates["accent"] not in ("#1685e8", "#7c5cff", "#17a673"):
                    return self.send_json({"error": "Choose a supported accent color"}, 400)
                if "remote_access" in updates and not isinstance(updates["remote_access"], bool):
                    return self.send_json({"error": "Remote access must be enabled or disabled"}, 400)
                if "default_download_format" in updates:
                    value = updates["default_download_format"]
                    if not isinstance(value, str) or value not in ({"ask", "original"} | CONVERT_FORMATS):
                        return self.send_json({"error": "Choose a supported default download format"}, 400)
                for key in ("download_subtitles", "save_thumbnail"):
                    if key in updates and not isinstance(updates[key], bool):
                        return self.send_json({"error": key.replace("_", " ") + " must be enabled or disabled"}, 400)
                if "subtitle_languages" in updates:
                    languages = normalize_subtitle_languages(updates["subtitle_languages"])
                    if languages is None:
                        return self.send_json({"error": "Use comma-separated subtitle language codes, such as ar,en or ar.*,en.*"}, 400)
                    updates["subtitle_languages"] = languages
                for key in ("download_dir", "vlc", "cookies_file"):
                    if key in updates and not isinstance(updates[key], str):
                        return self.send_json({"error": "Settings paths must be text"}, 400)
                    if key in updates:
                        updates[key] = updates[key].strip()
                download_dir = updates.get("download_dir", "")
                if download_dir:
                    try:
                        os.makedirs(download_dir, exist_ok=True)
                    except OSError as e:
                        return self.send_json({"error": "Cannot create the download folder: " + str(e)}, 400)
                    if not os.path.isdir(download_dir):
                        return self.send_json({"error": "The download folder is not a folder"}, 400)
                vlc_path = updates.get("vlc", "")
                if vlc_path and (os.path.basename(vlc_path).lower() != "vlc.exe" or not os.path.isabs(vlc_path)
                                 or ".." in os.path.normpath(vlc_path).split(os.sep) or not os.path.isfile(vlc_path)):
                    return self.send_json({"error": "VLC executable was not found at that path"}, 400)
                cookies_file = updates.get("cookies_file", "")
                if cookies_file and (not os.path.isabs(cookies_file) or ".." in os.path.normpath(cookies_file).split(os.sep)
                                     or not os.path.isfile(cookies_file) or not cookies_file.lower().endswith(".txt")):
                    return self.send_json({"error": "Choose an existing cookies.txt file"}, 400)
                with _CONFIG_LOCK:
                    old = dict(self.core.cfg)
                    self.core.cfg.update(updates)
                    if not save_config(self.core.cfg):
                        self.core.cfg.clear()
                        self.core.cfg.update(old)
                        return self.send_json({"error": "Settings could not be written to the config file"}, 500)
                restart_remote = "remote_access" in updates and bool(updates["remote_access"]) != self.core.remote_access
                if restart_remote:
                    self.core.remote_access = bool(updates["remote_access"])
                result = self.send_json({"ok": True})
                if restart_remote:
                    threading.Thread(target=restart_server, args=(self.core,), daemon=True).start()
                return result
            self.send_json({"error": "not found"}, 404)
        except ValueError as e:
            self.send_json({"error": str(e)}, 400)
        except OSError as e:
            self.send_json({"error": "Could not save or access application data: " + str(e)}, 500)
        except Exception as e:
            self.core.log("request failed: " + str(e))
            self.send_json({"error": str(e)[:240] or "request failed"}, 500)

    # ----- stream proxy -----
    def proxy(self, it, url, dl, access=""):
        target = urllib.parse.urlsplit(str(url or ""))
        if target.scheme not in ("http", "https") or not target.hostname or target.username or target.password:
            return self.send_json({"error": "Only HTTP or HTTPS media streams are supported"}, 400)
        headers = {"User-Agent": it.get("ua") or UA}
        referer = it.get("referer") or it.get("page") or ""
        if referer:
            headers["Referer"] = referer
            try:
                origin = urllib.parse.urlsplit(referer)
                if origin.scheme in ("http", "https") and origin.netloc:
                    headers["Origin"] = f"{origin.scheme}://{origin.netloc}"
            except ValueError:
                pass
        rng = self.headers.get("Range")
        if rng:
            headers["Range"] = rng
        if self.headers.get("If-Range"):
            headers["If-Range"] = self.headers["If-Range"]
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30)
        except urllib.error.HTTPError as e:
            r = e
        if urllib.parse.urlsplit(r.geturl()).scheme not in ("http", "https"):
            try:
                r.close()
            except Exception:
                pass
            return self.send_json({"error": "The media server redirected to an unsupported URL"}, 400)
        ctype = r.headers.get("Content-Type", "") or ""
        code = getattr(r, "status", None) or getattr(r, "code", 200)
        if code >= 400:
            self.core.log(f"Media server rejected playback with HTTP {code}")
            self.core.set(it, "error: media server returned HTTP " + str(code),
                          f"The media server returned HTTP {code}. The stream may have expired or require playback in the source website.")
        is_m3u8 = ".m3u8" in url.lower().split("?")[0] or "mpegurl" in ctype.lower()
        if is_m3u8 and code == 200:
            body = r.read().decode("utf-8", "ignore")
            data = rewrite_m3u8(body, r.geturl(), it["id"], access=access).encode()
            return self.send_bytes(200, data, "application/vnd.apple.mpegurl")
        self.send_response(code)
        for h in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
            v = r.headers.get(h)
            if v:
                self.send_header(h, v)
        if dl:
            name = urllib.parse.quote(re.sub(r'[\\/:*?"<>|]+', " ", it["title"])[:100] + ".mp4")
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{name}")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            while True:
                chunk = r.read(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        finally:
            try:
                r.close()
            except Exception:
                pass


def start_server(core, port):
    Handler.core = core
    last = None
    host = "0.0.0.0" if core.remote_access else "127.0.0.1"
    for p in range(port, port + 11):
        try:
            srv = ThreadingHTTPServer((host, p), Handler)
            srv.daemon_threads = True
            core.port = srv.server_address[1]
            core.server = srv
            core.server_thread = threading.Thread(target=srv.serve_forever, daemon=True)
            core.server_thread.start()
            return srv
        except OSError as e:
            last = e
    raise last


def restart_server(core):
    old = core.server
    if old:
        try:
            old.shutdown()
            if core.server_thread:
                core.server_thread.join(timeout=2)
            old.server_close()
        except OSError:
            pass
    server = start_server(core, core.port)
    core.cfg["port"] = core.port
    save_config(core.cfg)
    core.log("Remote sharing is " + ("enabled" if core.remote_access else "disabled"))
    return server


def run_backend_only():
    cfg = load_config()
    core = Core(cfg, lambda: None)
    server = start_server(core, core.port)
    cfg["port"] = core.port
    save_config(cfg)
    core.log(f"{APP_NAME} background service started on port {core.port}")
    threading.Thread(target=core.ensure_components, daemon=True).start()
    try:
        while not core.shutdown_event.wait(1):
            # If the desktop disappears unexpectedly, release the listener shortly after.
            if time.monotonic() - core.last_engine_seen > 30:
                break
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        if core.server_thread:
            core.server_thread.join(timeout=2)
        server.server_close()


# =====================================================================
#  desktop UI
# =====================================================================
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME}  -  by {AUTHOR}")
        self.geometry("1080x760")
        self.minsize(940, 650)
        self.configure(bg=BG)

        self.q = queue.Queue()
        self.cfg = load_config()
        self.core = Core(self.cfg, lambda: self.ui(self.refresh_tree))
        self.quality = tk.StringVar(value=self.cfg.get("quality", list(QUALITIES)[0]))
        self.quality.trace_add("write", lambda *a: self.cfg.__setitem__("quality", self.quality.get()))
        self.autoplay_clip = tk.BooleanVar(value=self.cfg.get("autoplay_clip", False))
        self.on_top = tk.BooleanVar(value=self.cfg.get("on_top", False))
        self.compact_rows = tk.BooleanVar(value=self.cfg.get("compact_rows", False))
        global ACCENT, ACCENT_HOVER
        ACCENT = self.cfg.get("accent", ACCENT)
        ACCENT_HOVER = {"#1685e8": "#3298f4", "#7c5cff": "#9279ff",
                        "#17a673": "#2bbc87"}.get(ACCENT, "#3298f4")
        self.url_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Ready")
        self.last_clip = ""

        self._style()
        self._build()

        self.srv = None
        try:
            self.srv = start_server(self.core, self.core.port)
            self.cfg["port"] = self.core.port
        except OSError as e:
            self.status("Could not start the local server: " + str(e)[:80], BAD)
        self.refresh_net()
        self.refresh_tree()
        self.attributes("-topmost", self.on_top.get())
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(150, self._pump)
        self.after(1000, self._watch_clipboard)
        self.bind("<Return>", lambda e: self.do_play())
        threading.Thread(target=self._bootstrap, daemon=True).start()

    # ----- thread-safe UI queue -----
    def ui(self, fn, *a):
        self.q.put((fn, a))

    def _pump(self):
        try:
            while True:
                fn, a = self.q.get_nowait()
                fn(*a)
        except queue.Empty:
            pass
        self.after(150, self._pump)

    def status(self, text, color=MUTED):
        self.ui(self._set_status, text, color)

    def _set_status(self, text, color):
        self.status_var.set(text)
        self.status_lbl.configure(foreground=color)

    def _bootstrap(self):
        """First run: download yt-dlp + Deno automatically; daily yt-dlp update."""
        errs = self.core.ensure_components(lambda t: self.status(t))
        if errs:
            self.status("Setup problem: " + errs[0][:100] + "  (see Logs)", BAD)
        else:
            self.status("Ready", GOOD)

    # ----- build -----
    def _style(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except Exception:
            pass
        s.configure(".", background=BG, foreground=FG, fieldbackground=FIELD)
        s.configure("TFrame", background=BG)
        s.configure("Card.TFrame", background=PANEL)
        s.configure("TLabel", background=BG, foreground=FG, font=("Segoe UI", 10))
        s.configure("Muted.TLabel", foreground=MUTED)
        s.configure("Card.TLabel", background=PANEL, foreground=FG, font=("Segoe UI", 10))
        s.configure("CardMuted.TLabel", background=PANEL, foreground=MUTED)
        s.configure("Title.TLabel", font=("Segoe UI", 20, "bold"))
        s.configure("Section.TLabel", font=("Segoe UI", 11, "bold"))
        s.configure("Accent.TButton", background=ACCENT, foreground="white",
                    font=("Segoe UI", 10, "bold"), padding=(16, 9), borderwidth=0)
        s.map("Accent.TButton", background=[("active", ACCENT_HOVER)])
        s.configure("TButton", background=PANEL, foreground=FG, padding=(11, 7), borderwidth=0,
                    font=("Segoe UI", 10))
        s.map("TButton", background=[("active", "#34343e")])
        s.configure("TCheckbutton", background=PANEL, foreground=FG, font=("Segoe UI", 10))
        s.map("TCheckbutton", background=[("active", PANEL)])
        s.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=FG,
                    arrowcolor=FG, padding=6)
        s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG,
                    rowheight=34 if not self.compact_rows.get() else 27, borderwidth=0,
                    font=("Segoe UI", 10))
        s.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", "white")])
        s.configure("Treeview.Heading", background=BG, foreground=MUTED, relief="flat",
                    font=("Segoe UI", 9, "bold"), padding=(8, 8))
        s.map("Treeview.Heading", background=[("active", BG)])

    def _build(self):
        shell = tk.Frame(self, bg=BG)
        shell.pack(fill="both", expand=True)
        self.sidebar = tk.Frame(shell, bg=SIDEBAR, width=216)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        tk.Label(self.sidebar, text=APP_NAME, bg=SIDEBAR, fg=FG,
                 font=("Segoe UI", 17, "bold")).pack(anchor="w", padx=20, pady=(24, 2))
        tk.Label(self.sidebar, text=f"made by {AUTHOR}", bg=SIDEBAR, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w", padx=20, pady=(0, 24))
        self.nav_buttons = {}
        self._nav_button("Library", "Library")
        tk.Label(self.sidebar, text="PREFERENCES", bg=SIDEBAR, fg="#777985",
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=20, pady=(22, 8))
        for label in ("General", "Appearance", "Notifications"):
            self._nav_button(label, label)
        tk.Frame(self.sidebar, bg="#292932", height=1).pack(fill="x", padx=18, pady=(20, 12))
        for label, command in (("Setup & Diagnostics", self.open_diag), ("Logs", self.open_logs)):
            tk.Button(self.sidebar, text=label, command=command, bg=SIDEBAR, fg=MUTED,
                      activebackground=SIDEBAR, activeforeground=FG, relief="flat", bd=0,
                      anchor="w", padx=20, pady=8, font=("Segoe UI", 9)).pack(fill="x")
        tk.Label(self.sidebar, text=f"v{VERSION}", bg=SIDEBAR, fg="#777985",
                 font=("Segoe UI", 8)).pack(side="bottom", anchor="w", padx=20, pady=16)

        main = tk.Frame(shell, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        self.page_host = tk.Frame(main, bg=BG)
        self.page_host.pack(fill="both", expand=True, padx=32, pady=(27, 10))
        self.status_lbl = tk.Label(main, textvariable=self.status_var, bg=BG, fg=MUTED,
                                   font=("Segoe UI", 9), anchor="w")
        self.status_lbl.pack(fill="x", padx=32, pady=(0, 14))
        self.pages = {name: tk.Frame(self.page_host, bg=BG)
                      for name in ("Library", "General", "Appearance", "Notifications")}
        self._build_library_page(self.pages["Library"])
        self._build_general_page(self.pages["General"])
        self._build_appearance_page(self.pages["Appearance"])
        self._build_notifications_page(self.pages["Notifications"])
        self._show_page("Library")

    def _nav_button(self, label, page):
        button = tk.Button(self.sidebar, text=label, command=lambda: self._show_page(page),
                           bg=SIDEBAR, fg="#c6c7cf", activebackground=SIDEBAR,
                           activeforeground=FG, relief="flat", bd=0, anchor="w",
                           padx=20, pady=9, font=("Segoe UI", 10))
        button.pack(fill="x", padx=10, pady=2)
        self.nav_buttons[page] = button

    def _show_page(self, name):
        for page in self.pages.values():
            page.pack_forget()
        self.pages[name].pack(fill="both", expand=True)
        for key, button in self.nav_buttons.items():
            active = key == name
            button.configure(bg=ACCENT if active else SIDEBAR,
                             fg="white" if active else "#c6c7cf",
                             activebackground=ACCENT if active else SIDEBAR)
        self.current_page = name

    def _page_header(self, parent, title, subtitle):
        tk.Label(parent, text=title, bg=BG, fg=FG,
                 font=("Segoe UI", 20, "bold")).pack(anchor="w")
        tk.Label(parent, text=subtitle, bg=BG, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(5, 18))

    def _card(self, parent, pad=16):
        return tk.Frame(parent, bg=PANEL, padx=pad, pady=pad,
                        highlightthickness=1, highlightbackground=EDGE)

    def _setting_row(self, parent, title, subtitle=""):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=9)
        labels = tk.Frame(row, bg=PANEL)
        labels.pack(side="left", fill="x", expand=True)
        tk.Label(labels, text=title, bg=PANEL, fg=FG,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")
        if subtitle:
            tk.Label(labels, text=subtitle, bg=PANEL, fg=MUTED,
                     font=("Segoe UI", 9), wraplength=470, justify="left").pack(anchor="w", pady=(3, 0))
        return row

    def _build_library_page(self, page):
        self._page_header(page, "Library", "Play, download, or share videos across your devices.")
        add = self._card(page, 14)
        add.pack(fill="x", pady=(0, 12))
        tk.Label(add, text="Video link", bg=PANEL, fg=FG,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))
        row = tk.Frame(add, bg=PANEL)
        row.pack(fill="x")
        self.entry = tk.Entry(row, textvariable=self.url_var, bg=FIELD, fg=FG,
                              insertbackground=FG, relief="flat", font=("Segoe UI", 11),
                              highlightthickness=1, highlightbackground=EDGE,
                              highlightcolor=ACCENT)
        self.entry.pack(side="left", fill="x", expand=True, ipady=9)
        ttk.Button(row, text="Paste", command=self.paste).pack(side="left", padx=(8, 0))
        ttk.Button(row, text="Clear", command=lambda: self.url_var.set("")).pack(side="left", padx=(6, 0))
        actions = tk.Frame(add, bg=PANEL)
        actions.pack(fill="x", pady=(10, 0))
        ttk.Button(actions, text="Quick Play", style="Accent.TButton", command=self.do_play_internal).pack(side="left")
        ttk.Button(actions, text="Play in VLC", command=self.do_play).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="Download", command=self.do_download).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="Share", command=self.do_add).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="Copy link", command=self.do_copy).pack(side="left", padx=(8, 0))

        share = self._card(page, 14)
        share.pack(fill="x", pady=(0, 14))
        top = tk.Frame(share, bg=PANEL)
        top.pack(fill="x")
        tk.Label(top, text="Share on your Wi-Fi", bg=PANEL, fg=FG,
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Button(top, text="Copy address", command=self.copy_addr).pack(side="right")
        self.net_lbl = tk.Label(share, text="", bg=PANEL, fg=MUTED,
                                font=("Segoe UI", 9), anchor="w")
        self.net_lbl.pack(fill="x", pady=(8, 2))
        self.pin_lbl = tk.Label(share, text="", bg=PANEL, fg=FG,
                                font=("Segoe UI", 9, "bold"), anchor="w")
        self.pin_lbl.pack(fill="x")

        lib_head = tk.Frame(page, bg=BG)
        lib_head.pack(fill="x", pady=(0, 7))
        tk.Label(lib_head, text="Saved videos", bg=BG, fg=FG,
                 font=("Segoe UI", 12, "bold")).pack(side="left")
        tk.Label(lib_head, text="Double-click a row to quick play", bg=BG, fg=MUTED,
                 font=("Segoe UI", 9)).pack(side="left", padx=(10, 0))
        tf = ttk.Frame(page)
        tf.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tf, columns=("title", "source", "status"), show="headings",
                                 selectmode="browse")
        for c, w, title in (("title", 450, "Title"), ("source", 180, "Source"), ("status", 220, "Status")):
            self.tree.heading(c, text=title)
            self.tree.column(c, width=w, anchor="w")
        sb = ttk.Scrollbar(tf, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-Button-1>", lambda e: self.lib_play_internal())
        tools = tk.Frame(page, bg=BG)
        tools.pack(fill="x", pady=(10, 0))
        ttk.Button(tools, text="Quick Play", command=self.lib_play_internal).pack(side="left")
        ttk.Button(tools, text="Download", command=self.lib_download).pack(side="left", padx=(7, 0))
        ttk.Button(tools, text="Share", command=self.lib_share).pack(side="left", padx=(7, 0))
        ttk.Button(tools, text="Details", command=self.lib_details).pack(side="left", padx=(7, 0))
        ttk.Button(tools, text="Downloads folder", command=self.open_downloads).pack(side="left", padx=(7, 0))
        ttk.Button(tools, text="Remove", command=self.lib_remove).pack(side="left", padx=(7, 0))

    def _build_general_page(self, page):
        self._page_header(page, "General", "Choose how PIXORA handles video and downloads.")
        self.vlc_var = tk.StringVar(value=self.cfg.get("vlc") or find_vlc())
        self.dl_var = tk.StringVar(value=self.cfg.get("download_dir") or self.core.download_dir())
        self.ck_var = tk.StringVar(value=self.cfg.get("cookies_file", ""))
        self.br_var = tk.StringVar(value=self.cfg.get("cookies_browser", "auto"))
        panel = self._card(page, 18)
        panel.pack(fill="x", pady=(0, 12))

        def path_row(label, var, kind):
            row = self._setting_row(panel, label)
            line = tk.Frame(row, bg=PANEL)
            line.pack(side="right", padx=(20, 0))
            entry = tk.Entry(line, textvariable=var, bg=FIELD, fg=FG, insertbackground=FG,
                             relief="flat", width=36, font=("Segoe UI", 9))
            entry.pack(side="left", ipady=6)
            def browse():
                selected = filedialog.askdirectory() if kind == "dir" else filedialog.askopenfilename()
                if selected:
                    var.set(selected)
            ttk.Button(line, text="Browse", command=browse).pack(side="left", padx=(6, 0))

        path_row("VLC location", self.vlc_var, "file")
        path_row("Download folder", self.dl_var, "dir")
        row = self._setting_row(panel, "Video quality", "Used when a site offers multiple formats.")
        ttk.Combobox(row, textvariable=self.quality, values=list(QUALITIES), state="readonly",
                     width=32).pack(side="right", padx=(20, 0))
        row = self._setting_row(panel, "Cookies from browser", "Automatic tries local browser sessions only after a sign-in/access error.")
        ttk.Combobox(row, textvariable=self.br_var, values=BROWSERS, state="readonly",
                     width=16).pack(side="right", padx=(20, 0))
        path_row("cookies.txt file (optional)", self.ck_var, "file")
        tk.Label(panel, text="Automatic mode retries public links without cookies if Chrome is open. For signed-in videos, fully exit Chrome including background tasks, or use Firefox / a valid cookies.txt file.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", pady=(2, 4))
        ttk.Button(page, text="Save changes", style="Accent.TButton",
                   command=self.save_settings).pack(anchor="e", pady=(2, 0))

    def _build_appearance_page(self, page):
        self._page_header(page, "Appearance", "Adjust the look of PIXORA.")
        panel = self._card(page, 18)
        panel.pack(fill="x", pady=(0, 12))
        row = self._setting_row(panel, "Color theme", "Dark interface, matching the reference image.")
        tk.Label(row, text="Dark", bg="#19191f", fg=FG, padx=16, pady=6,
                 font=("Segoe UI", 9, "bold")).pack(side="right", padx=(10, 0))
        row = self._setting_row(panel, "Accent color", "Choose the active navigation color.")
        for color, hover in (("#1685e8", "#3298f4"), ("#7c5cff", "#9279ff"), ("#17a673", "#2bbc87")):
            tk.Button(row, text="  ", bg=color, activebackground=hover, relief="flat", bd=0,
                      command=lambda c=color, h=hover: self.choose_accent(c, h)).pack(side="right", padx=4)
        row = self._setting_row(panel, "Compact library rows", "Show more videos in the library at once.")
        ttk.Checkbutton(row, variable=self.compact_rows,
                        command=self.save_appearance).pack(side="right", padx=(20, 0))

    def _build_notifications_page(self, page):
        self._page_header(page, "Notifications", "Choose when PIXORA reacts to a new link.")
        panel = self._card(page, 18)
        panel.pack(fill="x", pady=(0, 12))
        row = self._setting_row(panel, "Auto-play copied links",
                                "Play a valid video link when you copy it to the clipboard.")
        ttk.Checkbutton(row, variable=self.autoplay_clip,
                        command=self.save_notifications).pack(side="right", padx=(20, 0))
        row = self._setting_row(panel, "Keep PIXORA on top",
                                "Keep the app window above other windows while it is open.")
        ttk.Checkbutton(row, variable=self.on_top, command=self.toggle_topmost).pack(side="right", padx=(20, 0))
        info = self._card(page, 18)
        info.pack(fill="x")
        tk.Label(info, text="Download progress and errors appear in the Library status column.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9), wraplength=650,
                 justify="left").pack(anchor="w")

    def choose_accent(self, color, hover):
        global ACCENT, ACCENT_HOVER
        ACCENT, ACCENT_HOVER = color, hover
        self.cfg["accent"] = color
        self._style()
        self._show_page("Appearance")
        save_config(self.cfg)
        self.status("Accent color updated", GOOD)

    def save_appearance(self):
        self.cfg["compact_rows"] = self.compact_rows.get()
        self._style()
        save_config(self.cfg)

    def save_notifications(self):
        self.cfg["autoplay_clip"] = self.autoplay_clip.get()
        save_config(self.cfg)

    def toggle_topmost(self):
        self.attributes("-topmost", self.on_top.get())
        self.cfg["on_top"] = self.on_top.get()
        save_config(self.cfg)

    def save_settings(self):
        self.cfg["vlc"] = self.vlc_var.get().strip()
        self.cfg["download_dir"] = self.dl_var.get().strip()
        self.cfg["cookies_file"] = self.ck_var.get().strip()
        self.cfg["cookies_browser"] = self.br_var.get()
        self.cfg["quality"] = self.quality.get()
        save_config(self.cfg)
        self.status("Settings saved", GOOD)

    # ----- network / tree -----
    def refresh_net(self):
        self.net_lbl.configure(
            text=f"Open {self.core.phone_url()} on a device on this Wi-Fi")
        self.pin_lbl.configure(text=f"Connection PIN: {self.core.pin}")

    def copy_addr(self):
        self._clip(self.core.phone_url())
        self.status("Address copied", GOOD)

    def refresh_tree(self):
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        with self.core.lock:
            for i in self.core.order:
                it = self.core.items[i]
                self.tree.insert("", "end", iid=i, values=(
                    it["title"], domain(it["media"] or it["page"]), it.get("status", "")))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])

    def selected(self):
        sel = self.tree.selection()
        if not sel:
            self.status("Select a video in the library first", BAD)
            return None
        return self.core.get(sel[0])

    # ----- actions from the URL box -----
    def _url_item(self):
        url = normalize_url(self.url_var.get())
        if not looks_like_url(url):
            self.status("Enter a valid link starting with http:// or https://", BAD)
            return None
        if url != self.url_var.get():
            self.url_var.set(url)
        return self.core.add_item({"page": url})

    def do_play(self):
        it = self._url_item()
        if it:
            self.core.run_async(it, "play")
            self.status("Resolving and opening VLC... (watch the Status column)")

    def do_play_internal(self):
        it = self._url_item()
        if it:
            try:
                self.core.play_internal(it)
                self.status("Opened the built-in web player", GOOD)
            except Exception as e:
                self.status("Could not open the player: " + str(e)[:100], BAD)

    def do_download(self):
        it = self._url_item()
        if it:
            self.core.run_async(it, "download")
            self.status("Download started")

    def do_add(self):
        it = self._url_item()
        if it:
            self.status("Added. Open the phone page to stream it", GOOD)

    def do_copy(self):
        it = self._url_item()
        if not it:
            return
        self.status("Fetching direct link...")

        def work():
            try:
                links = self.core.resolve(it, self.core.fmt())
                self.ui(self._clip, "\n".join(links))
                self.status("Direct link copied", GOOD)
            except Exception as e:
                self.core.log("copy link failed: " + str(e))
                self.status("Failed: " + str(e)[:110] + "  (see Logs)", BAD)
        threading.Thread(target=work, daemon=True).start()

    def _clip(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)

    def paste(self):
        try:
            self.url_var.set(self.clipboard_get().strip())
        except tk.TclError:
            self.status("Clipboard is empty", BAD)

    # ----- library actions -----
    def lib_play(self):
        it = self.selected()
        if it:
            self.core.run_async(it, "play")

    def lib_play_internal(self):
        it = self.selected()
        if it:
            self.core.run_async(it, "quick_play")

    def lib_download(self):
        it = self.selected()
        if it:
            self.core.run_async(it, "download")

    def lib_copy_phone(self):
        it = self.selected()
        if it:
            self._clip(f"{self.core.phone_url()}/?id={it['id']}")
            self.status("Stream link copied (works in VLC > Network Stream)", GOOD)

    def lib_share(self):
        it = self.selected()
        if not it:
            return
        url = f"{self.core.phone_url()}/?id={it['id']}"
        win = tk.Toplevel(self)
        win.title("Share video")
        win.configure(bg=BG)
        win.geometry("580x245")
        win.transient(self)
        pad = tk.Frame(win, bg=BG, padx=22, pady=20)
        pad.pack(fill="both", expand=True)
        tk.Label(pad, text="Share video", bg=BG, fg=FG,
                 font=("Segoe UI", 17, "bold")).pack(anchor="w")
        tk.Label(pad, text="The recipient must be on the same Wi-Fi network.",
                 bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 14))
        value = tk.Entry(pad, bg=FIELD, fg=FG, insertbackground=FG, relief="flat",
                         font=("Segoe UI", 9))
        value.pack(fill="x", ipady=9)
        value.insert(0, url)
        value.configure(state="readonly")
        row = tk.Frame(pad, bg=BG)
        row.pack(fill="x", pady=(14, 0))
        ttk.Button(row, text="Copy video link", style="Accent.TButton",
                   command=lambda: (self._clip(url), self.status("Share link copied", GOOD))).pack(side="left")
        ttk.Button(row, text="Copy phone address",
                   command=lambda: (self._clip(self.core.phone_url()), self.status("Phone address copied", GOOD))).pack(side="left", padx=(8, 0))
        ttk.Button(row, text="Close", command=win.destroy).pack(side="right")

    def lib_remove(self):
        it = self.selected()
        if it:
            self.core.remove(it["id"])

    def lib_details(self):
        it = self.selected()
        if not it:
            return
        win = self._text_window(f"Details - {it['title'][:50]}", 640, 360)
        info = [
            f"Title:   {it['title']}",
            f"Page:    {it['page']}",
            f"Stream:  {it['media'] or '(resolved by yt-dlp)'}",
            f"Detected streams from extension: {len(it.get('candidates') or [])}",
            f"Status:  {it.get('status', '')}",
            "",
            it.get("error") or "No error recorded.",
        ]
        win.insert("1.0", "\n".join(info))

    def open_downloads(self):
        d = self.core.download_dir()
        try:
            os.startfile(d)
        except Exception:
            self.status("Downloads folder: " + d)

    # ----- clipboard watcher -----
    def _watch_clipboard(self):
        try:
            clip = self.clipboard_get().strip()
        except tk.TclError:
            clip = ""
        if clip and clip != self.last_clip and looks_like_url(clip):
            self.last_clip = clip
            if self.autoplay_clip.get():
                self.url_var.set(clip)
                self.do_play()
        self.after(1000, self._watch_clipboard)

    # ----- text window helper -----
    def _text_window(self, title, w=720, h=460):
        win = tk.Toplevel(self)
        win.title(title)
        win.configure(bg=BG)
        win.geometry(f"{w}x{h}")
        box = tk.Text(win, bg=FIELD, fg=FG, insertbackground=FG, relief="flat", font=("Consolas", 9),
                      wrap="word", padx=10, pady=8)
        box.pack(fill="both", expand=True, padx=12, pady=12)
        return box

    # ----- logs -----
    def open_logs(self):
        win = tk.Toplevel(self)
        win.title("Logs")
        win.configure(bg=BG)
        win.geometry("820x520")
        box = tk.Text(win, bg=FIELD, fg=FG, insertbackground=FG, relief="flat", font=("Consolas", 9),
                      wrap="word", padx=10, pady=8)
        box.pack(fill="both", expand=True, padx=12, pady=(12, 6))
        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=12, pady=(0, 12))

        def fill():
            if not win.winfo_exists():
                return
            at_end = box.yview()[1] > 0.98
            box.delete("1.0", "end")
            header = (f"{APP_NAME} v{VERSION}  yt-dlp={ytdlp_version() or 'missing'}  "
                      f"deno={'yes' if deno_path() else 'no'}  ffmpeg={'yes' if ffmpeg_path() else 'no'}  "
                      f"vlc={'yes' if (self.cfg.get('vlc') or find_vlc()) else 'no'}\n" + "-" * 60 + "\n")
            box.insert("1.0", header + "\n".join(self.core.logs))
            if at_end:
                box.see("end")
            win.after(1500, fill)

        def copy_all():
            self._clip(box.get("1.0", "end"))
            self.status("Log copied. Paste it to whoever is helping you.", GOOD)

        ttk.Button(bar, text="Copy all", command=copy_all).pack(side="left")
        ttk.Button(bar, text="Clear", command=self.core.logs.clear).pack(side="left", padx=(6, 0))
        fill()

    # ----- setup & diagnostics -----
    def open_diag(self):
        win = tk.Toplevel(self)
        win.title("Setup & Diagnostics")
        win.configure(bg=BG)
        win.geometry("640x470")
        win.transient(self)
        pad = ttk.Frame(win, padding=18)
        pad.pack(fill="both", expand=True)
        ttk.Label(pad, text="Setup & Diagnostics", style="Title.TLabel").pack(anchor="w")
        ttk.Label(pad, text="Everything the app needs. Missing items are downloaded automatically.",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 12))

        grid = ttk.Frame(pad)
        grid.pack(fill="x")
        rows = {}
        for r, (key, label) in enumerate((("yt-dlp", "yt-dlp (site extractor)"),
                                          ("deno", "Deno (JavaScript runtime for YouTube)"),
                                          ("ffmpeg", "ffmpeg (merging / some HLS downloads)"),
                                          ("vlc", "VLC player"))):
            ttk.Label(grid, text=label).grid(row=r, column=0, sticky="w", pady=3)
            v = ttk.Label(grid, text="", style="Muted.TLabel")
            v.grid(row=r, column=1, sticky="w", padx=14)
            rows[key] = v
        grid.columnconfigure(1, weight=1)

        def refresh():
            if not win.winfo_exists():
                return
            for key, (state, path) in self.core.tools_status().items():
                rows[key].configure(text=("OK  " + state if state else "missing"),
                                    foreground=GOOD if state else BAD)
        refresh()

        out = tk.Text(pad, height=9, bg=FIELD, fg=MUTED, relief="flat", font=("Consolas", 9), wrap="word",
                      padx=8, pady=6)
        out.pack(fill="both", expand=True, pady=(14, 8))

        def say(t):
            def _do():
                if win.winfo_exists():
                    out.insert("end", t + "\n")
                    out.see("end")
            self.ui(_do)

        def run(fn):
            threading.Thread(target=fn, daemon=True).start()

        def fix_all():
            def work():
                say("Checking and installing components...")
                errs = self.core.ensure_components(say, force=True, with_ffmpeg=True)
                _ver["v"] = None
                say("Done." if not errs else "Finished with problems: " + "; ".join(errs))
                self.ui(refresh)
            run(work)

        def self_test():
            def work():
                url = self.url_var.get().strip() if looks_like_url(self.url_var.get()) else TEST_URL
                say("Testing yt-dlp on: " + url)
                try:
                    links = self.core.ytdlp_links(url, "best", single=True)
                    say("SUCCESS - got a direct link:\n" + links[0][:160])
                except Exception as e:
                    msg = str(e)
                    say("FAILED: " + msg)
                    h = hint_for(msg)
                    if h:
                        say("What to try: " + h)
                    say("(Open Logs > Copy all if you need help.)")
            run(work)

        btns = ttk.Frame(pad)
        btns.pack(fill="x")
        ttk.Button(btns, text="Install / fix everything", style="Accent.TButton", command=fix_all).pack(side="left")
        ttk.Button(btns, text="Test a link", command=self_test).pack(side="left", padx=(8, 0))
        ttk.Button(btns, text="Open logs", command=self.open_logs).pack(side="left", padx=(8, 0))

    # ----- settings -----
    def open_settings(self):
        self._show_page("General")

    def _close(self):
        self.cfg["on_top"] = self.on_top.get()
        self.cfg["items"] = self.core.dump()
        save_config(self.cfg)
        if self.srv:
            try:
                self.srv.shutdown()
                if self.core.server_thread:
                    self.core.server_thread.join(timeout=2)
                self.srv.server_close()
            except OSError:
                pass
        self.destroy()


if __name__ == "__main__":
    if "--backend-only" in sys.argv:
        run_backend_only()
    else:
        App().mainloop()









