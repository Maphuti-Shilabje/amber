#!/usr/bin/env bash
# Package Amber browser extension for Firefox Add-ons (AMO) and Chrome Web Store.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
EXT_DIR="${REPO_ROOT}/extension"

python3 - "${EXT_DIR}" "${REPO_ROOT}" <<'PY'
import json
import sys
import zipfile
from pathlib import Path

ext_dir = Path(sys.argv[1])
repo_root = Path(sys.argv[2])
manifest = json.loads((ext_dir / "manifest.json").read_text(encoding="utf-8"))
version = manifest.get("version", "0.0.0")
out_zip = repo_root / f"amber-extension-v{version}.zip"

excluded_dirs = {"promo", "__pycache__"}
excluded_names = {".gitkeep", ".DS_Store"}

added = []
with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for path in sorted(ext_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ext_dir)
        if any(part in excluded_dirs for part in rel.parts):
            continue
        if rel.name in excluded_names or rel.name.startswith("."):
            continue
        zf.write(path, rel.as_posix())
        added.append(rel.as_posix())

size_kb = out_zip.stat().st_size / 1024.0
print(f"[OK] Packaged {out_zip.name} ({size_kb:.1f} KB, {len(added)} files):")
for name in added:
    print(f"  - {name}")
PY
