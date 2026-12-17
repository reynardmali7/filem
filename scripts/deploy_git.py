"""Helper Python untuk validasi ukuran file, commit/push Git, dan setup GitHub Pages."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from scripts.build_manifest import ROOT_DIR, build_manifest

GITHUB_MAX_FILE_BYTES = 100 * 1024 * 1024  # 100 MB hard limit GitHub
GITHUB_WARN_FILE_BYTES = 50 * 1024 * 1024  # 50 MB warning threshold


def _run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    res = subprocess.run(cmd, cwd=ROOT_DIR, text=True, capture_output=True)
    if check and res.returncode != 0:
        raise RuntimeError(
            f"Command gagal ({' '.join(cmd)}):\n{res.stdout}\n{res.stderr}"
        )
    return res


def check_file_sizes() -> tuple[list[tuple[Path, float]], list[tuple[Path, float]]]:
    """Periksa apakah ada file yang melebihi batas ukuran GitHub."""
    oversized: list[tuple[Path, float]] = []
    warnings: list[tuple[Path, float]] = []

    for path in ROOT_DIR.rglob("*"):
        if not path.is_file():
            continue
        if ".git" in path.parts or "raw_videos" in path.parts:
            continue
        size = path.stat().st_size
        size_mb = round(size / (1024 * 1024), 2)
        if size >= GITHUB_MAX_FILE_BYTES:
            oversized.append((path.relative_to(ROOT_DIR), size_mb))
        elif size >= GITHUB_WARN_FILE_BYTES:
            warnings.append((path.relative_to(ROOT_DIR), size_mb))

    return oversized, warnings


def git_push(message: str = "Update HLS clips and player") -> None:
    """Rescan clips.json, cek ukuran file, lalu git add, commit, dan push."""
    manifest = build_manifest()
    print(f"[Manifest] {manifest['count']} clip tercatat di clips.json")

    oversized, warnings = check_file_sizes()
    for rel, mb in warnings:
        print(f"[PERINGATAN] File > 50 MB: {rel} ({mb} MB)")
    if oversized:
        details = "\n".join(f"  - {rel} ({mb} MB)" for rel, mb in oversized)
        raise RuntimeError(
            f"Ada file melebihi batas 100 MB GitHub! Perkecil durasi segmen HLS:\n{details}"
        )

    _run(["git", "add", "-A"])
    status = _run(["git", "status", "--porcelain"]).stdout.strip()
    if not status:
        print("[Git] Tidak ada perubahan untuk di-commit.")
    else:
        commit_res = _run(["git", "commit", "-m", message])
        print(commit_res.stdout.strip())

    push_res = _run(["git", "push", "-u", "origin", "main"])
    if push_res.stdout.strip():
        print(push_res.stdout.strip())
    if push_res.stderr.strip():
        print(push_res.stderr.strip())
    print("[OK] Push ke origin/main selesai.")


def enable_github_pages(repo: str = "reynardmali7/filem", branch: str = "main") -> dict:
    """Aktifkan atau cek status GitHub Pages untuk repo via gh api."""
    check_res = _run(["gh", "api", f"repos/{repo}/pages"], check=False)
    if check_res.returncode == 0:
        data = json.loads(check_res.stdout)
        print(f"[Pages] Sudah aktif: {data.get('html_url')}")
        return data

    payload = json.dumps({"source": {"branch": branch, "path": "/"}})
    create_res = subprocess.run(
        [
            "gh",
            "api",
            "--method",
            "POST",
            f"repos/{repo}/pages",
            "--input",
            "-",
        ],
        cwd=ROOT_DIR,
        input=payload,
        text=True,
        capture_output=True,
    )
    if create_res.returncode != 0:
        raise RuntimeError(
            f"Gagal mengaktifkan GitHub Pages:\n{create_res.stdout}\n{create_res.stderr}"
        )
    data = json.loads(create_res.stdout)
    print(f"[Pages] Berhasil diaktifkan: {data.get('html_url')}")
    return data
