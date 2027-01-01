"""Core YouTube video info fetching and download engine (yt-dlp + FFmpeg)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import yt_dlp


class DownloadCancelled(Exception):
    """Raised when the user cancels an active download."""


FORMAT_MODE_ORIGINAL = "original"
FORMAT_MODE_EDITOR = "editor"

FORMAT_MODE_LABELS = {
    FORMAT_MODE_ORIGINAL: "Original (Best Quality • Fast Merge • MKV)",
    FORMAT_MODE_EDITOR: "Editor-Friendly (MP4 • H.264 + AAC)",
}
LABEL_TO_FORMAT_MODE = {v: k for k, v in FORMAT_MODE_LABELS.items()}

COOKIE_BROWSER_LABELS = {
    "": "None (Public Links Only)",
    "chrome": "Chrome",
    "edge": "Edge",
    "firefox": "Firefox",
    "brave": "Brave",
}
LABEL_TO_COOKIE_BROWSER = {v: k for k, v in COOKIE_BROWSER_LABELS.items()}


@dataclass(frozen=True)
class QualityOption:
    label: str
    height: Optional[int] = None  # None = best available or audio only
    fps: Optional[int] = None
    audio_only: bool = False
    vcodec_note: str = ""
    filesize_approx: Optional[int] = None


@dataclass
class VideoInfo:
    url: str
    title: str
    uploader: str
    duration: Optional[int]
    thumbnail_url: Optional[str]
    max_height: Optional[int]
    max_fps: Optional[int]
    platform: str = "Web"
    qualities: list[QualityOption] = field(default_factory=list)


@dataclass
class ProgressUpdate:
    phase: str
    percent: float  # 0.0 to 100.0
    speed_text: str = ""
    eta_text: str = ""
    detail: str = ""
    done: bool = False
    output_path: Optional[str] = None


DEFAULT_QUALITIES: list[QualityOption] = [
    QualityOption(label="Best Available (Auto 4K+)", height=None),
    QualityOption(label="4K (2160p)", height=2160),
    QualityOption(label="2K (1440p)", height=1440),
    QualityOption(label="Full HD (1080p)", height=1080),
    QualityOption(label="HD (720p)", height=720),
    QualityOption(label="SD (480p)", height=480),
    QualityOption(label="Low (360p)", height=360),
    QualityOption(label="Audio Only (Best)", audio_only=True),
]


def _candidate_bin_dirs() -> list[Path]:
    dirs: list[Path] = []
    if getattr(sys, "frozen", False):
        dirs.append(Path(sys.executable).resolve().parent)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            dirs.append(Path(meipass))
    dirs.append(Path(__file__).resolve().parent)
    return dirs


def find_ffmpeg() -> Optional[str]:
    """Return the path to ffmpeg executable if found, else None."""
    exe_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    for directory in _candidate_bin_dirs():
        candidate = directory / exe_name
        if candidate.is_file():
            return str(candidate)
    return shutil.which("ffmpeg")


def find_ffprobe() -> Optional[str]:
    """Return the path to ffprobe executable if found, else None."""
    exe_name = "ffprobe.exe" if os.name == "nt" else "ffprobe"
    for directory in _candidate_bin_dirs():
        candidate = directory / exe_name
        if candidate.is_file():
            return str(candidate)
    ffmpeg_path = find_ffmpeg()
    if ffmpeg_path:
        sibling = Path(os.path.realpath(ffmpeg_path)).parent / exe_name
        if sibling.is_file():
            return str(sibling)
    return shutil.which("ffprobe")


def format_duration(seconds: Optional[int | float]) -> str:
    if seconds is None:
        return "--:--"
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:d}:{s:02d}"


def format_bytes(num_bytes: Optional[int | float]) -> str:
    if not num_bytes or num_bytes <= 0:
        return ""
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return ""


def _res_tag(height: int) -> str:
    if height >= 4320:
        return "8K"
    if height >= 2160:
        return "4K"
    if height >= 1440:
        return "2K"
    if height >= 1080:
        return "Full HD"
    if height >= 720:
        return "HD"
    return "SD"


def _build_quality_options(formats: list[dict]) -> tuple[list[QualityOption], Optional[int], Optional[int]]:
    """Build clean, deduplicated quality dropdown options from yt-dlp format list."""
    video_by_key: dict[tuple[int, int], dict] = {}
    best_audio_size = 0

    for fmt in formats:
        vcodec = fmt.get("vcodec") or "none"
        acodec = fmt.get("acodec") or "none"
        size = fmt.get("filesize") or fmt.get("filesize_approx") or 0

        if vcodec == "none" and acodec != "none":
            if size > best_audio_size:
                best_audio_size = size
            continue

        if vcodec == "none":
            continue

        height = fmt.get("height")
        if not height or height < 144:
            continue

        raw_fps = fmt.get("fps")
        fps = int(round(raw_fps)) if raw_fps else 0
        # Normalize common frame rates
        fps_bucket = 60 if fps >= 50 else (30 if fps >= 24 else fps)

        key = (int(height), fps_bucket)
        existing = video_by_key.get(key)
        tbr = fmt.get("tbr") or 0
        existing_tbr = (existing.get("tbr") or 0) if existing else -1
        if existing is None or tbr > existing_tbr:
            video_by_key[key] = fmt

    if not video_by_key:
        return list(DEFAULT_QUALITIES), None, None

    sorted_keys = sorted(video_by_key.keys(), key=lambda k: (k[0], k[1]), reverse=True)
    max_height, max_fps = sorted_keys[0]

    options: list[QualityOption] = []
    # Deduplicate fps when a height only has one variant cleanly
    heights_present: dict[int, list[int]] = {}
    for h, f in sorted_keys:
        heights_present.setdefault(h, []).append(f)

    for h, f in sorted_keys:
        fmt = video_by_key[(h, f)]
        tag = _res_tag(h)
        fps_str = f" {f}fps" if f and f > 0 else ""
        size = (fmt.get("filesize") or fmt.get("filesize_approx") or 0) + best_audio_size
        size_str = f" • ~{format_bytes(size)}" if size > 0 else ""
        label = f"{tag} ({h}p{fps_str}){size_str}"
        options.append(
            QualityOption(
                label=label,
                height=h,
                fps=f if len(heights_present.get(h, [])) > 1 else None,
                vcodec_note=fmt.get("vcodec") or "",
                filesize_approx=size if size > 0 else None,
            )
        )

    options.append(
        QualityOption(
            label=f"Audio Only (Best{f' • ~{format_bytes(best_audio_size)}' if best_audio_size else ''})",
            audio_only=True,
            filesize_approx=best_audio_size or None,
        )
    )
    return options, max_height, (max_fps if max_fps > 0 else None)


def is_valid_url(url: str) -> bool:
    u = url.strip()
    return bool(re.match(r"^https?://[^\s]+$", u, re.IGNORECASE))


def detect_platform(url: str) -> str:
    """Return a friendly platform name for a supported video URL."""
    u = url.strip().lower()
    if any(h in u for h in ("youtube.com", "youtu.be", "music.youtube.com")):
        return "YouTube"
    if "instagram.com" in u or "instagr.am" in u:
        return "Instagram"
    if any(h in u for h in ("facebook.com", "fb.watch", "fb.com")):
        return "Facebook"
    if "tiktok.com" in u:
        return "TikTok"
    if any(h in u for h in ("twitter.com", "x.com")):
        return "X / Twitter"
    if "reddit.com" in u or "redd.it" in u:
        return "Reddit"
    if "vimeo.com" in u:
        return "Vimeo"
    if "pinterest." in u or "pin.it" in u:
        return "Pinterest"
    if "twitch.tv" in u:
        return "Twitch"
    if "linkedin.com" in u:
        return "LinkedIn"
    return "Web"


def is_youtube_url(url: str) -> bool:
    return detect_platform(url) == "YouTube"


def _friendly_error_message(exc: Exception, platform: str, cookies_browser: str) -> str:
    msg = str(exc)
    low = msg.lower()
    if any(k in low for k in ("login required", "sign in", "cookies", "private", "empty media response", "not available")):
        if not cookies_browser and platform in ("Instagram", "Facebook", "TikTok", "X / Twitter", "LinkedIn"):
            return (
                f"{msg}\n\n"
                f"Tip: {platform} often requires login for Reels/Posts/Stories. "
                "Choose your browser in 'Browser Cookies' (Chrome / Edge / Firefox / Brave) and try again."
            )
    if "could not copy chrome cookie database" in low or "permission" in low and "cookie" in low:
        return (
            f"{msg}\n\n"
            "Tip: Close the selected browser completely (or try Firefox) and retry so yt-dlp can read cookies."
        )
    return msg


def _detect_js_runtimes() -> dict:
    """Detect installed JS runtimes (deno/node) required by yt-dlp for YouTube challenges."""
    runtimes: dict = {}
    deno = shutil.which("deno")
    if deno:
        runtimes["deno"] = {"path": os.path.realpath(deno)}
    node = shutil.which("node")
    if node:
        runtimes["node"] = {"path": os.path.realpath(node)}
    return runtimes


def _base_ydl_opts(cookies_browser: str = "") -> dict:
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "extractor_retries": 3,
        "retries": 10,
        "fragment_retries": 10,
        "file_access_retries": 5,
        "remote_components": ["ejs:github"],
    }
    ffmpeg_path = find_ffmpeg()
    if ffmpeg_path:
        opts["ffmpeg_location"] = os.path.dirname(os.path.realpath(ffmpeg_path))
    js_runtimes = _detect_js_runtimes()
    if js_runtimes:
        opts["js_runtimes"] = js_runtimes
    browser = (cookies_browser or "").strip().lower()
    if browser in ("chrome", "edge", "firefox", "brave"):
        opts["cookiesfrombrowser"] = (browser,)
    return opts


def fetch_video_info(url: str, cookies_browser: str = "") -> VideoInfo:
    """Fetch metadata and available quality options for any supported video URL."""
    url = url.strip()
    if not is_valid_url(url):
        raise ValueError("Please enter a valid http/https video URL.")

    platform = detect_platform(url)
    ydl_opts = _base_ydl_opts(cookies_browser)
    ydl_opts["skip_download"] = True

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        raise RuntimeError(_friendly_error_message(exc, platform, cookies_browser)) from exc

    if not info:
        raise RuntimeError("Could not retrieve video information.")

    # If a playlist URL slips through, grab first entry
    if info.get("_type") == "playlist" and info.get("entries"):
        info = next((e for e in info["entries"] if e), None)
        if not info:
            raise RuntimeError("No downloadable video found in this URL.")

    formats = info.get("formats") or []
    qualities, max_height, max_fps = _build_quality_options(formats)

    return VideoInfo(
        url=url,
        title=info.get("title") or "Untitled Video",
        uploader=info.get("uploader") or info.get("channel") or "Unknown Creator",
        duration=info.get("duration"),
        thumbnail_url=info.get("thumbnail"),
        max_height=max_height,
        max_fps=max_fps,
        platform=platform,
        qualities=qualities,
    )


def _build_format_selector(quality: QualityOption, format_mode: str) -> str:
    if quality.audio_only:
        if format_mode == FORMAT_MODE_EDITOR:
            return "bestaudio[acodec^=mp4a]/bestaudio/best"
        return "bestaudio/best"

    constraints: list[str] = []
    if quality.height:
        constraints.append(f"[height<={quality.height}]")
    if quality.fps:
        if quality.fps >= 50:
            constraints.append("[fps>35]")
        else:
            constraints.append("[fps<=35]")

    c_str = "".join(constraints)

    if format_mode == FORMAT_MODE_EDITOR:
        # Prefer native H.264 + AAC first (zero re-encode), then fall back to best quality
        # which we transcode to H.264 + AAC after download.
        if quality.height:
            return (
                f"bestvideo{c_str}[vcodec^=avc1]+bestaudio[acodec^=mp4a]/"
                f"bestvideo{c_str}+bestaudio/"
                f"best{c_str}/best"
            )
        return (
            "bestvideo[vcodec^=avc1]+bestaudio[acodec^=mp4a]/"
            "bestvideo+bestaudio/"
            "best"
        )

    # Original mode: best possible quality at chosen resolution/fps, merged losslessly
    return f"bestvideo{c_str}+bestaudio/best{c_str}/best"


def _probe_streams(file_path: str) -> tuple[Optional[str], Optional[str], Optional[float]]:
    """Return (video_codec, audio_codec, duration_seconds) via ffprobe."""
    ffprobe = find_ffprobe()
    if not ffprobe or not os.path.isfile(file_path):
        return None, None, None

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        res = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,codec_name",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1",
                file_path,
            ],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=creationflags,
        )
        vcodec = None
        acodec = None
        duration = None
        current_type = None
        for line in res.stdout.splitlines():
            line = line.strip()
            if line.startswith("codec_type="):
                current_type = line.split("=", 1)[1]
            elif line.startswith("codec_name="):
                name = line.split("=", 1)[1].lower()
                if current_type == "video" and vcodec is None:
                    vcodec = name
                elif current_type == "audio" and acodec is None:
                    acodec = name
            elif line.startswith("duration="):
                try:
                    duration = float(line.split("=", 1)[1])
                except ValueError:
                    pass
        return vcodec, acodec, duration
    except Exception:
        return None, None, None


def _run_ffmpeg_with_progress(
    cmd: list[str],
    total_duration: Optional[float],
    phase: str,
    progress_cb: Callable[[ProgressUpdate], None],
    cancel_event: threading.Event,
) -> None:
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
    )
    time_re = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")
    speed_re = re.compile(r"speed=\s*([^\s]+)")
    stderr_lines: list[str] = []

    try:
        assert proc.stderr is not None
        for raw in proc.stderr:
            if cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise DownloadCancelled("Download cancelled by user.")

            stderr_lines.append(raw)
            if len(stderr_lines) > 40:
                stderr_lines.pop(0)

            match = time_re.search(raw)
            if match:
                hh, mm, ss = int(match.group(1)), int(match.group(2)), float(match.group(3))
                elapsed = hh * 3600 + mm * 60 + ss
                pct = min(99.0, (elapsed / total_duration) * 100.0) if total_duration and total_duration > 0 else 50.0
                spd_m = speed_re.search(raw)
                spd_txt = f"Speed: {spd_m.group(1)}" if spd_m else ""
                progress_cb(
                    ProgressUpdate(
                        phase=phase,
                        percent=pct,
                        speed_text=spd_txt,
                        detail=f"{format_duration(elapsed)} / {format_duration(total_duration)}"
                        if total_duration
                        else format_duration(elapsed),
                    )
                )

        rc = proc.wait()
        if rc != 0:
            tail = "".join(stderr_lines[-8:]).strip()
            raise RuntimeError(f"FFmpeg conversion failed:\n{tail}")
    finally:
        if proc.poll() is None:
            proc.kill()


def _ensure_editor_friendly(
    source_path: str,
    audio_only: bool,
    progress_cb: Callable[[ProgressUpdate], None],
    cancel_event: threading.Event,
) -> str:
    """Ensure output is Premiere/AE/CapCut friendly (MP4 H.264 + AAC, or M4A AAC for audio)."""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return source_path

    vcodec, acodec, duration = _probe_streams(source_path)
    src = Path(source_path)

    if audio_only:
        if src.suffix.lower() == ".m4a" and acodec == "aac":
            return source_path
        target = src.with_suffix(".m4a")
        temp_target = src.with_name(f"{src.stem}.editor_tmp.m4a")
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(src),
            "-vn",
            "-c:a",
            "aac",
            "-b:a",
            "320k",
            str(temp_target),
        ]
        _run_ffmpeg_with_progress(cmd, duration, "Converting audio to AAC (M4A)...", progress_cb, cancel_event)
        if temp_target.exists():
            os.replace(temp_target, target)
            if target != src and src.exists():
                src.unlink(missing_ok=True)
            return str(target)
        return source_path

    is_h264 = vcodec in ("h264", "avc1")
    is_aac = acodec in ("aac", "mp4a")
    is_mp4 = src.suffix.lower() == ".mp4"

    if is_h264 and is_aac and is_mp4:
        return source_path

    target = src.with_suffix(".mp4")
    temp_target = src.with_name(f"{src.stem}.editor_tmp.mp4")

    if is_h264 and is_aac:
        phase = "Remuxing to MP4..."
        cmd = [ffmpeg, "-y", "-i", str(src), "-c", "copy", "-movflags", "+faststart", str(temp_target)]
    elif is_h264:
        phase = "Converting audio to AAC (keeping original video)..."
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(src),
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "320k",
            "-movflags",
            "+faststart",
            str(temp_target),
        ]
    else:
        phase = "Converting video to Editor-Friendly H.264 + AAC..."
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(src),
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-preset",
            "medium",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "320k",
            "-movflags",
            "+faststart",
            str(temp_target),
        ]

    _run_ffmpeg_with_progress(cmd, duration, phase, progress_cb, cancel_event)
    if temp_target.exists():
        os.replace(temp_target, target)
        if target != src and src.exists():
            src.unlink(missing_ok=True)
        return str(target)
    return source_path


def _clean_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text or "").strip()


def download_video(
    url: str,
    quality: QualityOption,
    format_mode: str,
    output_dir: str,
    progress_cb: Callable[[ProgressUpdate], None],
    cancel_event: threading.Event,
    cookies_browser: str = "",
) -> str:
    """Download the requested video/audio and return the final output file path."""
    url = url.strip()
    if not is_valid_url(url):
        raise ValueError("Please enter a valid http/https video URL.")

    platform = detect_platform(url)

    out_path = Path(output_dir).expanduser().resolve()
    out_path.mkdir(parents=True, exist_ok=True)

    ffmpeg_path = find_ffmpeg()
    if not ffmpeg_path and not quality.audio_only:
        raise RuntimeError(
            "FFmpeg was not found. High-quality 4K downloads require FFmpeg to merge video & audio.\n"
            "Place ffmpeg.exe next to this app or install FFmpeg on your system PATH."
        )

    progress_cb(ProgressUpdate(phase="Preparing download...", percent=0.0))

    stream_counter = {"index": 0, "last_file": None}
    captured_files: list[str] = []

    def progress_hook(d: dict) -> None:
        if cancel_event.is_set():
            raise DownloadCancelled("Download cancelled by user.")

        status = d.get("status")
        filename = d.get("filename")
        if filename and filename != stream_counter["last_file"]:
            stream_counter["last_file"] = filename
            stream_counter["index"] += 1

        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            pct = (downloaded / total * 100.0) if total > 0 else 0.0
            speed_str = _clean_ansi(d.get("_speed_str") or "")
            eta_str = _clean_ansi(d.get("_eta_str") or "")

            if quality.audio_only:
                phase = "Downloading audio..."
            elif stream_counter["index"] == 1:
                phase = "Downloading video stream..."
            else:
                phase = "Downloading audio stream..."

            detail = ""
            if total > 0:
                detail = f"{format_bytes(downloaded)} / {format_bytes(total)}"

            progress_cb(
                ProgressUpdate(
                    phase=phase,
                    percent=min(99.5, pct),
                    speed_text=speed_str,
                    eta_text=f"ETA {eta_str}" if eta_str else "",
                    detail=detail,
                )
            )
        elif status == "finished":
            if filename:
                captured_files.append(filename)
            progress_cb(
                ProgressUpdate(
                    phase="Stream downloaded. Processing...",
                    percent=99.0,
                )
            )

    def postprocessor_hook(d: dict) -> None:
        if cancel_event.is_set():
            raise DownloadCancelled("Download cancelled by user.")
        status = d.get("status")
        pp_name = d.get("postprocessor") or ""
        info_dict = d.get("info_dict") or {}
        if status == "started" and "Merger" in pp_name:
            progress_cb(
                ProgressUpdate(
                    phase="Merging video and audio...",
                    percent=99.0,
                )
            )
        elif status == "finished":
            fp = info_dict.get("filepath")
            if fp:
                captured_files.append(fp)

    fmt_selector = _build_format_selector(quality, format_mode)
    out_template = (
        str(out_path / "%(title).180B [audio].%(ext)s")
        if quality.audio_only
        else str(out_path / "%(title).180B [%(height&{}p|best)s].%(ext)s")
    )

    ydl_opts = _base_ydl_opts(cookies_browser)
    ydl_opts.update(
        {
            "format": fmt_selector,
            "outtmpl": out_template,
            "progress_hooks": [progress_hook],
            "postprocessor_hooks": [postprocessor_hook],
            "concurrent_fragment_downloads": 4,
        }
    )

    if not quality.audio_only:
        ydl_opts["merge_output_format"] = "mp4" if format_mode == FORMAT_MODE_EDITOR else "mkv"

    start_time = time.time()
    if is_youtube_url(url):
        player_attempts: list[Optional[list[str]]] = [
            None,               # Default yt-dlp client strategy (best quality with EJS)
            ["android_vr"],     # Fallback if YouTube returns HTTP 403
            ["tv", "web_safari"],
        ]
    else:
        player_attempts = [None]

    info = None
    last_err: Optional[Exception] = None
    for idx, clients in enumerate(player_attempts):
        if cancel_event.is_set():
            raise DownloadCancelled("Download cancelled by user.")
        attempt_opts = dict(ydl_opts)
        if clients:
            attempt_opts["extractor_args"] = {"youtube": {"player_client": clients}}
            progress_cb(
                ProgressUpdate(
                    phase=f"Retrying download with alternate YouTube client ({idx}/{len(player_attempts) - 1})...",
                    percent=0.0,
                )
            )
            stream_counter["index"] = 0
            stream_counter["last_file"] = None
        try:
            with yt_dlp.YoutubeDL(attempt_opts) as ydl:
                info = ydl.extract_info(url, download=True)
            last_err = None
            break
        except DownloadCancelled:
            raise
        except Exception as exc:
            last_err = exc
            err_msg = str(exc)
            if is_youtube_url(url) and ("403" in err_msg or "Forbidden" in err_msg):
                continue
            raise RuntimeError(_friendly_error_message(exc, platform, cookies_browser)) from exc

    if last_err is not None:
        raise RuntimeError(_friendly_error_message(last_err, platform, cookies_browser)) from last_err

    if cancel_event.is_set():
        raise DownloadCancelled("Download cancelled by user.")

    # Resolve final filepath reliably
    final_path: Optional[str] = None
    if info and info.get("requested_downloads"):
        req_fp = info["requested_downloads"][0].get("filepath")
        if req_fp and os.path.isfile(req_fp):
            final_path = req_fp

    if not final_path:
        for candidate in reversed(captured_files):
            if os.path.isfile(candidate):
                final_path = candidate
                break

    if not final_path and info:
        # Fallback: find the newest file created in output_dir during this run
        newest = None
        newest_mtime = start_time - 2.0
        for p in out_path.iterdir():
            if p.is_file() and not p.name.endswith(".part") and p.stat().st_mtime >= newest_mtime:
                newest_mtime = p.stat().st_mtime
                newest = str(p)
        final_path = newest

    if not final_path or not os.path.isfile(final_path):
        raise RuntimeError("Download finished, but the output file could not be located.")

    if format_mode == FORMAT_MODE_EDITOR:
        final_path = _ensure_editor_friendly(final_path, quality.audio_only, progress_cb, cancel_event)

    progress_cb(
        ProgressUpdate(
            phase="Download complete!",
            percent=100.0,
            detail=os.path.basename(final_path),
            done=True,
            output_path=final_path,
        )
    )
    return final_path
