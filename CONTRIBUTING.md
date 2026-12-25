# Contributing to Tidetape

A useful adapter starts with one small, invented conversation. Share the product version, operating system, file shape and expected visible turns. Use fake IDs, made-up prompts and synthetic usage counts. Please keep real exports out of issues, commits, screenshots and logs.

## Run locally

Use Python 3.10 or newer, uv and Node 24 or newer.

```sh
uv sync --frozen
npm ci
npm run build
uv run tidetape --demo
```

After changing the web app, rebuild it before testing. The Python package serves the built files directly. There is no separate development server. To exercise imports without mixing them into your library, choose a new private folder with `uv run tidetape --data-dir PATH`. Use only invented data during development.

## Check a change

```sh
uv run ruff check tidetape tests scripts
uv run ruff format --check tidetape tests scripts
uv run python -m pytest -q
npm run check
npm run build
npx playwright install chromium webkit firefox --only-shell
npm test -- --browser=chromium --browser=webkit --browser=firefox
uv build --wheel
```

The Playwright harness creates a private temporary home, loads fictional data and rejects unexpected web requests. The browser suite exercises both languages, keyboard navigation, mobile layouts, the eight image exports, offline HTML, untrusted text rendering, file transfer and accessibility checks. `npm run showcase` writes sample screenshots and books to `dist/showcase`. Use these generated samples for documentation.

## Add a source

1. Match a specific format in `tidetape/readers`. Return `Thread` objects and use `Thread.add` for visible user and assistant text. Preserve durable IDs. Leave unsupported dates and measurements blank.
2. Avoid raw tool arguments, reasoning, authentication data and binary attachments. Do not add network access. Databases must be opened read-only. Use a narrow discovery path for native logs.
3. Update labels, the import selector when relevant, and the [format guide](docs/formats.md). Describe exact coverage. A generic label alone does not establish native support.
4. Add regression tests for normal messages, repeated events, missing fields, partial inputs and hidden content. Check folder discovery against an isolated temporary directory. If local parsing changes, update the relevant input version to trigger a rescan.
5. Run checks, then inspect the staged diff for private material.

## Distribution

`npm run build` bundles UI code, fonts, artwork references and license notices. Run it before `uv build --wheel`. To build a standalone executable in an isolated environment with Python 3.14, install `pyinstaller==6.22.3` and run `python scripts/standalone.py`. The script compares the embedded files with the built UI and runs the demo before packaging. Keep the Python and PyInstaller license files in the build environment. The ZIP includes both, along with the web and native library notices. Manual runs of the Checks workflow produce platform artifacts after the archive and browser jobs pass. Publishing a release is a separate step.
