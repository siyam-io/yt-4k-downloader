# 4K YouTube Downloader (Editing Edition)

A clean Windows desktop app for downloading high-quality YouTube videos (up to 4K / 60fps) tailored for video editing workflows.

## Features
- Paste any YouTube URL and fetch title, thumbnail, channel, duration, and available qualities
- Dynamic **Video Quality** dropdown (e.g., 4K 2160p 60fps, 2K 1440p, 1080p, 720p, Audio Only)
- **Output Format / Compatibility** dropdown:
  - **Original (Best Quality • Fast Merge • MKV):** Zero quality loss, merges original VP9/AV1/H.264 + Opus/AAC streams cleanly
  - **Editor-Friendly (MP4 • H.264 + AAC):** Uses native H.264/AAC if available, or automatically converts via FFmpeg (`libx264 -crf 18 -pix_fmt yuv420p` + `aac 320k`) for smooth import into Adobe Premiere Pro, After Effects, DaVinci Resolve, and CapCut
- Custom **Save Folder** picker (remembered across launches) + quick **Open Folder** button
- Real-time download and FFmpeg conversion progress bar, speed, ETA, and Cancel button

## Running the Built Executable
Run `dist/YT4KDownloader.exe`.

> **Note on FFmpeg:** The app automatically detects FFmpeg from your system `PATH` or from an `ffmpeg.exe` placed in the same folder as `YT4KDownloader.exe`.
> On a new PC without FFmpeg installed, place `ffmpeg.exe` (and optionally `ffprobe.exe`) beside `YT4KDownloader.exe`.

## Rebuilding from Source
```powershell
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "YT4KDownloader" --collect-data customtkinter --collect-data yt_dlp app.py
```
