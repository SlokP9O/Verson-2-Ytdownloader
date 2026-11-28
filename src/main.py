import os
import re
import threading
from urllib.parse import urlparse, parse_qs, urlunparse
import flet as ft
import yt_dlp


def clean_yt_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        # Keep only 'v' query param for watch URLs, drop tracking params like 'si'
        if "youtube.com" in parsed.netloc and parsed.path == "/watch":
            qs = parse_qs(parsed.query)
            clean_query = f"v={qs['v'][0]}" if "v" in qs and qs["v"] else ""
            return urlunparse((parsed.scheme or "https", parsed.netloc, parsed.path, "", clean_query, ""))
        # Strip query params on youtu.be / shorts links
        return urlunparse((parsed.scheme or "https", parsed.netloc, parsed.path, "", "", ""))
    except Exception:
        return url


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", name).strip()
    return cleaned


def get_output_dir() -> str:
    android_downloads = "/storage/emulated/0/Download"
    base_dir = android_downloads if os.path.isdir(android_downloads) else os.path.expanduser("~/Downloads")
    target_dir = os.path.join(base_dir, "YtDownloaderbySPECGR")
    os.makedirs(target_dir, exist_ok=True)
    return target_dir


def main(page: ft.Page):
    page.title = "YT Media Downloader"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = "#0D1117"
    page.padding = 0
    page.spacing = 0

    active_mode = {"mode": "mp3"}
    is_downloading = {"busy": False}

    url_field = ft.TextField(
        label="YouTube URL",
        hint_text="https://youtu.be/...",
        border_radius=12,
        filled=True,
        bgcolor="#161B22",
        border_color="#30363D",
        focused_border_color="#58A6FF",
        expand=True,
    )

    filename_field = ft.TextField(
        label="Custom Filename (optional)",
        hint_text="Leave blank to use video title",
        border_radius=12,
        filled=True,
        bgcolor="#161B22",
        border_color="#30363D",
        focused_border_color="#58A6FF",
    )

    quality_dropdown = ft.Dropdown(
        label="Video Quality Preset",
        value="720",
        visible=False,
        border_radius=12,
        filled=True,
        bgcolor="#161B22",
        border_color="#30363D",
        options=[
            ft.dropdown.Option("best", "Best Available MP4"),
            ft.dropdown.Option("720", "720p HD MP4"),
            ft.dropdown.Option("480", "480p MP4"),
            ft.dropdown.Option("360", "360p MP4"),
        ],
    )

    preset_badge = ft.Container(
        content=ft.Text(
            "Preset: Best Audio Stream -> .../YtDownloaderbySPECGR",
            size=12,
            color="#8B949E",
        ),
        padding=ft.padding.symmetric(horizontal=12, vertical=8),
        bgcolor="#161B22",
        border_radius=10,
        border=ft.border.all(1, "#21262D"),
    )

    progress_bar = ft.ProgressBar(
        value=0,
        visible=False,
        color="#58A6FF",
        bgcolor="#21262D",
        border_radius=8,
    )

    status_text = ft.Text(
        value="Ready — paste a link and hit Download.",
        size=13,
        color="#8B949E",
    )

    async def paste_clipboard(e):
        try:
            clip = await page.clipboard.get()
            if clip:
                url_field.value = clip.strip()
                status_text.value = "Pasted URL from clipboard."
                status_text.color = "#58A6FF"
                page.update()
        except Exception:
            status_text.value = "Type or paste the YouTube URL directly."
            status_text.color = "#D29922"
            page.update()

    def clear_inputs(e):
        if is_downloading["busy"]:
            return
        url_field.value = ""
        filename_field.value = ""
        status_text.value = "Cleared."
        status_text.color = "#8B949E"
        page.update()

    def run_download_job(clean_url: str, custom_name: str, mode: str, quality: str):
        try:
            out_dir = get_output_dir()
            safe_name = sanitize_filename(custom_name) if custom_name else ""
            outtmpl = (
                os.path.join(out_dir, f"{safe_name}.%(ext)s")
                if safe_name
                else os.path.join(out_dir, "%(title)s.%(ext)s")
            )

            def hook(d):
                if d.get("status") == "downloading":
                    total = d.get("total_bytes") or d.get("total_bytes_estimate")
                    done = d.get("downloaded_bytes", 0)
                    if total and total > 0:
                        pct = min(max(done / total, 0.0), 1.0)
                        progress_bar.value = pct
                        status_text.value = f"Downloading {mode.upper()}: {int(pct * 100)}%"
                        status_text.color = "#E6EDF3"
                        page.update()
                elif d.get("status") == "finished":
                    progress_bar.value = 1.0
                    status_text.value = "Finalizing file in YtDownloaderbySPECGR..."
                    status_text.color = "#58A6FF"
                    page.update()

            if mode == "mp3":
                fmt = "bestaudio[ext=m4a]/bestaudio/best"
            else:
                if quality == "best":
                    fmt = "best[ext=mp4]/best"
                else:
                    fmt = f"best[height<={quality}][ext=mp4]/best[ext=mp4]/best"

            ydl_opts = {
                "format": fmt,
                "outtmpl": outtmpl,
                "progress_hooks": [hook],
                "noplaylist": True,
                "quiet": True,
                "no_warnings": True,
            }

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(clean_url, download=True)
                saved_file = ydl.prepare_filename(info)

            status_text.value = f"Saved: {os.path.basename(saved_file)}"
            status_text.color = "#3FB950"
        except Exception as exc:
            status_text.value = f"Failed: {str(exc)[:140]}"
            status_text.color = "#F85149"
        finally:
            is_downloading["busy"] = False
            download_btn.disabled = False
            progress_bar.visible = False
            page.update()

    def on_download_click(e):
        if is_downloading["busy"]:
            return
        clean_url = clean_yt_url(url_field.value or "")
        if not clean_url or ("youtube.com" not in clean_url and "youtu.be" not in clean_url):
            status_text.value = "Enter a valid YouTube link first."
            status_text.color = "#F85149"
            page.update()
            return

        is_downloading["busy"] = True
        download_btn.disabled = True
        progress_bar.visible = True
        progress_bar.value = None
        status_text.value = f"Running {active_mode['mode'].upper()} preset..."
        status_text.color = "#58A6FF"
        page.update()

        t = threading.Thread(
            target=run_download_job,
            args=(clean_url, filename_field.value or "", active_mode["mode"], quality_dropdown.value or "720"),
            daemon=True,
        )
        t.start()

    download_btn = ft.ElevatedButton(
        content=ft.Row(
            [
                ft.Icon(ft.Icons.DOWNLOAD_ROUNDED, size=18),
                ft.Text("Download MP3", weight=ft.FontWeight.BOLD),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=8,
        ),
        on_click=on_download_click,
        height=48,
        style=ft.ButtonStyle(
            bgcolor="#238636",
            color="#FFFFFF",
            shape=ft.RoundedRectangleBorder(radius=12),
        ),
    )

    def switch_mode(mode: str):
        active_mode["mode"] = mode
        is_mp3 = mode == "mp3"
        mp3_btn.style = ft.ButtonStyle(
            bgcolor="#1F6FEB" if is_mp3 else "#161B22",
            color="#FFFFFF" if is_mp3 else "#8B949E",
            shape=ft.RoundedRectangleBorder(radius=10),
        )
        mp4_btn.style = ft.ButtonStyle(
            bgcolor="#1F6FEB" if not is_mp3 else "#161B22",
            color="#FFFFFF" if not is_mp3 else "#8B949E",
            shape=ft.RoundedRectangleBorder(radius=10),
        )
        quality_dropdown.visible = not is_mp3
        preset_badge.content.value = (
            "Preset: Audio Stream -> .../YtDownloaderbySPECGR"
            if is_mp3
            else f"Preset: MP4 ({quality_dropdown.value}) -> .../YtDownloaderbySPECGR"
        )
        download_btn.content.controls[1].value = "Download MP3" if is_mp3 else "Download MP4"
        page.update()

    def on_quality_change(e):
        if active_mode["mode"] == "mp4":
            preset_badge.content.value = f"Preset: MP4 ({quality_dropdown.value}) -> .../YtDownloaderbySPECGR"
            page.update()

    quality_dropdown.on_change = on_quality_change

    mp3_btn = ft.ElevatedButton(
        content=ft.Text("MP3 Audio", weight=ft.FontWeight.W_600),
        on_click=lambda e: switch_mode("mp3"),
        expand=True,
        height=42,
        style=ft.ButtonStyle(
            bgcolor="#1F6FEB",
            color="#FFFFFF",
            shape=ft.RoundedRectangleBorder(radius=10),
        ),
    )

    mp4_btn = ft.ElevatedButton(
        content=ft.Text("MP4 Video", weight=ft.FontWeight.W_600),
        on_click=lambda e: switch_mode("mp4"),
        expand=True,
        height=42,
        style=ft.ButtonStyle(
            bgcolor="#161B22",
            color="#8B949E",
            shape=ft.RoundedRectangleBorder(radius=10),
        ),
    )

    main_card = ft.Container(
        content=ft.Column(
            [
                ft.Container(
                    content=ft.Row([mp3_btn, mp4_btn], spacing=8),
                    padding=4,
                    bgcolor="#0D1117",
                    border_radius=12,
                    border=ft.border.all(1, "#21262D"),
                ),
                preset_badge,
                ft.Row(
                    [
                        url_field,
                        ft.IconButton(
                            icon=ft.Icons.CONTENT_PASTE_ROUNDED,
                            tooltip="Paste URL",
                            on_click=paste_clipboard,
                            style=ft.ButtonStyle(bgcolor="#161B22", color="#58A6FF"),
                        ),
                        ft.IconButton(
                            icon=ft.Icons.CLEAR_ROUNDED,
                            tooltip="Clear",
                            on_click=clear_inputs,
                            style=ft.ButtonStyle(bgcolor="#161B22", color="#8B949E"),
                        ),
                    ],
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                filename_field,
                quality_dropdown,
                download_btn,
                progress_bar,
                status_text,
            ],
            spacing=14,
        ),
        padding=20,
        bgcolor="#161B22",
        border_radius=18,
        border=ft.border.all(1, "#30363D"),
    )

    watermark = ft.Container(
        content=ft.Text(
            "made by arkline",
            size=12,
            italic=True,
            color="#6E7681",
        ),
        alignment=ft.alignment.center,
        padding=ft.padding.only(bottom=14, top=8),
    )

    page.add(
        ft.Column(
            [
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("YT Downloader", size=24, weight=ft.FontWeight.BOLD, color="#F0F6FC"),
                            ft.Text("Direct audio & video presets", size=12, color="#8B949E"),
                        ],
                        spacing=2,
                    ),
                    padding=ft.padding.only(left=20, right=20, top=24, bottom=12),
                ),
                ft.Container(
                    content=main_card,
                    padding=ft.padding.symmetric(horizontal=16),
                    expand=True,
                ),
                watermark,
            ],
            expand=True,
            spacing=0,
        )
    )


ft.run(main)
