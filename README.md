# PIXORA
A Windows media player, downloader, and converter.
# How PIXORA Works

PIXORA is built around three main components that work together: the desktop application, a background media service, and an optional browser extension.

Each component has its own responsibility, but they all communicate to provide a single media experience.

## 1. Desktop Application

The main application is developed using C++ and Qt.

It handles the graphical interface and provides access to the main features, including:

- Media library and saved links.
- Video playback and playback controls.
- Download management.
- Audio and video conversion.
- Application settings and diagnostics.
- Activity logs and device management.

PIXORA also includes an embedded browser powered by Qt WebEngine, allowing users to browse websites directly inside the application.

## 2. Background Media Service

PIXORA uses a bundled Python service that runs in the background.

This service handles most of the media-related operations, including:

- Resolving website links using `yt-dlp`.
- Managing media downloads.
- Handling conversion tasks through FFmpeg.
- Providing a local API for communication.
- Connecting the desktop application with the browser extension.

The desktop application communicates with this service through its local API, keeping media processing separate from the main interface.

## 3. Media Detection and Resolution

When a user provides a website link, PIXORA first attempts to resolve it using `yt-dlp`.

If the website is supported, the service retrieves the available media information and streams.

If automatic resolution doesn't work, the browser extension can help detect compatible media streams directly from the browser while the video is playing.

Detected streams can then be sent to PIXORA for playback or downloading.

## 4. Playback System

PIXORA uses VLC as its playback engine.

There are two playback methods:

- **Internal Playback:** Uses the VLC engine inside the PIXORA application.
- **External Playback:** Opens the media in the installed VLC desktop player.

The player supports seeking, volume control, mute, playback speed, fullscreen, and available audio and subtitle tracks.

Recording is available for supported streams.

## 5. Browser Extension Communication

The optional browser extension is designed for Chromium-based browsers, including Chrome, Edge, and Brave.

It communicates with PIXORA through the local media service.

The initial connection is established using a one-time PIN. After pairing, the extension stores an authentication token in the browser instead of keeping the PIN.

Website permissions are optional and can be managed through the extension's Security settings.

For websites that load media from separate CDN domains, users can optionally grant access to all HTTP and HTTPS sites.

## 6. Downloads and Conversion

Downloads are managed by the Python background service.

The application provides a queue where users can pause, resume, and cancel downloads.

For direct downloads, PIXORA supports HTTP Range requests when the source server allows them.

File conversion is handled through FFmpeg, which is installed automatically by the installer when a working copy isn't available.

PIXORA verifies the downloaded FFmpeg file using its checksum before installing it.

## 7. Library and Phone Sharing

The desktop application maintains a media library that supports searching, filtering, JSON import and export, and playback resume for supported internal playback sessions.

For phone sharing, PIXORA uses Tailscale to establish a private connection between the computer and the phone.

Both devices must be connected to the same private Tailscale network. The local media service is not exposed to ordinary Wi-Fi networks.

## 8. Background Operation

When the user closes the main window, PIXORA continues running in the Windows system tray.

This allows the browser extension to keep communicating with the local media service even when the main interface is closed.

To stop the application and its background service completely, the user can select **Exit** from the system tray menu.

---

## Technology Stack

| Component | Technology |
|---|---|
| Desktop Application | C++, Qt |
| Embedded Browser | Qt WebEngine |
| Background Service | Python |
| Media Playback | VLC |
| Media Conversion | FFmpeg |
| Media Resolution | yt-dlp |
| Browser Integration | Chromium Extension APIs |
| Private Phone Sharing | Tailscale |

**Developed by Team Pixo — div0.**
