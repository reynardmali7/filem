"""CLI Python super simple untuk konversi HLS, multi-repo upload aman (batched), & hemat disk lokal.

Pemakaian utama (1 perintah = convert HLS -> upload aman per batch ke filem-data-N -> update clips.json -> hapus lokal):
    python manage.py "video.mp4" -f "nama folder"

Opsi berguna:
    --keep-local         Simpan juga folder HLS di lokal setelah upload
    --no-push            Konversi lokal saja tanpa upload ke GitHub
    --batch-files 25     Maks jumlah file per batch API (default: 25)
    --batch-mb 35        Maks MB per batch API (default: 35)
    --max-repo-mb 700    Batas MB per repo sebelum auto buat repo baru (default: 700)

Perintah tambahan:
    python manage.py serve                  # Preview lokal (auto play lokal / fallback repo)
    python manage.py list                   # Lihat semua clip & repo penyimpanannya
    python manage.py status                 # Cek kapasitas repo filem-data-* & disk lokal
    python manage.py sync                   # Sinkronkan clips.json terbaru dari GitHub
    python manage.py delete -f "nama"       # Hapus clip dari repo & clips.json
    python manage.py cleanup                # Hapus folder clip lokal yang sudah ada di GitHub
    python manage.py scan                   # Scan folder lokal & gabungkan ke clips.json
    python manage.py push-player -m "msg"   # Push update kode player/script (bukan video)
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

from scripts.build_manifest import (
    IGNORED_DIRS,
    MANIFEST_PATH,
    REPO_BRANCH,
    REPO_NAME,
    REPO_OWNER,
    ROOT_DIR,
    build_manifest,
    inspect_clip_folder,
    load_manifest,
    make_manifest_payload,
    save_manifest,
    upsert_clip_in_list,
)
from scripts.convert_to_hls import (
    convert_video_to_hls,
    create_sample_clip,
    sanitize_folder_name,
)
from scripts.deploy_git import enable_github_pages, git_push
from scripts.github_api import (
    DATA_REPO_PREFIX,
    DEFAULT_BRANCH,
    MAX_BATCH_FILES,
    MAX_BATCH_MB,
    MAX_REPO_FILES,
    MAX_REPO_MB,
    GitHubAPIClient,
)
from scripts.serve import run_server

SUBCOMMANDS = {
    "serve",
    "list",
    "status",
    "sync",
    "delete",
    "cleanup",
    "scan",
    "sample",
    "push-player",
    "pages",
}


def _upload_clip_and_register(
    out_dir: Path,
    *,
    target_repo: str | None = None,
    keep_local: bool = False,
    max_batch_files: int = MAX_BATCH_FILES,
    max_batch_mb: float = MAX_BATCH_MB,
    max_repo_mb: float = MAX_REPO_MB,
    max_repo_files: int = MAX_REPO_FILES,
) -> dict:
    """Upload folder HLS ke repo data via API (batched), update clips.json di repo utama, lalu hapus lokal."""
    gh = GitHubAPIClient(owner=REPO_OWNER)

    # 1. Baca clips.json terbaru dari repo utama agar clip lama tidak hilang
    remote_manifest, remote_sha = gh.fetch_remote_json(REPO_NAME, "clips.json", REPO_BRANCH)
    base_clips = list((remote_manifest or load_manifest()).get("clips", []))

    existing_entry = next((c for c in base_clips if c.get("id") == out_dir.name), None)
    existing_repo = existing_entry.get("repo") if existing_entry else None

    # 2. Hitung ukuran & jumlah file clip ini
    temp_info = inspect_clip_folder(out_dir)
    clip_mb = float(temp_info["sizeMB"])
    clip_files = int(temp_info["fileCount"])

    # 3. Pilih repo tujuan (auto multi-repo filem-data-N jika tidak di-override)
    if target_repo:
        repo_short = target_repo.split("/", 1)[1] if "/" in target_repo else target_repo
        branch = DEFAULT_BRANCH
    else:
        repo_short, branch = gh.select_or_create_data_repo(
            clip_size_mb=clip_mb,
            clip_file_count=clip_files,
            existing_repo=existing_repo,
            max_repo_mb=max_repo_mb,
            max_repo_files=max_repo_files,
        )

    repo_full = f"{REPO_OWNER}/{repo_short}"
    print(
        f"[Target] Repo: {repo_full} (branch: {branch}) | "
        f"Batch aman: <= {max_batch_files} file & <= {max_batch_mb:.0f} MB"
    )

    # 4. Upload aman per batch
    gh.upload_folder_batched(
        local_folder=out_dir,
        remote_folder_name=out_dir.name,
        repo_name=repo_short,
        branch=branch,
        max_batch_files=max_batch_files,
        max_batch_mb=max_batch_mb,
    )

    # 5. Update clips.json (lokal & langsung ke repo utama via API tanpa git bloat)
    clip_entry = inspect_clip_folder(out_dir, repo_full_name=repo_full, branch=branch)
    merged_clips = upsert_clip_in_list(base_clips, clip_entry)
    payload = save_manifest(merged_clips)
    content_bytes = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

    gh.put_remote_file(
        repo_name=REPO_NAME,
        file_path="clips.json",
        content_bytes=content_bytes,
        message=f"Register HLS clip: {out_dir.name} ({repo_short})",
        branch=REPO_BRANCH,
        sha=remote_sha,
    )
    print(f"[Manifest] clips.json di {REPO_OWNER}/{REPO_NAME} diperbarui ({payload['count']} clip).")

    # 6. Auto-hapus folder lokal agar hardisk tidak penuh
    if not keep_local:
        shutil.rmtree(out_dir)
        print(f"[Clean] Folder lokal '{out_dir.name}/' dihapus otomatis (hemat {clip_mb:.2f} MB di PC).")
    else:
        print(f"[Keep] Folder lokal '{out_dir.name}/' tetap dipertahankan (--keep-local).")

    enc = quote(out_dir.name)
    print("\n=== SELESAI ===")
    print(f"  Data Repo  : https://github.com/{repo_full}/tree/{branch}/{enc}")
    print(f"  Player URL : https://{REPO_OWNER}.github.io/{REPO_NAME}/?clip={enc}")
    return clip_entry


def _run_direct_convert(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog='python manage.py "video.mp4" -f "nama folder"',
        description="Konversi video ke HLS, upload aman per batch ke multi-repo GitHub, lalu bersihkan lokal.",
    )
    parser.add_argument("video", type=Path, help="Path file video (.mp4, .mkv, dll)")
    parser.add_argument("-f", "--folder", help="Nama folder tujuan (default: nama file video)")
    parser.add_argument("--title", help="Judul clip di player (default: nama folder)")
    parser.add_argument("--desc", default="", help="Deskripsi singkat clip")
    parser.add_argument("--tags", default="", help="Tag dipisah koma (opsional)")
    parser.add_argument(
        "--segment-time",
        type=int,
        default=None,
        help="Durasi per segmen .ts (detik). Kosongkan = otomatis adaptif sesuai panjang video.",
    )
    parser.add_argument("--crf", type=int, default=23, help="Kualitas video H.264 (default: 23)")
    parser.add_argument("--max-height", type=int, default=720, help="Tinggi maksimal (0 = asli)")
    parser.add_argument("--repo", help="Paksa upload ke nama repo tertentu (opsional)")
    parser.add_argument("--batch-files", type=int, default=MAX_BATCH_FILES, help=f"Maks file per batch (default: {MAX_BATCH_FILES})")
    parser.add_argument("--batch-mb", type=float, default=MAX_BATCH_MB, help=f"Maks MB per batch (default: {MAX_BATCH_MB})")
    parser.add_argument("--max-repo-mb", type=float, default=MAX_REPO_MB, help=f"Batas MB per repo data (default: {MAX_REPO_MB})")
    parser.add_argument("--max-repo-files", type=int, default=MAX_REPO_FILES, help=f"Batas file per repo data (default: {MAX_REPO_FILES})")
    parser.add_argument("--keep-local", action="store_true", help="Jangan hapus folder HLS lokal setelah upload")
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

    if args.no_push:
        build_manifest(preserve_remote=True)
        print(f"[OK] Disimpan lokal di '{out_dir.name}/' (skip upload karena --no-push).")
        return 0

    _upload_clip_and_register(
        out_dir,
        target_repo=args.repo,
        keep_local=args.keep_local,
        max_batch_files=args.batch_files,
        max_batch_mb=args.batch_mb,
        max_repo_mb=args.max_repo_mb,
        max_repo_files=args.max_repo_files,
    )
    return 0


def _cmd_list() -> None:
    manifest = load_manifest()
    clips = manifest.get("clips", [])
    print(f"Total clip terdaftar di clips.json: {len(clips)}")
    for idx, c in enumerate(clips, start=1):
        folder = c.get("folder") or c.get("id")
        has_local = (ROOT_DIR / folder).is_dir()
        loc_tag = "LOKAL+REPO" if has_local else "REPO ONLY"
        print(
            f"  {idx:2d}. {folder}/ | {c.get('durationLabel', '—')} | "
            f"{c.get('segments', 0)} segmen | {c.get('sizeMB', 0)} MB | "
            f"{c.get('repo', '?')} [{loc_tag}]"
        )


def _cmd_status() -> None:
    gh = GitHubAPIClient(owner=REPO_OWNER)
    data_repos = gh.list_data_repos(prefix=DATA_REPO_PREFIX)
    print(f"=== Status Multi-Repo ({REPO_OWNER}/{DATA_REPO_PREFIX}*) ===")
    if not data_repos:
        print("  Belum ada repo data (akan dibuat otomatis saat upload pertama).")
    for repo in data_repos:
        name = repo["name"]
        branch = repo.get("default_branch") or DEFAULT_BRANCH
        size_mb = float(repo.get("size", 0)) / 1024.0
        _, tree_sha = gh.get_branch_head(name, branch)
        file_count = len(gh.get_repo_tree_blobs(name, tree_sha))
        print(
            f"  - {REPO_OWNER}/{name}: {size_mb:.2f}/{MAX_REPO_MB:.0f} MB | "
            f"{file_count}/{MAX_REPO_FILES} file"
        )

    local_clip_bytes = 0
    local_folders: list[str] = []
    for entry in sorted(ROOT_DIR.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir() or entry.name.startswith(".") or entry.name.lower() in IGNORED_DIRS:
            continue
        if any(entry.glob("*.m3u8")):
            local_folders.append(entry.name)
            local_clip_bytes += sum(f.stat().st_size for f in entry.rglob("*") if f.is_file())

    print("\n=== Status Disk Lokal (C:\\HSL) ===")
    print(
        f"  Folder clip lokal: {len(local_folders)} ({local_clip_bytes / (1024*1024):.2f} MB)"
        + (f" -> {', '.join(local_folders)}" if local_folders else "")
    )


def _cmd_sync() -> None:
    gh = GitHubAPIClient(owner=REPO_OWNER)
    remote_manifest, _ = gh.fetch_remote_json(REPO_NAME, "clips.json", REPO_BRANCH)
    if not remote_manifest:
        print("clips.json belum ada di repo remote.")
        return
    MANIFEST_PATH.write_text(
        json.dumps(remote_manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"[Sync] clips.json lokal disinkronkan dari {REPO_OWNER}/{REPO_NAME} ({remote_manifest.get('count', 0)} clip).")


def _cmd_delete(folder_name: str) -> None:
    target = sanitize_folder_name(folder_name)
    gh = GitHubAPIClient(owner=REPO_OWNER)
    remote_manifest, remote_sha = gh.fetch_remote_json(REPO_NAME, "clips.json", REPO_BRANCH)
    clips = list((remote_manifest or load_manifest()).get("clips", []))

    entry = next((c for c in clips if c.get("id") == target or c.get("folder") == target), None)
    if entry:
        repo_full = entry.get("repo") or f"{REPO_OWNER}/{REPO_NAME}"
        repo_short = repo_full.split("/", 1)[1]
        branch = entry.get("branch") or REPO_BRANCH
        deleted_count = gh.delete_remote_folder(repo_short, target, branch)
        print(f"[GitHub] Dihapus {deleted_count} file dari {repo_full}/{target}/")

        remaining = [c for c in clips if c.get("id") != entry.get("id")]
        payload = save_manifest(remaining)
        content_bytes = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        gh.put_remote_file(
            repo_name=REPO_NAME,
            file_path="clips.json",
            content_bytes=content_bytes,
            message=f"Remove HLS clip: {target}",
            branch=REPO_BRANCH,
            sha=remote_sha,
        )
        print(f"[Manifest] '{target}' dihapus dari clips.json.")
    else:
        print(f"[Info] '{target}' tidak ditemukan di clips.json.")

    local_dir = ROOT_DIR / target
    if local_dir.is_dir():
        shutil.rmtree(local_dir)
        print(f"[Local] Folder lokal '{target}/' ikut dihapus.")


def _cmd_cleanup() -> None:
    manifest = load_manifest()
    remote_ids = {c.get("folder") or c.get("id") for c in manifest.get("clips", [])}
    freed = 0
    removed: list[str] = []
    for entry in sorted(ROOT_DIR.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir() or entry.name.startswith(".") or entry.name.lower() in IGNORED_DIRS:
            continue
        if entry.name in remote_ids and any(entry.glob("*.m3u8")):
            freed += sum(f.stat().st_size for f in entry.rglob("*") if f.is_file())
            shutil.rmtree(entry)
            removed.append(entry.name)

    if removed:
        print(
            f"[Cleanup] Menghapus {len(removed)} folder lokal ({freed / (1024*1024):.2f} MB): "
            + ", ".join(removed)
        )
    else:
        print("[Cleanup] Sudah bersih — tidak ada folder clip lokal yang perlu dihapus.")


def _run_subcommand(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python manage.py")
    sub = parser.add_subparsers(dest="command", required=True)

    p_serve = sub.add_parser("serve", help="Jalankan server lokal (auto play lokal / fallback repo)")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--no-browser", action="store_true")

    sub.add_parser("list", help="Tampilkan daftar semua clip & lokasi reponya")
    sub.add_parser("status", help="Cek penggunaan kapasitas repo filem-data-* & disk lokal")
    sub.add_parser("sync", help="Ambil clips.json terbaru dari GitHub")

    p_del = sub.add_parser("delete", help="Hapus clip dari GitHub & clips.json")
    p_del.add_argument("-f", "--folder", required=True, help="Nama folder clip yang ingin dihapus")

    sub.add_parser("cleanup", help="Hapus folder clip lokal yang sudah aman di GitHub")
    sub.add_parser("scan", help="Scan folder HLS lokal & gabungkan ke clips.json")

    p_sample = sub.add_parser("sample", help="Buat sample clip HLS uji coba")
    p_sample.add_argument("-f", "--folder", default="sample-clip")
    p_sample.add_argument("--title", default="Sample Clip — Uji Coba HLS")
    p_sample.add_argument("--duration", type=int, default=12)
    p_sample.add_argument("--upload", action="store_true", help="Upload ke multi-repo via API")
    p_sample.add_argument("--keep-local", action="store_true")

    p_push = sub.add_parser("push-player", help="Git push update kode player/script ke repo utama")
    p_push.add_argument("-m", "--message", default="Update HLS player and Python toolkit")

    sub.add_parser("pages", help="Cek/aktifkan GitHub Pages")

    args = parser.parse_args(argv)

    if args.command == "serve":
        run_server(host=args.host, port=args.port, open_browser=not args.no_browser)
    elif args.command == "list":
        _cmd_list()
    elif args.command == "status":
        _cmd_status()
    elif args.command == "sync":
        _cmd_sync()
    elif args.command == "delete":
        _cmd_delete(args.folder)
    elif args.command == "cleanup":
        _cmd_cleanup()
    elif args.command == "scan":
        data = build_manifest(preserve_remote=True)
        print(f"Manifest clips.json diperbarui: {data['count']} clip.")
    elif args.command == "sample":
        out_dir = create_sample_clip(
            folder_name=args.folder,
            title=args.title,
            duration=args.duration,
            overwrite=True,
        )
        if args.upload:
            _upload_clip_and_register(out_dir, keep_local=args.keep_local)
        else:
            build_manifest(preserve_remote=True)
    elif args.command == "push-player":
        git_push(message=args.message)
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
