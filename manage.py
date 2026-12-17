"""CLI Python super simple untuk konversi video ke HLS & upload ke GitHub (reynardmali7/filem).

Pemakaian utama (1 perintah = konversi ke HLS + update playlist + upload ke GitHub):
    python manage.py "video.mp4" -f "nama folder"

Perintah tambahan:
    python manage.py serve                  # Preview lokal (otomatis play lokal)
    python manage.py scan                   # Scan ulang folder .m3u8 -> clips.json
    python manage.py push -m "pesan"        # Upload semua perubahan ke GitHub
    python manage.py sample -f "sample-clip" # Buat video uji coba HLS
    python manage.py pages                  # Cek/aktifkan GitHub Pages
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scripts.build_manifest import build_manifest
from scripts.convert_to_hls import convert_video_to_hls, create_sample_clip
from scripts.deploy_git import enable_github_pages, git_push
from scripts.serve import run_server

SUBCOMMANDS = {"serve", "scan", "push", "sample", "pages"}


def _run_direct_convert(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog='python manage.py "video.mp4" -f "nama folder"',
        description="Konversi video ke HLS di <nama folder>/ lalu upload ke GitHub.",
    )
    parser.add_argument("video", type=Path, help="Path file video (.mp4, .mkv, dll)")
    parser.add_argument(
        "-f",
        "--folder",
        help="Nama folder tujuan di root repo (default: nama file video)",
    )
    parser.add_argument("--title", help="Judul clip di player (default: nama folder)")
    parser.add_argument("--desc", default="", help="Deskripsi singkat clip")
    parser.add_argument("--tags", default="", help="Tag dipisah koma (opsional)")
    parser.add_argument("--segment-time", type=int, default=4, help="Durasi per segmen .ts (detik)")
    parser.add_argument("--crf", type=int, default=23, help="Kualitas video H.264 (default: 23)")
    parser.add_argument("--max-height", type=int, default=720, help="Tinggi maksimal (0 = asli)")
    parser.add_argument("--no-push", action="store_true", help="Konversi lokal saja tanpa upload ke GitHub")

    args = parser.parse_args(argv)
    tags = [t.strip() for t in args.tags.split(",") if t.strip()]

    out_dir = convert_video_to_hls(
        input_path=args.video,
        folder_name=args.folder,
        title=args.title,
        description=args.desc,
        tags=tags,
        segment_time=args.segment_time,
        crf=args.crf,
        max_height=args.max_height or None,
        overwrite=True,
    )

    if not args.no_push:
        git_push(message=f"Add HLS clip: {out_dir.name}", folder_name=out_dir.name)
    else:
        print(f"[OK] Disimpan lokal di '{out_dir.name}/' (skip upload karena --no-push).")

    return 0


def _run_subcommand(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="python manage.py",
        description="Toolkit Python HLS Video Clip Player.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_serve = sub.add_parser("serve", help="Jalankan server lokal (otomatis play lokal)")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--no-browser", action="store_true")

    sub.add_parser("scan", help="Scan ulang folder HLS di root -> clips.json")

    p_push = sub.add_parser("push", help="Commit & upload semua perubahan ke GitHub")
    p_push.add_argument("-m", "--message", default="Update HLS clips")

    p_sample = sub.add_parser("sample", help="Buat sample clip HLS uji coba")
    p_sample.add_argument("-f", "--folder", default="sample-clip", help="Nama folder sample")
    p_sample.add_argument("--title", default="Sample Clip — Uji Coba HLS")
    p_sample.add_argument("--duration", type=int, default=12)
    p_sample.add_argument("--push", action="store_true", help="Langsung upload ke GitHub")

    sub.add_parser("pages", help="Cek/aktifkan GitHub Pages")

    args = parser.parse_args(argv)

    if args.command == "serve":
        run_server(host=args.host, port=args.port, open_browser=not args.no_browser)
    elif args.command == "scan":
        data = build_manifest()
        print(f"Manifest clips.json diperbarui: {data['count']} clip ditemukan.")
        for c in data["clips"]:
            print(f"  - {c['folder']}/ : {c['title']} ({c['durationLabel']}, {c['segments']} segmen, {c['sizeMB']} MB)")
    elif args.command == "push":
        git_push(message=args.message)
    elif args.command == "sample":
        out_dir = create_sample_clip(
            folder_name=args.folder,
            title=args.title,
            duration=args.duration,
            overwrite=True,
        )
        if args.push:
            git_push(message=f"Add sample clip: {out_dir.name}", folder_name=out_dir.name)
    elif args.command == "pages":
        enable_github_pages()

    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    if not args or args[0] in {"-h", "--help"}:
        print(__doc__.strip())
        return 0

    if args[0] in SUBCOMMANDS:
        return _run_subcommand(args)

    return _run_direct_convert(args)


if __name__ == "__main__":
    raise SystemExit(main())
