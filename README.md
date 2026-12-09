# PIXORA
A Windows media player, downloader, and converter.
# PIXORA
### A Team Pixo Project

PIXORA is a Windows application built to make playing, downloading, converting, and organizing media easier. Instead of switching between different programs for every task, PIXORA brings everything together in one place.

Whether you want to watch a video, download a movie, play a live stream, convert a local file, or keep your favorite media links organized, PIXORA gives you a simple way to do it.

The idea behind PIXORA is pretty straightforward: make media easier to access and manage, while keeping everything as simple and convenient as possible.

## Who We Are

PIXORA is developed under **Team Pixo**, with **div0** as the main developer behind the project.

The project started with the idea of building a practical media application that combines several useful tools into one desktop experience.

Most of the work involves developing the application, connecting its different components, building its interface, and making sure everything works together properly.

We also use existing libraries, external tools, and open-source technologies to help with certain parts of development. Not everything is built from scratch, and that's intentional. Using reliable existing solutions allows us to focus on the parts that make PIXORA what it is.

PIXORA is an ongoing project, and there's always room for improvements, new features, and better ways of doing things.

## What PIXORA Can Do

PIXORA is designed to work with media from different websites and sources. It can attempt to find compatible video and audio streams, including movies and live streams, and give you different ways to use them.

Depending on the website and the available media stream, you can:

- Download supported videos and media in formats such as MP4, MKV, and MP3.
- Play videos directly inside PIXORA.
- Open media in the external VLC desktop player.
- Play supported live streams.
- Use the browser extension to detect compatible media streams.
- Convert local audio and video files.
- Save media links in your personal library.
- Resume playback from where you left off in supported internal playback sessions.

The goal is to make these tasks available from one application instead of having to search for a different tool every time.

## Designed to Be Easy to Use

One of the main things we wanted when developing PIXORA was to keep it easy to understand and control.

The interface is designed to put the important features within easy reach, without making users deal with unnecessary menus or complicated settings.

Playback, downloads, conversion, library management, and other tools are organized into their own sections, so you can find what you need without much effort.

You don't need to understand all the technologies working behind PIXORA to use it. Just open the application, choose what you want to do, and let it handle the technical work in the background.

## Technologies and Development

PIXORA combines several technologies, each responsible for a different part of the application.

- **C++ and Qt:** Used to build the main desktop application and its graphical interface.
- **Python:** Powers the background media service, local API, and processing tasks.
- **Qt WebEngine:** Provides the embedded browser.
- **VLC:** Handles internal media playback.
- **FFmpeg:** Used for audio and video conversion.
- **yt-dlp:** Helps resolve supported website links and retrieve available media streams.
- **Chromium Extension APIs:** Used for browser integration and media stream detection.
- **Tailscale:** Provides private connectivity for phone sharing.

We also rely on external libraries and tools to handle tasks that already have reliable solutions available.

A big part of the development work is integrating these technologies, connecting the desktop application with the background service, handling communication between components, and making the whole experience feel like one application.

## How It Works

PIXORA consists of three main components: the desktop application, a background media service, and an optional browser extension.

### Desktop Application

The main interface is built with C++ and Qt.

It includes the media library, settings, converter, activity log, playback controls, and other application features.

PIXORA also includes an embedded browser powered by Qt WebEngine, allowing you to browse supported websites without leaving the application.

### Background Media Service

PIXORA uses a bundled Python service to handle tasks that run behind the scenes.

It manages media resolution, downloads, conversion tasks, and the local API used by the desktop application and browser extension.

This service allows the different parts of PIXORA to communicate without putting all the work inside the main application.

### Finding Media Streams

When you paste a website link into PIXORA, it first attempts to resolve the media using `yt-dlp`.

If the website isn't supported by `yt-dlp`, the browser extension may help by detecting compatible media streams directly from the browser while the video is playing.

Once a compatible stream is detected, you can send it to PIXORA for playback or downloading.

## Video Playback

PIXORA provides two playback options.

**Play Internally**

Uses the VLC engine to play media directly inside the PIXORA window.

**Play in VLC**

Opens the media in the external VLC desktop application.

The player includes controls for seeking, volume, mute, playback speed, fullscreen, and selecting available audio and subtitle tracks.

Recording is also available for supported streams.

## Browser Extension

PIXORA includes an optional extension for Chromium-based browsers such as Google Chrome, Microsoft Edge, and Brave.

The extension helps detect compatible media streams from websites and send them to the desktop application.

To connect it, you only need to pair it with PIXORA using a one-time PIN. After pairing, the extension stores a private authentication token in the browser, so you don't need to enter the PIN every time.

Website access is optional and can be granted separately for individual sites.

Some websites load their videos from separate CDN domains. For these cases, you can optionally allow access to all HTTP and HTTPS sites through the extension's Security settings. This permission can also be revoked whenever you want.

## Downloads and Conversion

PIXORA includes a download manager that lets you keep track of your downloads and control them whenever needed.

You can pause, resume, or cancel downloads. Direct downloads can also resume using HTTP Range requests when the source server supports them.

Other download settings include:

- File-size limits.
- Transfer-speed limits.
- Output format selection.
- Custom filename templates.
- Download destination folders.

### File Converter

The Converter page allows you to convert local audio and video files into common supported formats using FFmpeg.

FFmpeg is downloaded automatically by the installer when a working copy isn't already available.

Before installation, PIXORA verifies the downloaded file using its checksum. If the download fails during setup, the application retries in the background when it starts.

FFmpeg is a relatively large download, so an internet connection and enough free disk space are required.

Conversion support depends on the source file, available codecs, and installed components.

## Media Library and Phone Sharing

PIXORA includes a built-in library for keeping your saved media links organized.

You can search and filter your collection, import or export your library in JSON format, and resume playback from the last saved position for supported internal playback sessions.

There is also an option to share supported media with your phone through a private Tailscale connection.

Both your computer and phone must be connected to the same private Tailscale network. PIXORA does not expose its media service to ordinary Wi-Fi networks.

## Running in the Background

Closing the PIXORA window doesn't completely shut down the application.

Instead, PIXORA stays running in the Windows system tray, allowing the browser extension to continue communicating with its local service.

If you want to close the application completely, simply choose **Exit** from the tray menu.

## Installation and Requirements

PIXORA is designed for:

- Windows 10 (64-bit).
- Windows 11 (64-bit).

Installation is handled through the PIXORA installer. Simply run it and choose **Install**.

The installer also supports updating PIXORA and its browser extension.

Required tools such as `yt-dlp` are downloaded automatically when needed. FFmpeg is installed when a working copy isn't available, and Deno may also be downloaded if required by `yt-dlp`.

These downloads require an internet connection.

After updating the browser extension, you may need to reload it from your browser's Extensions page.

## Support & Community

Need help with PIXORA, found a bug, or have an idea for a new feature?

You can reach out to me directly on Discord. Whether it's a technical issue, a crash, a question, or just feedback about the application, feel free to send me a message.

**Developer: div0**

**Discord: @div0ah**

When reporting a problem, please include a short description of what happened. Screenshots, error messages, and activity logs are also helpful when available.

I appreciate all feedback, suggestions, and bug reports. They help me understand what needs improvement and make PIXORA better over time.

Thanks for trying PIXORA and being part of the project!

## Responsible Use & Disclaimer

PIXORA is developed as a media playback and management tool. Its purpose is to make accessing, playing, downloading, converting, and organizing media easier and more convenient.

The application is not created or intended for piracy, copyright infringement, or accessing content without permission.

Users are responsible for how they use PIXORA and must respect copyright laws, website terms of service, and the rights of content owners.

Please only download or record content that you own, have permission to use, or are legally allowed to save.

PIXORA does not bypass DRM protections or attempt to access protected content without authorization.

## Known Limitations

PIXORA supports different media sources, but compatibility depends on the website and the formats it provides.

Some websites may require authentication, restrict access, change their playback systems, or use formats that PIXORA cannot process.

If `yt-dlp` cannot resolve a website, the browser extension may still detect a compatible stream if the website exposes one.

Other limitations include:

- DRM-protected content is not supported.
- Recording depends on the stream format and VLC's ability to process it.
- Playback and conversion depend on available codecs and installed components.
- The desktop application currently targets Windows only.
- The browser extension currently supports Chromium-based browsers. Firefox is not supported.

---

## About PIXORA

**PIXORA — Made by Team Pixo.**

Developed by **div0**.

*Built to make media easier to access, play, and manage.*

