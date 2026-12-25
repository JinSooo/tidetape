"""Build an offline CLI plus web UI for the current operating system and CPU."""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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
    check = json.loads(
        subprocess.check_output([str(exe), "--demo", "stats", "--year", "2026"], text=True)
    )
    if not check["prompts"] or len(check["sources"]) < 2:
        raise SystemExit("Bundled demo failed to load")
    dst = out / f"tidetape-{system}-{cpu}.zip"
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.write(exe, exe.name)
        for name in (
            "LICENSE",
            "README.md",
            "README.zh-CN.md",
            "SECURITY.md",
            "tidetape/public/bundle/NOTICES.txt",
        ):
            z.write(name, Path(name).name)
    print(f"Built and smoke tested {dst.name}")


if __name__ == "__main__":
    build()
