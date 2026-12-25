"""Build an offline CLI plus web UI for the current operating system and CPU."""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
import sysconfig
import zipfile
from importlib.metadata import distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def runtime_licenses():
    roots = (Path(sysconfig.get_path("stdlib")), Path(sys.base_prefix))
    candidates = (base / name for base in roots for name in ("LICENSE.txt", "LICENSE"))
    for path in candidates:
        if path.is_file() and b"PYTHON SOFTWARE FOUNDATION" in path.read_bytes().upper():
            yield path, "PYTHON-LICENSE.txt"
            break
    else:
        raise SystemExit("Cannot find the Python runtime license.")
    for file in distribution("pyinstaller").files or []:
        if file.name == "COPYING.txt" and ".dist-info" in str(file):
            yield file.locate(), "PYINSTALLER-LICENSE.txt"
            break
    else:
        raise SystemExit("Cannot find the PyInstaller license.")


def verify_assets(exe):
    from PyInstaller.archive.readers import CArchiveReader

    bundle = CArchiveReader(str(exe))
    extensions = {".html", ".svg", ".webp", ".js", ".css", ".woff2", ".txt"}
    for asset in Path("tidetape/public").rglob("*"):
        if not asset.is_file() or asset.suffix not in extensions:
            continue
        if str(asset) not in bundle.toc or bundle.extract(str(asset)) != asset.read_bytes():
            raise SystemExit(f"Missing or changed asset in the executable: {asset}")


def build():
    os.chdir(ROOT)
    if not Path("tidetape/public/bundle/app.js").is_file():
        raise SystemExit("Build the web app first with npm ci and npm run build.")
    system = {"darwin": "macos", "win32": "windows", "linux": "linux"}[sys.platform]
    cpu = {"aarch64": "arm64", "amd64": "x64", "x86_64": "x64"}.get(
        platform.machine().lower(), platform.machine().lower()
    )
    name = "Tidetape"
    out = ROOT / "dist"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            # The app never opens an interactive Python prompt.
            "--exclude-module",
            "readline",
            "--paths",
            ".",
            "--name",
            name,
            "--specpath",
            "build",
            "--distpath",
            str(out),
            "--collect-data",
            "tidetape",
            "scripts/entry.py",
        ],
        check=True,
    )
    exe = out / (name + (".exe" if sys.platform == "win32" else ""))
    verify_assets(exe)
    check = json.loads(
        subprocess.check_output([str(exe), "--demo", "stats", "--year", "2026"], text=True)
    )
    if not check["prompts"] or len(check["sources"]) < 2:
        raise SystemExit("Bundled demo failed to load")
    dst = out / f"tidetape-{system}-{cpu}.zip"
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.write(exe, exe.name)
        for path, arcname in runtime_licenses():
            z.write(path, arcname)
        for name in (
            "LICENSE",
            "README.md",
            "README.zh-CN.md",
            "SECURITY.md",
            "tidetape/public/bundle/NOTICES.txt",
            "docs/NATIVE-NOTICES.txt",
        ):
            z.write(name, Path(name).name)
    print(f"Built and smoke tested {dst.name}")


if __name__ == "__main__":
    build()
