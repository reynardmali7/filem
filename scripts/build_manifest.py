"""Scan semua subfolder HLS (.m3u8) di root repo dan generate clips.json."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT_DIR / "clips.json"

REPO_OWNER = "reynardmali7"
REPO_NAME = "filem"
REPO_BRANCH = "main"

IGNORED_DIRS = {
    ".git",
    ".github",
    ".venv",
    "venv",
    "__pycache__",
    "assets",
    "scripts",
    "raw_videos",
    "node_modules",
}

THUMB_CANDIDATES = ("thumb.jpg", "thumb.png", "thumb.webp", "poster.jpg", "poster.png")
PLAYLIST_PRIORITY = ("master.m3u8", "index.m3u8", "playlist.m3u8")


def _humanize_name(name: str) -> str:
    words = re.split(r"[-_\s]+", name.strip())
    return " ".join(w.capitalize() for w in words if w) or name


def _find_playlist(folder: Path) -> Path | None:
    for name in PLAYLIST_PRIORITY:
        candidate = folder / name
        if candidate.is_file():
            return candidate
    m3u8_files = sorted(folder.glob("*.m3u8"))
    return m3u8_files[0] if m3u8_files else None


def _parse_media_playlist(m3u8_path: Path) -> tuple[float, int]:
    """Return (duration_seconds, segment_count) from a media .m3u8 playlist."""
    try:
        text = m3u8_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return 0.0, 0

    lines = [line.strip() for line in text.splitlines() if line.strip()]

    if any(line.startswith("#EXT-X-STREAM-INF") for line in lines):
        for line in lines:
            if not line.startswith("#") and line.lower().endswith(".m3u8"):
                variant_path = (m3u8_path.parent / line).resolve()
                if variant_path.is_file():
                    return _parse_media_playlist(variant_path)
        return 0.0, 0

    duration = 0.0
    segments = 0
    for line in lines:
        if line.startswith("#EXTINF:"):
            raw = line.split(":", 1)[1].split(",", 1)[0].strip()
            try:
                duration += float(raw)
            except ValueError:
                pass
            segments += 1

    if segments == 0:
        segments = sum(
            1
            for line in lines
            if not line.startswith("#")
            and line.lower().endswith((".ts", ".m4s", ".aac"))
        )

    return round(duration, 2), segments


def _folder_size_bytes(folder: Path) -> int:
    total = 0
    for item in folder.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
            except OSError:
                pass
    return total


def _format_duration(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def build_manifest(
    root_dir: Path = ROOT_DIR,
    manifest_path: Path = MANIFEST_PATH,
) -> dict[str, Any]:
    """Scan semua subfolder di root repo yang berisi .m3u8 lalu tulis clips.json."""
    clips: list[dict[str, Any]] = []

    for entry in sorted(root_dir.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir():
            continue
        if entry.name.startswith(".") or entry.name.lower() in IGNORED_DIRS:
            continue

        playlist = _find_playlist(entry)
        if playlist is None:
            continue

        folder_name = entry.name
        meta_path = entry / "meta.json"
        meta: dict[str, Any] = {}
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                meta = {}

        duration_sec, segment_count = _parse_media_playlist(playlist)
        size_bytes = _folder_size_bytes(entry)

        thumb_rel: str | None = None
        for candidate_name in THUMB_CANDIDATES:
            cand = entry / candidate_name
            if cand.is_file():
                thumb_rel = cand.relative_to(root_dir).as_posix()
                break

        stat = playlist.stat()
        default_created = datetime.fromtimestamp(
            stat.st_mtime, tz=timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

        clips.append(
            {
                "id": folder_name,
                "folder": folder_name,
                "title": str(meta.get("title") or _humanize_name(folder_name)),
                "description": str(meta.get("description") or ""),
                "tags": list(meta.get("tags") or []),
                "src": playlist.relative_to(root_dir).as_posix(),
                "thumbnail": thumb_rel,
                "duration": duration_sec,
                "durationLabel": _format_duration(duration_sec),
                "segments": segment_count,
                "sizeMB": round(size_bytes / (1024 * 1024), 2),
                "createdAt": str(meta.get("createdAt") or default_created),
            }
        )

    payload = {
        "repo": {
            "owner": REPO_OWNER,
            "name": REPO_NAME,
            "branch": REPO_BRANCH,
            "pagesUrl": f"https://{REPO_OWNER}.github.io/{REPO_NAME}/",
            "rawUrl": f"https://raw.githubusercontent.com/{REPO_OWNER}/{REPO_NAME}/{REPO_BRANCH}/",
            "githubUrl": f"https://github.com/{REPO_OWNER}/{REPO_NAME}",
        },
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "count": len(clips),
        "clips": clips,
    }
    manifest_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return payload


if __name__ == "__main__":
    result = build_manifest()
    print(f"Manifest diperbarui: {MANIFEST_PATH} ({result['count']} clip ditemukan)")
    for item in result["clips"]:
        print(
            f"  - [{item['folder']}] {item['title']} | {item['durationLabel']} "
            f"| {item['segments']} segmen | {item['sizeMB']} MB -> {item['src']}"
        )
