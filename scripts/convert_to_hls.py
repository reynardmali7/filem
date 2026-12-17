"""Konversi video ke HLS (.m3u8 + .ts) + thumbnail otomatis menggunakan Python & FFmpeg."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from scripts.build_manifest import CLIPS_DIR, build_manifest

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".flv", ".wmv"}


def find_ffmpeg() -> str:
    """Cari binary ffmpeg terbaik di PATH (utamakan yang sepaket dengan ffprobe / non-ImageMagick)."""
    candidates: list[str] = []
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory:
            continue
        exe = Path(directory) / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        if exe.is_file():
            candidates.append(str(exe))

    # Prioritaskan binary yang punya ffprobe di folder yang sama dan bukan dari ImageMagick
    for cand in candidates:
        parent = Path(cand).parent
        ffprobe_exe = parent / ("ffprobe.exe" if os.name == "nt" else "ffprobe")
        if ffprobe_exe.is_file() and "imagemagick" not in cand.lower():
            return cand

    for cand in candidates:
        if "imagemagick" not in cand.lower():
            return cand

    fallback = shutil.which("ffmpeg")
    if fallback:
        return fallback
    raise RuntimeError(
        "FFmpeg tidak ditemukan di PATH. Pastikan FFmpeg sudah terpasang."
    )


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return slug or "video-clip"


def convert_video_to_hls(
    input_path: Path,
    slug: str | None = None,
    title: str | None = None,
    description: str = "",
    tags: list[str] | None = None,
    segment_time: int = 4,
    crf: int = 23,
    max_height: int | None = 720,
    overwrite: bool = False,
) -> Path:
    """Convert file video menjadi subfolder HLS di clips/<slug>/."""
    src = Path(input_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"File video tidak ditemukan: {src}")

    clip_slug = slugify(slug or src.stem)
    clip_title = title or src.stem.replace("_", " ").replace("-", " ").strip()
    out_dir = CLIPS_DIR / clip_slug

    if out_dir.exists():
        if not overwrite:
            raise FileExistsError(
                f"Folder clip sudah ada: {out_dir}. Gunakan --overwrite untuk menimpa."
            )
        shutil.rmtree(out_dir)

    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = find_ffmpeg()

    playlist_path = out_dir / "index.m3u8"
    segment_pattern = out_dir / "seg_%03d.ts"
    thumb_path = out_dir / "thumb.jpg"

    vf_filters: list[str] = []
    if max_height:
        # Scale down only if video height > max_height, keep even dimensions
        vf_filters.append(f"scale=-2:'min({max_height},ih)'")

    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(src),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-sc_threshold",
        "0",
        "-g",
        "48",
        "-keyint_min",
        "48",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-ac",
        "2",
    ]
    if vf_filters:
        cmd.extend(["-vf", ",".join(vf_filters)])

    cmd.extend(
        [
            "-f",
            "hls",
            "-hls_time",
            str(segment_time),
            "-hls_playlist_type",
            "vod",
            "-hls_flags",
            "independent_segments",
            "-hls_segment_filename",
            str(segment_pattern),
            str(playlist_path),
        ]
    )

    print(f"[FFmpeg] Mengonversi '{src.name}' -> clips/{clip_slug}/ ...")
    res = subprocess.run(cmd, text=True, capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg gagal:\n{res.stderr[-1500:]}")

    # Extract thumbnail frame (pada detik ke-1 atau frame pertama jika durasi pendek)
    thumb_cmd = [
        ffmpeg,
        "-y",
        "-ss",
        "00:00:01",
        "-i",
        str(src),
        "-frames:v",
        "1",
        "-vf",
        "scale=640:-2",
        "-q:v",
        "3",
        str(thumb_path),
    ]
    thumb_res = subprocess.run(thumb_cmd, text=True, capture_output=True)
    if thumb_res.returncode != 0 or not thumb_path.is_file():
        # Fallback ambil frame detik 0
        thumb_cmd[3] = "00:00:00"
        subprocess.run(thumb_cmd, text=True, capture_output=True)

    meta = {
        "title": clip_title,
        "description": description,
        "tags": tags or [],
        "sourceFile": src.name,
        "createdAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    build_manifest()
    print(f"[OK] Selesai: {playlist_path}")
    return out_dir


def create_sample_clip(
    slug: str = "sample-clip",
    title: str = "Sample Clip — Uji Coba HLS",
    duration: int = 12,
    overwrite: bool = True,
) -> Path:
    """Buat 1 video clip HLS uji coba (visual + audio) langsung dengan Python & FFmpeg."""
    ffmpeg = find_ffmpeg()
    out_dir = CLIPS_DIR / slugify(slug)
    if out_dir.exists():
        if not overwrite:
            raise FileExistsError(f"Folder sample sudah ada: {out_dir}")
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    playlist_path = out_dir / "index.m3u8"
    segment_pattern = out_dir / "seg_%03d.ts"
    thumb_path = out_dir / "thumb.jpg"

    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size=1280x720:rate=24:duration={duration}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:beep_factor=2:duration={duration}",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "24",
        "-pix_fmt",
        "yuv420p",
        "-g",
        "48",
        "-keyint_min",
        "48",
        "-sc_threshold",
        "0",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-shortest",
        "-f",
        "hls",
        "-hls_time",
        "4",
        "-hls_playlist_type",
        "vod",
        "-hls_flags",
        "independent_segments",
        "-hls_segment_filename",
        str(segment_pattern),
        str(playlist_path),
    ]

    print(f"[FFmpeg] Membuat sample HLS ({duration}s) di clips/{out_dir.name}/ ...")
    res = subprocess.run(cmd, text=True, capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"Gagal membuat sample HLS:\n{res.stderr[-1500:]}")

    # Thumbnail dari segmen pertama
    first_ts = out_dir / "seg_000.ts"
    if first_ts.is_file():
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-ss",
                "00:00:01",
                "-i",
                str(first_ts),
                "-frames:v",
                "1",
                "-vf",
                "scale=640:-2",
                "-q:v",
                "3",
                str(thumb_path),
            ],
            text=True,
            capture_output=True,
        )

    meta = {
        "title": title,
        "description": "Clip uji coba bawaan untuk memastikan player HLS (.m3u8 + .ts) berjalan lancar.",
        "tags": ["sample", "hls", "720p"],
        "createdAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    build_manifest()
    print(f"[OK] Sample clip dibuat: {playlist_path}")
    return out_dir


def batch_convert_folder(
    source_dir: Path,
    segment_time: int = 4,
    crf: int = 23,
    max_height: int | None = 720,
    overwrite: bool = False,
) -> list[Path]:
    """Konversi semua file video di dalam satu folder ke clips/<nama>/."""
    folder = Path(source_dir).resolve()
    if not folder.is_dir():
        raise NotADirectoryError(f"Folder sumber tidak ditemukan: {folder}")

    videos = sorted(
        p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS
    )
    if not videos:
        print(f"Tidak ada file video ditemukan di: {folder}")
        return []

    outputs: list[Path] = []
    for idx, video in enumerate(videos, start=1):
        print(f"\n=== [{idx}/{len(videos)}] {video.name} ===")
        out = convert_video_to_hls(
            video,
            segment_time=segment_time,
            crf=crf,
            max_height=max_height,
            overwrite=overwrite,
        )
        outputs.append(out)
    return outputs
