"""4K YouTube Downloader (Editing Edition) — Windows Desktop GUI."""

from __future__ import annotations

import io
import json
import os
import threading
import urllib.request
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Optional

import customtkinter as ctk
from PIL import Image

from downloader_core import (
    COOKIE_BROWSER_LABELS,
    DEFAULT_QUALITIES,
    FORMAT_MODE_EDITOR,
    FORMAT_MODE_LABELS,
    FORMAT_MODE_ORIGINAL,
    LABEL_TO_COOKIE_BROWSER,
    LABEL_TO_FORMAT_MODE,
    DownloadCancelled,
    ProgressUpdate,
    QualityOption,
    VideoInfo,
    download_video,
    fetch_video_info,
    find_ffmpeg,
    format_duration,
    is_valid_url,
)

APP_TITLE = "4K Video Downloader"
APP_SUBTITLE = "Editing Edition"

SETTINGS_DIR = Path(os.environ.get("APPDATA", Path.home())) / "YT4KDownloader"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"

# Palette — clean dark studio look
BG_MAIN = "#0F1115"
BG_CARD = "#171A21"
BG_INPUT = "#101318"
BORDER_SUBTLE = "#262B36"
ACCENT = "#E11D48"
ACCENT_HOVER = "#BE123C"
BTN_SECONDARY = "#242936"
BTN_SECONDARY_HOVER = "#2F3647"
TEXT_PRIMARY = "#F3F4F6"
TEXT_MUTED = "#9CA3AF"
TEXT_DIM = "#6B7280"
SUCCESS_BG = "#0F2F23"
SUCCESS_FG = "#34D399"
WARN_BG = "#332211"
WARN_FG = "#FBBF24"


def load_settings() -> dict:
    default_dir = str(Path.home() / "Downloads")
    defaults = {
        "output_dir": default_dir,
        "format_mode": FORMAT_MODE_ORIGINAL,
        "cookies_browser": "",
    }
    try:
        if SETTINGS_FILE.is_file():
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                defaults.update(data)
    except Exception:
        pass
    return defaults


def save_settings(output_dir: str, format_mode: str, cookies_browser: str = "") -> None:
    try:
        SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(
            json.dumps(
                {
                    "output_dir": output_dir,
                    "format_mode": format_mode,
                    "cookies_browser": cookies_browser,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    except Exception:
        pass


class DownloaderApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.title(f"{APP_TITLE} — {APP_SUBTITLE}")
        self.geometry("760x725")
        self.minsize(680, 680)
        self.configure(fg_color=BG_MAIN)

        self.settings = load_settings()
        self.qualities: list[QualityOption] = list(DEFAULT_QUALITIES)
        self.quality_map: dict[str, QualityOption] = {q.label: q for q in self.qualities}
        self.current_info: Optional[VideoInfo] = None
        self.last_output_path: Optional[str] = None
        self._thumb_ctk_image: Optional[ctk.CTkImage] = None

        self._fetch_in_progress = False
        self._download_in_progress = False
        self._cancel_event = threading.Event()

        self._build_ui()
        self._update_ffmpeg_status()

    # ---------------- UI BUILD ----------------

    def _build_ui(self) -> None:
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=24, pady=20)

        # Header
        header = ctk.CTkFrame(container, fg_color="transparent")
        header.pack(fill="x", pady=(0, 14))

        title_wrap = ctk.CTkFrame(header, fg_color="transparent")
        title_wrap.pack(side="left", fill="x", expand=True)

        title_row = ctk.CTkFrame(title_wrap, fg_color="transparent")
        title_row.pack(anchor="w")

        ctk.CTkLabel(
            title_row,
            text=APP_TITLE,
            font=ctk.CTkFont(family="Segoe UI", size=24, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(side="left")

        ctk.CTkLabel(
            title_row,
            text=f"  {APP_SUBTITLE}  ",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color="#FDA4AF",
            fg_color="#3B1520",
            corner_radius=8,
            height=24,
        ).pack(side="left", padx=(10, 0), pady=(2, 0))

        ctk.CTkLabel(
            title_wrap,
            text="YouTube • Instagram • Facebook • TikTok • X • 1000+ sites  |  Up to 4K / 60fps for video editors",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=TEXT_MUTED,
        ).pack(anchor="w", pady=(3, 0))

        self.ffmpeg_badge = ctk.CTkLabel(
            header,
            text="Checking FFmpeg...",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            corner_radius=12,
            height=28,
            padx=12,
        )
        self.ffmpeg_badge.pack(side="right", anchor="n", pady=(4, 0))

        # URL Card
        url_card = self._make_card(container)
        url_card.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            url_card,
            text="Video Link  (YouTube, Instagram, Facebook, TikTok, X, Reddit, Vimeo...)",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w", padx=16, pady=(12, 6))

        url_row = ctk.CTkFrame(url_card, fg_color="transparent")
        url_row.pack(fill="x", padx=16, pady=(0, 14))

        self.url_var = ctk.StringVar()
        self.url_entry = ctk.CTkEntry(
            url_row,
            textvariable=self.url_var,
            placeholder_text="https://youtube.com/...  or  https://instagram.com/reel/...  or  https://facebook.com/...",
            height=40,
            corner_radius=10,
            fg_color=BG_INPUT,
            border_color=BORDER_SUBTLE,
            border_width=1,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=13),
        )
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.url_entry.bind("<Return>", lambda _e: self._on_fetch_clicked())

        self.paste_btn = ctk.CTkButton(
            url_row,
            text="Paste",
            width=72,
            height=40,
            corner_radius=10,
            fg_color=BTN_SECONDARY,
            hover_color=BTN_SECONDARY_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._on_paste_clicked,
        )
        self.paste_btn.pack(side="left", padx=(0, 8))

        self.fetch_btn = ctk.CTkButton(
            url_row,
            text="Fetch Info",
            width=104,
            height=40,
            corner_radius=10,
            fg_color=BTN_SECONDARY,
            hover_color=BTN_SECONDARY_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._on_fetch_clicked,
        )
        self.fetch_btn.pack(side="left")

        # Preview Card
        preview_card = self._make_card(container)
        preview_card.pack(fill="x", pady=(0, 12))

        preview_inner = ctk.CTkFrame(preview_card, fg_color="transparent")
        preview_inner.pack(fill="x", padx=16, pady=12)

        self.thumb_label = ctk.CTkLabel(
            preview_inner,
            text="No Preview",
            width=168,
            height=94,
            corner_radius=8,
            fg_color=BG_INPUT,
            text_color=TEXT_DIM,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        )
        self.thumb_label.pack(side="left", padx=(0, 14))

        meta_wrap = ctk.CTkFrame(preview_inner, fg_color="transparent")
        meta_wrap.pack(side="left", fill="both", expand=True)

        self.video_title_label = ctk.CTkLabel(
            meta_wrap,
            text="Paste a link and click Fetch Info (or download directly)",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
            justify="left",
            wraplength=470,
        )
        self.video_title_label.pack(anchor="w", fill="x", pady=(4, 6))

        self.video_meta_label = ctk.CTkLabel(
            meta_wrap,
            text="Channel: —   •   Duration: —",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=TEXT_MUTED,
            anchor="w",
        )
        self.video_meta_label.pack(anchor="w", pady=(0, 8))

        self.max_res_badge = ctk.CTkLabel(
            meta_wrap,
            text="Available qualities will appear after Fetch",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=TEXT_MUTED,
            fg_color=BG_INPUT,
            corner_radius=6,
            height=24,
            padx=10,
        )
        self.max_res_badge.pack(anchor="w")

        # Options Card
        opts_card = self._make_card(container)
        opts_card.pack(fill="x", pady=(0, 12))

        opts_grid = ctk.CTkFrame(opts_card, fg_color="transparent")
        opts_grid.pack(fill="x", padx=16, pady=(14, 10))
        opts_grid.grid_columnconfigure(0, weight=1, uniform="cols")
        opts_grid.grid_columnconfigure(1, weight=1, uniform="cols")

        # Quality Dropdown
        ctk.CTkLabel(
            opts_grid,
            text="Video Quality",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, sticky="w", padx=(0, 10), pady=(0, 6))

        self.quality_var = ctk.StringVar(value=self.qualities[0].label)
        self.quality_menu = ctk.CTkOptionMenu(
            opts_grid,
            variable=self.quality_var,
            values=[q.label for q in self.qualities],
            height=38,
            corner_radius=10,
            fg_color=BG_INPUT,
            button_color=BTN_SECONDARY,
            button_hover_color=BTN_SECONDARY_HOVER,
            dropdown_fg_color=BG_CARD,
            dropdown_hover_color=BTN_SECONDARY_HOVER,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            dynamic_resizing=False,
        )
        self.quality_menu.grid(row=1, column=0, sticky="ew", padx=(0, 10))

        # Format / Compatibility Dropdown
        ctk.CTkLabel(
            opts_grid,
            text="Output Format / Compatibility",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=1, sticky="w", padx=(10, 0), pady=(0, 6))

        saved_mode = self.settings.get("format_mode", FORMAT_MODE_ORIGINAL)
        if saved_mode not in FORMAT_MODE_LABELS:
            saved_mode = FORMAT_MODE_ORIGINAL
        self.format_var = ctk.StringVar(value=FORMAT_MODE_LABELS[saved_mode])

        self.format_menu = ctk.CTkOptionMenu(
            opts_grid,
            variable=self.format_var,
            values=list(FORMAT_MODE_LABELS.values()),
            height=38,
            corner_radius=10,
            fg_color=BG_INPUT,
            button_color=BTN_SECONDARY,
            button_hover_color=BTN_SECONDARY_HOVER,
            dropdown_fg_color=BG_CARD,
            dropdown_hover_color=BTN_SECONDARY_HOVER,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            dynamic_resizing=False,
            command=self._on_format_changed,
        )
        self.format_menu.grid(row=1, column=1, sticky="ew", padx=(10, 0))

        # Format helper note
        self.format_hint_label = ctk.CTkLabel(
            opts_card,
            text=self._get_format_hint(saved_mode),
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=TEXT_DIM,
            anchor="w",
        )
        self.format_hint_label.pack(anchor="w", padx=16, pady=(0, 10))

        # Browser Cookies Row (for Instagram / Facebook / private videos)
        cookie_row = ctk.CTkFrame(opts_card, fg_color="transparent")
        cookie_row.pack(fill="x", padx=16, pady=(0, 10))

        ctk.CTkLabel(
            cookie_row,
            text="Browser Cookies (for Instagram / Facebook login-only videos):",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(side="left", padx=(0, 10))

        saved_browser = self.settings.get("cookies_browser", "")
        if saved_browser not in COOKIE_BROWSER_LABELS:
            saved_browser = ""
        self.cookie_var = ctk.StringVar(value=COOKIE_BROWSER_LABELS[saved_browser])

        self.cookie_menu = ctk.CTkOptionMenu(
            cookie_row,
            variable=self.cookie_var,
            values=list(COOKIE_BROWSER_LABELS.values()),
            width=210,
            height=34,
            corner_radius=10,
            fg_color=BG_INPUT,
            button_color=BTN_SECONDARY,
            button_hover_color=BTN_SECONDARY_HOVER,
            dropdown_fg_color=BG_CARD,
            dropdown_hover_color=BTN_SECONDARY_HOVER,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            dynamic_resizing=False,
            command=self._on_cookie_changed,
        )
        self.cookie_menu.pack(side="right")

        # Save Folder Row
        ctk.CTkLabel(
            opts_card,
            text="Save Folder",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w", padx=16, pady=(2, 6))

        path_row = ctk.CTkFrame(opts_card, fg_color="transparent")
        path_row.pack(fill="x", padx=16, pady=(0, 14))

        self.path_var = ctk.StringVar(value=self.settings.get("output_dir", str(Path.home() / "Downloads")))
        self.path_entry = ctk.CTkEntry(
            path_row,
            textvariable=self.path_var,
            height=38,
            corner_radius=10,
            fg_color=BG_INPUT,
            border_color=BORDER_SUBTLE,
            border_width=1,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.path_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.browse_btn = ctk.CTkButton(
            path_row,
            text="Browse...",
            width=96,
            height=38,
            corner_radius=10,
            fg_color=BTN_SECONDARY,
            hover_color=BTN_SECONDARY_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._on_browse_clicked,
        )
        self.browse_btn.pack(side="left", padx=(0, 8))

        self.open_folder_btn = ctk.CTkButton(
            path_row,
            text="Open Folder",
            width=100,
            height=38,
            corner_radius=10,
            fg_color=BTN_SECONDARY,
            hover_color=BTN_SECONDARY_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._on_open_folder_clicked,
        )
        self.open_folder_btn.pack(side="left")

        # Progress Card
        prog_card = self._make_card(container)
        prog_card.pack(fill="x", pady=(0, 14))

        top_prog = ctk.CTkFrame(prog_card, fg_color="transparent")
        top_prog.pack(fill="x", padx=16, pady=(12, 6))

        self.status_label = ctk.CTkLabel(
            top_prog,
            text="Ready to download",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        self.status_label.pack(side="left")

        self.percent_label = ctk.CTkLabel(
            top_prog,
            text="0%",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=ACCENT,
            anchor="e",
        )
        self.percent_label.pack(side="right")

        self.progress_bar = ctk.CTkProgressBar(
            prog_card,
            height=12,
            corner_radius=6,
            fg_color=BG_INPUT,
            progress_color=ACCENT,
        )
        self.progress_bar.pack(fill="x", padx=16, pady=(0, 8))
        self.progress_bar.set(0.0)

        self.detail_label = ctk.CTkLabel(
            prog_card,
            text="Select your quality, format, and save folder above.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=TEXT_MUTED,
            anchor="w",
        )
        self.detail_label.pack(anchor="w", padx=16, pady=(0, 12))

        # Action Buttons
        action_row = ctk.CTkFrame(container, fg_color="transparent")
        action_row.pack(fill="x")

        self.cancel_btn = ctk.CTkButton(
            action_row,
            text="Cancel",
            width=120,
            height=46,
            corner_radius=12,
            fg_color=BTN_SECONDARY,
            hover_color=BTN_SECONDARY_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            state="disabled",
            command=self._on_cancel_clicked,
        )
        self.cancel_btn.pack(side="left")

        self.download_btn = ctk.CTkButton(
            action_row,
            text="Download Video",
            height=46,
            corner_radius=12,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            command=self._on_download_clicked,
        )
        self.download_btn.pack(side="right", fill="x", expand=True, padx=(12, 0))

    def _make_card(self, parent: ctk.CTkBaseClass) -> ctk.CTkFrame:
        return ctk.CTkFrame(
            parent,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )

    def _get_format_hint(self, mode: str) -> str:
        if mode == FORMAT_MODE_EDITOR:
            return "Editor-Friendly: Uses native H.264/AAC if available, otherwise auto-converts to high-quality H.264 + AAC MP4 (best for Premiere/AE)."
        return "Original: Zero quality loss & fastest download. Merges original VP9/AV1/H.264 + Opus/AAC streams into MKV."

    def _update_ffmpeg_status(self) -> None:
        if find_ffmpeg():
            self.ffmpeg_badge.configure(
                text="● FFmpeg Ready",
                fg_color=SUCCESS_BG,
                text_color=SUCCESS_FG,
            )
        else:
            self.ffmpeg_badge.configure(
                text="● FFmpeg Missing",
                fg_color=WARN_BG,
                text_color=WARN_FG,
            )

    # ---------------- EVENTS ----------------

    def _current_cookie_browser(self) -> str:
        return LABEL_TO_COOKIE_BROWSER.get(self.cookie_var.get(), "")

    def _on_format_changed(self, selected_label: str) -> None:
        mode = LABEL_TO_FORMAT_MODE.get(selected_label, FORMAT_MODE_ORIGINAL)
        self.format_hint_label.configure(text=self._get_format_hint(mode))
        save_settings(self.path_var.get().strip(), mode, self._current_cookie_browser())

    def _on_cookie_changed(self, selected_label: str) -> None:
        browser = LABEL_TO_COOKIE_BROWSER.get(selected_label, "")
        mode = LABEL_TO_FORMAT_MODE.get(self.format_var.get(), FORMAT_MODE_ORIGINAL)
        save_settings(self.path_var.get().strip(), mode, browser)

    def _on_paste_clicked(self) -> None:
        try:
            text = self.clipboard_get().strip()
        except Exception:
            text = ""
        if text:
            self.url_var.set(text)
            if is_valid_url(text) and not self._fetch_in_progress and not self._download_in_progress:
                self._on_fetch_clicked()

    def _on_browse_clicked(self) -> None:
        initial = self.path_var.get().strip()
        if not os.path.isdir(initial):
            initial = str(Path.home() / "Downloads")
        chosen = filedialog.askdirectory(initialdir=initial, title="Select Download Folder")
        if chosen:
            self.path_var.set(chosen)
            mode = LABEL_TO_FORMAT_MODE.get(self.format_var.get(), FORMAT_MODE_ORIGINAL)
            save_settings(chosen, mode, self._current_cookie_browser())

    def _on_open_folder_clicked(self) -> None:
        target = self.path_var.get().strip()
        if self.last_output_path and os.path.isfile(self.last_output_path) and os.name == "nt":
            os.system(f'explorer /select,"{self.last_output_path}"')
            return
        if os.path.isdir(target):
            if os.name == "nt":
                os.startfile(target)  # type: ignore[attr-defined]
        else:
            messagebox.showwarning("Folder Not Found", f"The folder does not exist yet:\n{target}")

    def _on_fetch_clicked(self) -> None:
        if self._fetch_in_progress or self._download_in_progress:
            return

        url = self.url_var.get().strip()
        if not is_valid_url(url):
            messagebox.showerror("Invalid Link", "Please paste a valid video URL (starting with https://).")
            return

        cookies_browser = self._current_cookie_browser()
        self._fetch_in_progress = True
        self.fetch_btn.configure(state="disabled", text="Fetching...")
        self.download_btn.configure(state="disabled")
        self.status_label.configure(text="Fetching video info and available qualities...")
        self.detail_label.configure(text="Please wait a moment.")

        def worker() -> None:
            try:
                info = fetch_video_info(url, cookies_browser=cookies_browser)
                self.after(0, lambda: self._on_fetch_success(info))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_fetch_error(str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def _on_fetch_success(self, info: VideoInfo) -> None:
        self._fetch_in_progress = False
        self.current_info = info
        self.fetch_btn.configure(state="normal", text="Fetch Info")
        self.download_btn.configure(state="normal")

        self.video_title_label.configure(text=info.title)
        self.video_meta_label.configure(
            text=f"{info.platform}   •   {info.uploader}   •   Duration: {format_duration(info.duration)}"
        )

        if info.max_height:
            fps_txt = f" {info.max_fps}fps" if info.max_fps else ""
            self.max_res_badge.configure(
                text=f"{info.platform} • Max Available: {info.max_height}p{fps_txt}",
                fg_color=SUCCESS_BG,
                text_color=SUCCESS_FG,
            )
        else:
            self.max_res_badge.configure(
                text=f"{info.platform} • Ready to download",
                fg_color=BG_INPUT,
                text_color=TEXT_MUTED,
            )

        self.qualities = info.qualities
        self.quality_map = {q.label: q for q in info.qualities}
        labels = [q.label for q in info.qualities]
        self.quality_menu.configure(values=labels)
        if labels:
            self.quality_var.set(labels[0])

        self.status_label.configure(text="Video info loaded — ready to download")
        self.detail_label.configure(text=f"{len(labels)} quality options detected.")

        if info.thumbnail_url:
            threading.Thread(target=self._load_thumbnail, args=(info.thumbnail_url,), daemon=True).start()

    def _on_fetch_error(self, message: str) -> None:
        self._fetch_in_progress = False
        self.fetch_btn.configure(state="normal", text="Fetch Info")
        self.download_btn.configure(state="normal")
        self.status_label.configure(text="Could not fetch video info")
        self.detail_label.configure(text=message.splitlines()[0][:110])
        messagebox.showerror("Fetch Failed", message)

    def _load_thumbnail(self, thumb_url: str) -> None:
        try:
            req = urllib.request.Request(thumb_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = resp.read()
            img = Image.open(io.BytesIO(data)).convert("RGB")
            img.thumbnail((168, 94), Image.Resampling.LANCZOS)
            ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
            self.after(0, lambda: self._set_thumbnail(ctk_img))
        except Exception:
            pass

    def _set_thumbnail(self, ctk_img: ctk.CTkImage) -> None:
        self._thumb_ctk_image = ctk_img
        self.thumb_label.configure(image=ctk_img, text="")

    def _on_download_clicked(self) -> None:
        if self._download_in_progress or self._fetch_in_progress:
            return

        url = self.url_var.get().strip()
        if not is_valid_url(url):
            messagebox.showerror("Invalid Link", "Please paste a valid video URL.")
            return

        output_dir = self.path_var.get().strip()
        if not output_dir:
            messagebox.showerror("Missing Folder", "Please select a folder to save the downloaded video.")
            return

        selected_q_label = self.quality_var.get()
        quality = self.quality_map.get(selected_q_label, DEFAULT_QUALITIES[0])
        format_mode = LABEL_TO_FORMAT_MODE.get(self.format_var.get(), FORMAT_MODE_ORIGINAL)
        cookies_browser = self._current_cookie_browser()

        save_settings(output_dir, format_mode, cookies_browser)

        self._download_in_progress = True
        self._cancel_event.clear()
        self.last_output_path = None
        self._set_controls_busy(True)
        self.progress_bar.set(0.0)
        self.percent_label.configure(text="0%")
        self.status_label.configure(text="Starting download...")
        self.detail_label.configure(text=selected_q_label)

        def progress_cb(update: ProgressUpdate) -> None:
            self.after(0, lambda u=update: self._apply_progress(u))

        def worker() -> None:
            try:
                final_path = download_video(
                    url=url,
                    quality=quality,
                    format_mode=format_mode,
                    output_dir=output_dir,
                    progress_cb=progress_cb,
                    cancel_event=self._cancel_event,
                    cookies_browser=cookies_browser,
                )
                self.after(0, lambda fp=final_path: self._on_download_success(fp))
            except DownloadCancelled:
                self.after(0, self._on_download_cancelled)
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_download_error(str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def _on_cancel_clicked(self) -> None:
        if self._download_in_progress:
            self._cancel_event.set()
            self.status_label.configure(text="Cancelling download...")
            self.cancel_btn.configure(state="disabled")

    def _apply_progress(self, update: ProgressUpdate) -> None:
        self.status_label.configure(text=update.phase)
        pct = max(0.0, min(100.0, update.percent))
        self.progress_bar.set(pct / 100.0)
        self.percent_label.configure(text=f"{pct:.1f}%" if 0 < pct < 100 else f"{int(pct)}%")

        parts = [p for p in (update.detail, update.speed_text, update.eta_text) if p]
        if parts:
            self.detail_label.configure(text="   •   ".join(parts))

    def _set_controls_busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        self.url_entry.configure(state=state)
        self.paste_btn.configure(state=state)
        self.fetch_btn.configure(state=state)
        self.quality_menu.configure(state=state)
        self.format_menu.configure(state=state)
        self.cookie_menu.configure(state=state)
        self.path_entry.configure(state=state)
        self.browse_btn.configure(state=state)
        self.download_btn.configure(state=state, text="Downloading..." if busy else "Download Video")
        self.cancel_btn.configure(state="normal" if busy else "disabled")

    def _on_download_success(self, final_path: str) -> None:
        self._download_in_progress = False
        self.last_output_path = final_path
        self._set_controls_busy(False)
        self.progress_bar.set(1.0)
        self.percent_label.configure(text="100%")
        self.status_label.configure(text="Download complete!")
        self.detail_label.configure(text=f"Saved: {os.path.basename(final_path)}")
        messagebox.showinfo("Download Complete", f"Video saved successfully:\n\n{final_path}")

    def _on_download_cancelled(self) -> None:
        self._download_in_progress = False
        self._set_controls_busy(False)
        self.progress_bar.set(0.0)
        self.percent_label.configure(text="0%")
        self.status_label.configure(text="Download cancelled")
        self.detail_label.configure(text="Ready when you are.")

    def _on_download_error(self, message: str) -> None:
        self._download_in_progress = False
        self._set_controls_busy(False)
        self.status_label.configure(text="Download failed")
        self.detail_label.configure(text=message.splitlines()[0][:110])
        messagebox.showerror("Download Failed", message)


def main() -> None:
    app = DownloaderApp()
    app.mainloop()


if __name__ == "__main__":
    main()
