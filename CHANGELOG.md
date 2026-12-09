# Changelog

## 3.0.0

- Made the Install and Update buttons start their selected operation immediately; removed the misleading Next button.
- Reworked the internal player controls with a clear timeline, elapsed/total time, 10- and 30-second seeking, volume, mute, speed, track selection and recording.
- Added player keyboard shortcuts, double-click fullscreen, and fullscreen restoration to the previous window state.
- Removed the non-working Share action from the link entry area.
- Fixed installer startup when styling the Update button by defining its panel color.
- Rebranded the desktop app, installer, extension and bundled runtime as PIXORA.
- Reworked the installer with PIXORA's dark violet design, matching app icon, dark title bar and direct Install / Update actions.
- Added a matching desktop title bar with working minimize, maximize, close and drag controls.
- Rebuilt fullscreen around a single screen-filling player window; controls and the cursor appear on movement and hide after four seconds.
- Rebind the active VLC surface after fullscreen transitions, with Escape, F, Space and arrow-key playback shortcuts.
- Paired extension requests with a private local token and scoped optional site permissions; the extension cannot read the desktop library.
- Added automatic local browser-cookie retry only after sign-in/access failures; public links do not trigger cookie access.
- Detect supported browser profiles without opening or exporting their cookie databases; keep automatic cookie attempts local.
- Kept manual browser and cookies.txt choices in Settings and added coverage for detection and conditional retries.

## 2.8.8

- Added internal player controls for seeking, skip back/forward, volume, mute, playback speed and available audio/subtitle tracks.
- Added full-screen player mode with Escape to exit.
- Added VLC-based MPEG-TS recording to the configured download folder, including start/stop and clean finalization when playback or the app closes.
- Added recording path validation and player-control tests. Recording supports streams VLC can mux; DRM-protected sources are not supported.

## 2.8.7

- Added a saved default download format; choose Ask every time, Original, or a conversion format.
- Added optional subtitle downloads with selectable comma-separated language codes and optional thumbnail sidecars.
- Added retry buttons for failed playback and downloads in Activity.
- Added tests for the new download settings, validation, and yt-dlp options.

## 2.8.6

- Fixed the installer/runtime yt-dlp folder mismatch; the installer now puts yt-dlp where the runtime searches.
- Added SHA-256 verification for yt-dlp, Deno, and FFmpeg downloads and verified yt-dlp updates.
- Hardened library restoration: preserve recoverable entries, remove duplicates, and back up damaged config before repair.
- Store a salted PIN hash instead of a plain PIN; added failed-attempt lockouts and short-lived phone sessions.
- Removed PINs from phone/share/stream URLs. External players use random, item-scoped media links with an expiry.
- Bind the media server to loopback by default. Added a Settings toggle for Wi-Fi/Tailscale access.
- Added an HMAC challenge that confirms the native UI is talking to the runtime it launched, including PyInstaller's separate one-file child process.
- Fixed startup authentication when the runtime server PID differs from the installer-launched process PID.
- Stop the owned runtime when the app closes and after an unexpected UI exit; resolve nearby port conflicts safely.
- Reduced extension permissions and added app identity checks and port discovery.
- Validate VLC/cookies paths and reject file:// media proxy targets.
- Installer Update no longer kills processes by executable name or deletes unrelated files; it asks the user to close PIXORA first.
- Added persistence, authentication, path, port, API, and checksum tests; updated the README and Arabic quick-start.

### Not verified in this release

- Real YouTube and movie-site playback still needs testing on the user's Windows PC and browser sessions.
- Playback depends on the source site, access rights, compatible streams/codecs, and whether the site requires its own player.
- This package targets Windows x64; Firefox, macOS, Linux, Android APKs, DRM, and DASH proxy rewriting are not covered.
