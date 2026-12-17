"""CLI Python utama untuk mengelola HLS Video Clip Player (reynardmali7/filem).

Contoh pemakaian:
    python manage.py sample
    python manage.py convert video.mp4 --title "Clip 1"
    python manage.py batch raw_videos/
    python manage.py scan
    python manage.py serve --port 8000
    python manage.py push -m "Tambah video clip baru"
    python manage.py pages
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scripts.build_manifest import build_manifest
from scripts.convert_to_hls import (
    batch_convert_folder,
    convert_video_to_hls,
    create_sample_clip,
)
from scripts.deploy_git import enable_github_pages, git_push
from scripts.serve import run_server


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python manage.py",
        description="Toolkit Python untuk mengelola HLS (.m3u8 + .ts) video clips & player.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # convert
    p_conv = sub.add_parser("convert", help="Konversi 1 file video ke HLS di clips/<slug>/")
    p_conv.add_argument("video", type=Path, help="Path file video (.mp4, .mkv, dll)")
    p_conv.add_argument("--slug", help="Nama folder clip di dalam clips/ (opsional)")
    p_conv.add_argument("--title", help="Judul yang tampil di player")
    p_conv.add_argument("--desc", default="", help="Deskripsi singkat clip")
    p_conv.add_argument("--tags", default="", help="Daftar tag dipisah koma, misal: aksi,trailer")
    p_conv.add_argument("--segment-time", type=int, default=4, help="Durasi per segmen .ts (detik)")
    p_conv.add_argument("--crf", type=int, default=23, help="Kualitas H.264 (18=tinggi, 28=kecil)")
    p_conv.add_argument("--max-height", type=int, default=720, help="Tinggi maksimal video (0 = asli)")
    p_conv.add_argument("--overwrite", action="store_true", help="Timpa jika folder clip sudah ada")

    # batch
    p_batch = sub.add_parser("batch", help="Konversi semua video dalam 1 folder ke HLS")
    p_batch.add_argument("folder", type=Path, help="Folder berisi file video sumber")
    p_batch.add_argument("--segment-time", type=int, default=4, help="Durasi per segmen .ts (detik)")
    p_batch.add_argument("--crf", type=int, default=23, help="Kualitas H.264")
    p_batch.add_argument("--max-height", type=int, default=720, help="Tinggi maksimal video (0 = asli)")
    p_batch.add_argument("--overwrite", action="store_true", help="Timpa clip yang sudah ada")

    # sample
    p_sample = sub.add_parser("sample", help="Buat video clip HLS uji coba (FFmpeg test pattern)")
    p_sample.add_argument("--slug", default="sample-clip", help="Nama subfolder clip")
    p_sample.add_argument("--title", default="Sample Clip — Uji Coba HLS", help="Judul clip")
    p_sample.add_argument("--duration", type=int, default=12, help="Durasi video dalam detik")

    # scan
    sub.add_parser("scan", help="Scan ulang folder clips/ dan perbarui clips.json")

    # serve
    p_serve = sub.add_parser("serve", help="Jalankan local Python HTTP server untuk preview")
    p_serve.add_argument("--host", default="127.0.0.1", help="Host bind (default: 127.0.0.1)")
    p_serve.add_argument("--port", type=int, default=8000, help="Port HTTP (default: 8000)")
    p_serve.add_argument("--no-browser", action="store_true", help="Jangan buka browser otomatis")

    # push
    p_push = sub.add_parser("push", help="Scan manifest, cek ukuran file, commit & push ke GitHub")
    p_push.add_argument("-m", "--message", default="Update HLS clips", help="Pesan commit Git")

    # pages
    p_pages = sub.add_parser("pages", help="Aktifkan atau cek URL GitHub Pages")
    p_pages.add_argument("--repo", default="reynardmali7/filem", help="Repo GitHub (owner/name)")
    p_pages.add_argument("--branch", default="main", help="Branch untuk GitHub Pages")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "convert":
        tags = [t.strip() for t in args.tags.split(",") if t.strip()]
        convert_video_to_hls(
            input_path=args.video,
            slug=args.slug,
            title=args.title,
            description=args.desc,
            tags=tags,
            segment_time=args.segment_time,
            crf=args.crf,
            max_height=args.max_height or None,
            overwrite=args.overwrite,
        )
    elif args.command == "batch":
        batch_convert_folder(
            source_dir=args.folder,
            segment_time=args.segment_time,
            crf=args.crf,
            max_height=args.max_height or None,
            overwrite=args.overwrite,
        )
    elif args.command == "sample":
        create_sample_clip(
            slug=args.slug,
            title=args.title,
            duration=args.duration,
            overwrite=True,
        )
    elif args.command == "scan":
        data = build_manifest()
        print(f"Manifest clips.json diperbarui: {data['count']} clip ditemukan.")
        for c in data["clips"]:
            print(f"  - {c['id']}: {c['title']} ({c['durationLabel']}, {c['segments']} segmen, {c['sizeMB']} MB)")
    elif args.command == "serve":
        run_server(host=args.host, port=args.port, open_browser=not args.no_browser)
    elif args.command == "push":
        git_push(message=args.message)
    elif args.command == "pages":
        enable_github_pages(repo=args.repo, branch=args.branch)

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
