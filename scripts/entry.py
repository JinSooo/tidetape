"""Frozen executable entry point."""

from tidetape.__main__ import main
from tidetape.server import PUBLIC

if __name__ == "__main__":
    for name in (
        "index.html",
        "bundle/app.js",
        "bundle/reader.woff2",
        "bundle/player.js",
        "art/headland.webp",
    ):
        if not (PUBLIC / name).is_file():
            raise SystemExit("The UI is incomplete. Reinstall Tidetape.")
    main()
