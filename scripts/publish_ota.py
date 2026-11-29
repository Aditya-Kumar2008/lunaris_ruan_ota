#!/usr/bin/env python3
"""Publish a Lunaris AOSP (ruan) full or incremental OTA to builds/ruan.json."""

import argparse
import hashlib
import json
import os
import subprocess
import zipfile
from pathlib import Path


def parse_metadata(zip_path: Path) -> dict[str, str]:
    meta: dict[str, str] = {}
    with zipfile.ZipFile(zip_path, "r") as zf:
        raw = zf.read("META-INF/com/android/metadata").decode("utf-8", errors="replace")
    for line in raw.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            meta[k.strip()] = v.strip()
    return meta


def file_hashes(path: Path) -> tuple[str, str, int]:
    sha256 = hashlib.sha256()
    md5 = hashlib.md5()
    size = 0
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            sha256.update(chunk)
            md5.update(chunk)
            size += len(chunk)
    return sha256.hexdigest(), md5.hexdigest(), size


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("ota_zip", type=Path, help="Path to OTA zip")
    parser.add_argument("--tag", required=True, help="Release tag (e.g. v3.13-20261129-inc)")
    parser.add_argument("--url", default="", help="Direct download URL (SourceForge for >2GB full OTAs; auto-set for GitHub Releases)")
    parser.add_argument("--upload-github", action="store_true", help="Upload OTA zip to GitHub Releases")
    parser.add_argument("--version", default="3.13", help="Lunaris version string (must match ro.lunaris.build.version)")
    parser.add_argument("--buildtype", default="Community", help="Build type (must match ro.lunaris.releasetype)")
    parser.add_argument("--notes", default="Lunaris AOSP v3.13 OTA for ruan", help="Release notes")
    args = parser.parse_args()

    zip_path = args.ota_zip.resolve()
    repo_dir = Path(__file__).resolve().parent.parent
    feed_path = repo_dir / "builds" / "ruan.json"

    meta = parse_metadata(zip_path)
    sha256_hex, md5_hex, size = file_hashes(zip_path)
    timestamp = int(meta.get("post-timestamp") or int(zip_path.stat().st_mtime))

    download_url = args.url
    if args.upload_github:
        if size >= 2 * 1024 * 1024 * 1024:
            raise SystemExit("File is >= 2 GiB; host on SourceForge and pass --url instead of --upload-github.")
        subprocess.run(
            ["gh", "release", "create", args.tag, str(zip_path), "--title", args.tag, "--notes", args.notes],
            cwd=repo_dir,
            check=True,
        )
        download_url = (
            f"https://github.com/Aditya-Kumar2008/lunaris_ruan_ota/releases/download/{args.tag}/{zip_path.name}"
        )

    if not download_url:
        raise SystemExit("Provide --url or --upload-github.")

    entry = {
        "filename": zip_path.name,
        "download": download_url,
        "timestamp": timestamp,
        "sha256": sha256_hex,
        "md5": md5_hex,
        "size": size,
        "version": args.version,
        "buildtype": args.buildtype,
        "maintainer": "Aditya (@NotYoursAditya)",
        "device": "ruan",
        "os_patch_level": meta.get("post-security-patch-level", "2026-11-01"),
        "os_sdk_level": int(meta.get("post-sdk-level", "36")),
        "ota_property_files": meta.get("ota-property-files", ""),
    }

    feed = {"response": [entry]}
    feed_path.write_text(json.dumps(feed, indent=2) + "\n")

    subprocess.run(["git", "add", "builds/ruan.json"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", f"ruan: publish {args.tag}"], cwd=repo_dir, check=True)
    subprocess.run(["git", "push", "origin", "main"], cwd=repo_dir, check=True)
    print(f"Published {zip_path.name} ({size} bytes) -> {download_url}")


if __name__ == "__main__":
    main()
