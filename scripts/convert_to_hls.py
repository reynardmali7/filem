"""Konversi video ke HLS (.m3u8 + .ts) di folder root repo menggunakan Python & FFmpeg."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from scripts.build_manifest import IGNORED_DIRS, ROOT_DIR, build_manifest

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


def sanitize_folder_name(name: str) -> str:
    """Bersihkan nama folder dari karakter ilegal OS sambil mempertahankan spasi/huruf/angka."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name.strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned:
        raise ValueError("Nama folder tidak boleh kosong.")
    if cleaned.lower() in IGNORED_DIRS or cleaned.startswith("."):
        raise ValueError(f"Nama folder '{cleaned}' dicadangkan oleh sistem, gunakan nama lain.")
    return cleaned


def convert_video_to_hls(
    input_path: Path,
    folder_name: str | None = None,
    title: str | None = None,
    description: str = "",
    tags: list[str] | None = None,
    segment_time: int = 4,
    crf: int = 23,
    max_height: int | None = 720,
    overwrite: bool = True,
) -> Path:
    """Convert file video menjadi HLS di <ROOT>/<folder_name>/."""
    src = Path(input_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"File video tidak ditemukan: {src}")

    target_folder = sanitize_folder_name(folder_name or src.stem)
    clip_title = title or target_folder
    out_dir = ROOT_DIR / target_folder

    if out_dir.exists():
        if not overwrite:
            raise FileExistsError(
                f"Folder '{target_folder}' sudah ada. Gunakan --overwrite untuk menimpa."
            )
        print(f"[Info] Menimpa folder lama: {target_folder}/")
        shutil.rmtree(out_dir)

    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = find_ffmpeg()

    playlist_path = out_dir / "index.m3u8"
    segment_pattern = out_dir / "seg_%03d.ts"
    thumb_path = out_dir / "thumb.jpg"

    vf_filters: list[str] = []
    if max_height:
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

    print(f"[FFmpeg] Mengonversi '{src.name}' -> '{target_folder}/' ...")
    res = subprocess.run(cmd, text=True, capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg gagal:\n{res.stderr[-1500:]}")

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
    folder_name: str = "sample-clip",
    title: str = "Sample Clip — Uji Coba HLS",
    duration: int = 12,
    overwrite: bool = True,
) -> Path:
    """Buat 1 video clip HLS uji coba di <ROOT>/<folder_name>/."""
    ffmpeg = find_ffmpeg()
    target_folder = sanitize_folder_name(folder_name)
    out_dir = ROOT_DIR / target_folder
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

    print(f"[FFmpeg] Membuat sample HLS ({duration}s) di '{target_folder}/' ...")
    res = subprocess.run(cmd, text=True, capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"Gagal membuat sample HLS:\n{res.stderr[-1500:]}")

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
