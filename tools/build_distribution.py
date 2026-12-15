"""Build the forge's release assets from the tracked source (the release builder).

Usage: python tools/build_distribution.py OUTDIR

Writes into OUTDIR (outside this checkout):
  ReSkate-Forge-<version>.zip   tracked files under ReSkate-Forge-<version>/
  SHA256SUMS.txt                "<sha256> *ReSkate-Forge-<version>.zip"
  release-notes.md              the CHANGELOG section "## <version> - YYYY-MM-DD"

The version comes from pyproject.toml. The CHANGELOG must carry a section for it.
The private folders (ReSkate Studio/, local-config/, workspaces/) never ship,
whether or not Git is available to list the tracked files.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
PRIVATE_DIRS = {"ReSkate Studio", "local-config", "workspaces", "ci-workspaces"}
SKIP_DIRS = {"__pycache__", ".git", ".pytest_cache", ".venv", "build", "dist"} | PRIVATE_DIRS
SKIP_SUFFIXES = {".pyc", ".pyo", ".fbx", ".glb", ".gltf", ".blend", ".fbmod", ".fbproject", ".cas", ".fas"}


def version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'(?m)^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"', text)
    if not match:
        raise SystemExit("pyproject.toml has no x.y.z version")
    return match.group(1)


def release_notes(ver: str) -> str:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(rf"(?ms)^## {re.escape(ver)} - \d{{4}}-\d{{2}}-\d{{2}}\s*\n(.*?)(?=^## |\Z)", text)
    if not match:
        raise SystemExit(f"CHANGELOG.md needs a '## {ver} - YYYY-MM-DD' section before a release")
    return match.group(1).strip() + "\n"


def tracked_files() -> list[str]:
    """Git-tracked files when Git can say; otherwise a walk with the same private exclusions."""
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True, timeout=30)
        names = [n for n in out.stdout.decode("utf-8").split("\0") if n]
    except (OSError, subprocess.SubprocessError):
        names = []
        for path in ROOT.rglob("*"):
            if path.is_file():
                names.append(path.relative_to(ROOT).as_posix())
    keep = []
    for name in sorted(names):
        parts = name.split("/")
        if any(p in SKIP_DIRS for p in parts[:-1]) or Path(name).suffix.lower() in SKIP_SUFFIXES:
            continue
        path = ROOT / name
        if path.is_symlink():
            raise ValueError(f"Symlinks not allowed: {name}")
        if path.is_file():
            keep.append(name)
    return keep


def build(outdir: Path) -> dict:
    outdir = outdir.resolve()
    if outdir == ROOT or outdir.is_relative_to(ROOT):
        raise SystemExit("OUTDIR must be outside the project tree")
    ver = version()
    notes = release_notes(ver)
    outdir.mkdir(parents=True, exist_ok=True)
    asset = outdir / f"ReSkate-Forge-{ver}.zip"
    if asset.exists():
        raise SystemExit(f"{asset} exists; a release asset is never rebuilt in place")
    prefix = f"ReSkate-Forge-{ver}/"
    files = tracked_files()
    with zipfile.ZipFile(asset, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=8) as archive:
        for name in files:
            info = zipfile.ZipInfo(prefix + name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, (ROOT / name).read_bytes())
    digest = hashlib.sha256(asset.read_bytes()).hexdigest()
    (outdir / "SHA256SUMS.txt").write_text(f"{digest} *{asset.name}\n", encoding="utf-8", newline="\n")
    (outdir / "release-notes.md").write_text(notes, encoding="utf-8", newline="\n")
    return {"asset": str(asset), "files": len(files), "bytes": asset.stat().st_size, "sha256": digest,
            "version": ver, "notes": str(outdir / "release-notes.md")}


def main() -> int:
    parser = argparse.ArgumentParser(description="Build ReSkate-Forge release assets from tracked files")
    parser.add_argument("outdir", help="Empty or new folder outside this checkout")
    result = build(Path(parser.parse_args().outdir))
    print(f"Built {result['asset']} ({result['files']} files, {result['bytes']} bytes, sha256 {result['sha256']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
