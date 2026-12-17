"""Konversi video ke HLS (.m3u8 + .ts) dengan durasi segmen adaptif agar aman size & jumlah file."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from scripts.build_manifest import IGNORED_DIRS, ROOT_DIR
from scripts.github_api import MAX_FILE_MB

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".flv", ".wmv"}


def _find_binary(name: str) -> str:
    exe_name = f"{name}.exe" if os.name == "nt" else name
    candidates: list[str] = []
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory:
            continue
        exe = Path(directory) / exe_name
        if exe.is_file():
            candidates.append(str(exe))

    for cand in candidates:
        parent = Path(cand).parent
        sibling = parent / ("ffprobe.exe" if os.name == "nt" else "ffprobe")
        if sibling.is_file() and "imagemagick" not in cand.lower():
            return cand

    for cand in candidates:
        if "imagemagick" not in cand.lower():
            return cand

    fallback = shutil.which(name)
    if fallback:
        return fallback
    raise RuntimeError(f"{name} tidak ditemukan di PATH. Pastikan FFmpeg sudah terpasang.")


def find_ffmpeg() -> str:
    return _find_binary("ffmpeg")


def find_ffprobe() -> str | None:
    try:
        return _find_binary("ffprobe")
    except RuntimeError:
        return None


def probe_video_duration(input_path: Path) -> float | None:
    """Ambil durasi video (detik) via ffprobe untuk menentukan ukuran segmen HLS adaptif."""
    ffprobe = find_ffprobe()
    if not ffprobe:
        return None
    res = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(input_path),
        ],
        text=True,
        capture_output=True,
    )
    if res.returncode != 0:
        return None
    try:
        val = float((res.stdout or "").strip())
        return val if val > 0 else None
    except ValueError:
        return None


def choose_adaptive_segment_time(duration_sec: float | None) -> int:
    """Pilih durasi segmen HLS aman agar jumlah file .ts tidak meledak pada video panjang."""
    if not duration_sec:
        return 6
    if duration_sec <= 20 * 60:      # <= 20 menit -> <= ~200 file
        return 6
    if duration_sec <= 60 * 60:      # 20 - 60 menit -> ~120 - 360 file
        return 10
    if duration_sec <= 120 * 60:     # 1 - 2 jam -> ~240 - 480 file
        return 15
    return 20                        # > 2 jam -> jaga jumlah segmen tetap ringkas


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
    segment_time: int | None = None,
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
        print(f"[Info] Menimpa folder lama lokal: {target_folder}/")
        shutil.rmtree(out_dir)

    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = find_ffmpeg()

    duration_sec = probe_video_duration(src)
    chosen_seg = segment_time or choose_adaptive_segment_time(duration_sec)
    if duration_sec:
        est_segs = max(1, int(duration_sec / chosen_seg) + 1)
        print(
            f"[Probe] Durasi {duration_sec/60:.1f} menit -> segmen HLS adaptif {chosen_seg}s "
            f"(estimasi ~{est_segs} file .ts)"
        )

    playlist_path = out_dir / "index.m3u8"
    segment_pattern = out_dir / "seg_%04d.ts"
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
        "-force_key_frames",
        f"expr:gte(t,n_forced*{chosen_seg})",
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
            str(chosen_seg),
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

    # Validasi cepat ukuran setiap segmen .ts
    max_bytes = int(MAX_FILE_MB * 1024 * 1024)
    ts_files = sorted(out_dir.glob("*.ts"))
    oversized = [f for f in ts_files if f.stat().st_size > max_bytes]
    if oversized:
        names = ", ".join(f"{f.name} ({f.stat().st_size / (1024*1024):.1f} MB)" for f in oversized)
        raise RuntimeError(
            f"Ada segmen .ts melebihi batas aman {MAX_FILE_MB:.0f} MB: {names}. "
            f"Coba kecilkan --segment-time atau naikkan --crf."
        )

    # Extract thumbnail
    thumb_ts = "00:00:03" if (duration_sec and duration_sec > 5) else "00:00:01"
    thumb_cmd = [
        ffmpeg,
        "-y",
        "-ss",
        thumb_ts,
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
        "segmentTime": chosen_seg,
        "createdAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    total_mb = sum(p.stat().st_size for p in out_dir.rglob("*") if p.is_file()) / (1024 * 1024)
    print(f"[OK] Selesai: {playlist_path} ({len(ts_files)} segmen .ts, total {total_mb:.2f} MB)")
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
    segment_pattern = out_dir / "seg_%04d.ts"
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
        "-sc_threshold",
        "0",
        "-force_key_frames",
        "expr:gte(t,n_forced*4)",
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

    first_ts = out_dir / "seg_0000.ts"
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
    print(f"[OK] Sample clip dibuat: {playlist_path}")
    return out_dir
