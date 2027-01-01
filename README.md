<div align="center">

# 🎬 4K Video Downloader

**A standalone Windows desktop app (`.exe`) built for video editors to download videos from YouTube, Instagram, Facebook, TikTok, X, and 1,000+ sites in up to 4K / 60fps — with Original lossless MKV and Editor-Friendly H.264 + AAC MP4 modes.**

[![Release](https://img.shields.io/badge/Release-v1.1.0-E11D48?style=for-the-badge&logo=github)](https://github.com/siyam-io/yt-4k-downloader/releases/tag/v1.1.0)
[![EXE Size](https://img.shields.io/badge/EXE_Size-44.95_MB-34C759?style=for-the-badge)](https://github.com/siyam-io/yt-4k-downloader/releases/download/v1.1.0/YT4KDownloader.exe)
[![Windows](https://img.shields.io/badge/Windows-10_%7C_11_(x64)-0078D4?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/siyam-io/yt-4k-downloader/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.14-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org)
[![License](https://img.shields.io/badge/License-MIT-gray?style=for-the-badge)](LICENSE)

<br/>

### ⬇️ Download Latest EXE (Anyone Can Use)

[![Download EXE](https://img.shields.io/badge/Download%20EXE-YT4KDownloader%20v1.1.0%20(44.95%20MB)-E11D48?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/siyam-io/yt-4k-downloader/releases/download/v1.1.0/YT4KDownloader.exe)

*Direct download from [GitHub Releases](https://github.com/siyam-io/yt-4k-downloader/releases/tag/v1.1.0) • No Python required • Built for Premiere Pro, After Effects, DaVinci Resolve & CapCut*

</div>

---

## Why 4K YouTube Downloader (Editing Edition)?

YouTube serves 4K and 1440p video in **VP9 / AV1** with **Opus** audio — formats that often refuse to import cleanly into **Adobe Premiere Pro**, **After Effects**, or **CapCut**.

**4K YouTube Downloader (Editing Edition)** gives you both worlds in a clean, single-window dark studio desktop app: keep the untouched original stream for zero loss and maximum speed, or automatically produce an editor-ready **H.264 + AAC `.mp4`** that drops straight onto your timeline.

---

## ✨ Key Features

- **🌐 Multi-Platform Support (1,000+ Sites)**
  - Works with **YouTube, Instagram (Reels/Posts/Stories), Facebook, TikTok, X / Twitter, Reddit, Vimeo, Pinterest, Twitch, LinkedIn**, and more.
  - Auto-detects the platform badge after fetching video info.
- **🍪 Browser Cookies Support (Login-Only Videos)**
  - Built-in **Browser Cookies** dropdown (`None`, `Chrome`, `Edge`, `Firefox`, `Brave`) so private or login-gated Instagram / Facebook / TikTok videos download smoothly.
  - Actionable error hints if a site requires authentication or the browser cookie DB is locked.
- **⚡ Dynamic Quality Detection (Up to 4K / 60fps)**
  - Paste any video link (or click **Paste** to auto-paste and fetch).
  - Displays the video **thumbnail, title, channel, duration, max resolution/fps badge**, and estimated file size per quality option (`4K 2160p 60fps`, `2K 1440p`, `Full HD 1080p`, `HD 720p`, `SD 480p`, `Audio Only`).
- **🎞️ Dual Output Format Dropdown (Built for Editors)**
  - **Original (Best Quality • Fast Merge • MKV):** Zero re-encoding, zero quality loss. Merges original VP9/AV1/H.264 video and Opus/AAC audio streams into `.mkv`.
  - **Editor-Friendly (MP4 • H.264 + AAC):** Smartly uses native H.264 + AAC streams when available (zero re-encode). If the chosen resolution only exists in VP9/AV1, automatically transcodes via FFmpeg (`libx264 -crf 18 -preset medium -pix_fmt yuv420p` + `aac 320k -movflags +faststart`) for smooth timeline scrubbing.
- **🛡️ Built-In HTTP 403 Protection**
  - Powered by **`yt-dlp 2026.12.12`** with bundled **`yt-dlp-ejs 0.9.0`** JavaScript challenge solver.
  - Auto-detects local **Node.js / Deno** JS runtimes and includes `remote_components` support.
  - Automatically retries with alternate YouTube player clients (`android_vr`, `tv`, `web_safari`) if YouTube returns `HTTP Error 403: Forbidden`.
- **📊 Real-Time Progress & Safe Controls**
  - Live progress bar, percentage, speed, ETA, and phase status across downloading, merging, and FFmpeg conversion.
  - Clean **Cancel** button during active downloads.
- **📁 Persistent Save Folder & Quick Access**
  - Choose any destination folder — remembered automatically across sessions in `%APPDATA%\YT4KDownloader\settings.json`.
  - One-click **Open Folder** button (highlights the downloaded file directly in Windows Explorer).
- **🟢 Live FFmpeg Status Indicator**
  - Automatically detects `ffmpeg.exe` on your system `PATH` or placed beside `YT4KDownloader.exe`.

---

## 🛠️ Tech Stack & Open-Source Sources

| Component | Library / Tool |
| :--- | :--- |
| **UI & Desktop Framework** | [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) + [Pillow](https://python-pillow.org/) |
| **Download Engine** | [yt-dlp](https://github.com/yt-dlp/yt-dlp) (`2026.12.12`) + [yt-dlp-ejs](https://github.com/yt-dlp/ejs) (`0.9.0`) |
| **Media Merging & Transcoding** | [FFmpeg / FFprobe](https://ffmpeg.org/) (`libx264`, `aac`, `faststart`) |
| **JS Challenge Runtime Support** | Auto-detected [Node.js](https://nodejs.org/) / [Deno](https://deno.com/) |
| **Windows Packaging** | [PyInstaller](https://pyinstaller.org/) (`--onefile --windowed`) |

---

## 🚀 Download & Installation

1. Download **`YT4KDownloader.exe`** from the [Latest Release](https://github.com/siyam-io/yt-4k-downloader/releases/tag/v1.1.0).
2. Make sure **FFmpeg** is available:
   - Either install FFmpeg on your system `PATH` (e.g. `winget install Gyan.FFmpeg`), **or**
   - Place `ffmpeg.exe` (and optionally `ffprobe.exe`) in the **same folder** as `YT4KDownloader.exe`.
3. Double-click **`YT4KDownloader.exe`** to launch.
4. Check the top-right badge shows **● FFmpeg Ready**, paste your YouTube link, choose **Quality**, **Format**, and **Save Folder**, and hit **Download Video**.

---

## 🏗️ Build From Source

```powershell
git clone https://github.com/siyam-io/yt-4k-downloader.git
cd yt-4k-downloader

# Install dependencies (includes yt-dlp-ejs)
python -m pip install -r requirements.txt

# Build standalone Windows executable
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name "YT4KDownloader" `
  --collect-data customtkinter `
  --collect-data yt_dlp `
  --collect-all yt_dlp_ejs `
  app.py
```

The standalone executable will be generated at:
`dist\YT4KDownloader.exe`

---

## 📂 Project Structure

```text
yt-4k-downloader/
├── app.py                # Dark studio CustomTkinter desktop GUI & settings
├── downloader_core.py    # yt-dlp info fetch, 403 retry, JS runtime & FFmpeg pipeline
├── requirements.txt      # Python dependencies (yt-dlp[default], yt-dlp-ejs, etc.)
├── YT4KDownloader.spec   # PyInstaller build specification
├── LICENSE               # MIT License
└── README.md             # Project documentation & download link
```

---

## ⚠️ Disclaimer

This project is intended for **personal and educational use**. It does not host or distribute any copyrighted media. Users are responsible for complying with the terms of service of YouTube and applicable copyright laws in their region.

---

<div align="center">

Made with ❤️ by **Siyam** · [GitHub](https://github.com/siyam-io)

</div>
