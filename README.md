# Shinnigammi-vocab
Single-file vocabulary page (GitHub Pages serves index.html).
Source of truth: src/ (app.js readable bundle, words.json data, style.css, tpl_*.txt). Build: `python3 tools/build.py vNN` writes index.html and version.json. Smoke test: `node tools/smoke.js <url>` (puppeteer-core). inbox/ and words-inbox.json are data files read/written at runtime.

The startup version check reads only version.json. If it reports a generation newer than the loaded HTML, Settings shows a note; the app never reloads automatically.

For a release build, pass `--release-base-html` and `--release-base-manifest` pointing at fresh, verified live copies. The builder rejects a missing or mismatched pair and requires a new generation above both the local and live pair, before writing any files. On first migration only, when the verified live HTML has no generation and no manifest is served, pass its reviewed SHA-256 as `--legacy-base-sha256` instead. Publish the two generated files from the same build. To roll back deliberately, rebuild the older content with the version-check code and a higher generation; do not republish an older pair.
