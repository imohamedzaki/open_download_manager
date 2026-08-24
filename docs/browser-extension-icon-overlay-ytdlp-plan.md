# Browser Extension: Icon-Only Branding, YouTube Overlay Picker, yt-dlp Integration

## Context

The ODM browser extension (Chromium + Firefox, `browser-extension/`) currently:
- Ships **broken icons**: all 8 icon PNGs (both browsers × 4 sizes) are byte-identical copies of a single 1536×1024, non-square image — not actually resized per slot. The user wants the toolbar/extension icon to be the logo mark only (no wordmark), which also requires fixing this underlying sizing bug.
- Has **no in-page download UI**. Downloads are captured passively (browser download interception + context menu + a popup). For a YouTube-style experience, the user wants a floating download button injected top-right on video pages (e.g. YouTube) that opens a format/quality picker (Video/Audio, resolution 360p/480p/720p/etc.).
- Has **no YouTube-specific extraction**. The existing `MediaEngine` (`src/odm/media/engine.py`) only parses raw HLS `.m3u8` / DASH `.mpd` manifest URLs — it cannot resolve a YouTube watch-page URL into downloadable formats (that requires YouTube's player-response parsing, cipher/n-sig handling — exactly what `yt-dlp` solves and maintains). This is a completely greenfield integration (zero existing yt-dlp/youtube-dl references anywhere in the repo).
- Has some general debt worth fixing while in this code: Firefox manifest's icon block is buggy (single `default_icon` string, mislabeled 96px key), the two prebuilt `.zip` extension packages have no build script (manual drift risk), and docs still say "Phase 7" internally.

A real source logo mark already exists at `assets/logo/odm_logo_only.png` (613×489, transparent background, icon-only — confirmed by reading the file directly). This will be the source for regenerated icon assets. yt-dlp will be added as a Python library dependency (`pyproject.toml`), called via its in-process API, following the user's explicit preference — this avoids managing an external binary and lets us hook progress and extract format lists directly as Python objects.

## Part 1 — Icon-only branding

1. **Generate a proper square icon set** from `assets/logo/odm_logo_only.png`:
   - Since the source has transparent padding on the left (from the "speed lines"), crop to the visual bounding box of the mark, pad to a square canvas (transparent), then export true `16×16`, `32×32`, `48×48`, `96×96`, `128×128` PNGs.
   - Use Pillow via a one-off script in the scratchpad (add `Pillow` as a dev-only step — not a runtime dependency; run via `pip install pillow` in a temp venv or a system Python if available, since `.venv` currently lacks PIL). Write outputs to `browser-extension/chromium/icons/` and `browser-extension/firefox/icons/` (same files, both browsers share identical PNGs today and should keep doing so).
2. **Fix `browser-extension/firefox/manifest.json`**: change `browser_action.default_icon` from a single string to a proper size-keyed object (`16/32/48/128`), and fix the `icons` map's `96` entry to point at a real 96px asset (or drop the key if unused) — mirroring Chromium's `icons`/`action.default_icon` structure.
3. Update `popup.html` (`<img src="icons/icon48.png">`) — no change needed structurally, just confirm the regenerated icon48 looks correct at that size, in both `chromium/popup.html` and `firefox/popup.html`.
4. **Regenerate the two committed zips** (`browser-extension/odm_chromium_edge_extension.zip`, `odm_firefox_extension.zip`) from the updated folders so they don't drift from the loose source (there is currently no build script producing them — I'll add a small `tools/package_browser_extensions.ps1` that zips each folder, and run it once to refresh the committed archives).

## Part 2 — YouTube-style overlay download button + format/quality picker

Scope: build this as a **new content-script UI module**, isolated via **Shadow DOM** (no prior art exists in the repo for injected UI — confirmed by search), styled to match the existing brand palette from `popup.css` (`#1976d2` primary blue, `#243447` text, `#f8fafc`/white surfaces, 7px radius).

1. **New file `overlay.js`** (added to both `chromium/` and `firefox/`, referenced in both manifests' `content_scripts.js` array alongside the existing `content_script.js`):
   - Detects a "media page" heuristically: presence of a `<video>` element with a real source, or a recognized site pattern (start with YouTube `watch?v=` URLs specifically, since that's the named case; keep the detector generic enough to also fire for direct `<video>` tags on other sites where a download makes sense).
   - Injects a small floating circular button, top-right of the player (or top-right of viewport as fallback), inside a `attachShadow({mode:'closed'})` root so host-page CSS can't clash with it.
   - On click, opens a small popover/panel (also inside the shadow root) listing available formats: **Video** (with resolution options such as 360p/480p/720p/1080p.. as returned by the backend) and **Audio only**. This panel initially shows a loading state, then calls a new bridge endpoint (see Part 3) to fetch the real format list for the current page URL, and renders it.
   - Selecting a row posts a capture request to the existing local bridge (reusing the same `xfetch`/messaging pattern already in `service_worker.js`/`background.js`), passing the page URL + the chosen format identifier, then shows a brief inline "Sent to ODM" confirmation and closes the panel.
   - Button visibility/behavior gated behind a new popup setting (e.g. "Show download button on video pages", default on) stored via the existing `chrome.storage.local` config object, consistent with current settings (`enabled`, `interceptDownloads`, etc.).
2. **Manifest updates**: add `overlay.js` (and its own small injected CSS-in-JS, no separate `.css` file needed since it's shadow-scoped) to the `content_scripts` block in both `chromium/manifest.json` and `firefox/manifest.json`. No new permissions required (still same-origin content script + existing `host_permissions`/`<all_urls>`).
3. **Background script wiring** (`service_worker.js` and `background.js`): add a new message type `probe-formats` that calls a new bridge endpoint `/probe` (Part 3) with the page URL, and a `download-format` message type that posts the chosen format to `/capture` (extended payload, see Part 3) — following the exact existing pattern of `capture()`/`xfetch()` already in both files.
4. **Popup**: add the new "Show download button on video pages" checkbox to `popup.html`/`popup.js`/`popup.css` in both browser folders (same settings-row pattern as existing checkboxes), wired to the same `chrome.storage.local` config object.

## Part 3 — Backend: yt-dlp integration

1. **Dependency**: add `yt-dlp` to `pyproject.toml` `[project].dependencies`.
2. **New module `src/odm/media/ytdlp.py`**: thin wrapper around `yt_dlp.YoutubeDL`:
   - `probe(url) -> dict`: calls `YoutubeDL({'quiet': True, 'skip_download': True}).extract_info(url, download=False)`, maps the returned `formats` list into the existing `MediaVariant`/`MediaTrack` dataclasses (`src/odm/media/models.py`) — video formats (with `height`, `format_id`, `ext`, `filesize`) become `MediaVariant`s labeled e.g. "720p • mp4"; audio-only formats become `MediaTrack`s. This deliberately reuses the same shapes `MediaDownloadDialog` already renders, so no new GUI selection widget code is needed.
   - `download(url, format_id, destination, output_name, progress_hook) -> Path`: runs `YoutubeDL` with `format`, `outtmpl`, and a `progress_hooks` callback that maps yt-dlp's `downloading`/`finished` status into the same `MediaJob.progress`/`status` fields used by the existing engine, reusing ffmpeg for merging automatically (yt-dlp shells to ffmpeg itself when needed — already soft-detected via `src/odm/media/ffmpeg.py`, no new detection code required).
3. **`src/odm/media/models.py`**: add `MediaFormat.YTDLP = "ytdlp"` — no DB migration needed (`media_jobs.format` is stored as TEXT).
4. **`src/odm/media/engine.py`**: in `analyze()`, when the URL is not a direct HLS/DASH manifest (current failure path), attempt yt-dlp extraction as a fallback via the new `ytdlp.probe()`, returning a `MediaManifest(format=MediaFormat.YTDLP, ...)`. In `download()`, add a branch dispatching `MediaFormat.YTDLP` to `ytdlp.download()`, following the same `job.status`/`progress_callback` conventions as `_download_hls`/`_download_dash`.
5. **Bridge server** (`src/odm/integration/browser_bridge.py`): add two new POST routes, following the exact existing pattern (`_authorized()`, `_payload()`, `_json()`):
   - `POST /probe` — accepts `{url}`, calls a new `probe_handler` (wired in `main_window.py` to `self.media_manager.analyze(url)`... via a thread since `extract_info` is blocking network I/O), returns the mapped format list as JSON (variants + audio tracks with id/label/resolution).
   - Extend `POST /capture` payload handling to accept an optional `format_id` field; when present, `_handle_browser_capture` in `main_window.py` routes to `MediaManager.start(...)` (via `MediaEngine`/yt-dlp path) instead of the plain HTTP `add_download` path — this is the one branch point connecting the previously fully-decoupled regular-download and media-download subsystems, scoped narrowly to only trigger when the extension explicitly sends a `format_id` (i.e., only from the new overlay picker), so existing browser-capture behavior for ordinary files is untouched.
6. **`main_window.py`**: add `_browser_probe(payload)` (calls `self.manager.media_manager... ` — actually route through a `MediaManager` instance held on `MainWindow`, mirroring how `MediaDownloadDialog` constructs its own `MediaManager(database)`; for reuse, promote a single `self.media_manager = MediaManager(self.manager.database)` on `MainWindow.__init__` and use it both here and to back `open_media_downloader()`), and extend `_handle_browser_capture` to branch on `payload.get('format_id')`.

## Part 4 — JDownloader research (informing the above, not a separate deliverable)

Before/alongside implementation, review JDownloader's publicly documented approach (its plugin-based site-extractor model, and its handling of adaptive-stream sites, container/quality selection, and download resuming) to sanity-check the design above — specifically to confirm the "probe formats → let user pick → download selected format" flow and the "separate audio/video merge via ffmpeg" pattern (already used for DASH in this repo) match how a mature multi-site downloader structures the same problem. This is desk research folded into Part 2/3's design, not new code — findings will only adjust specifics (e.g., format-list grouping/labeling conventions in the overlay picker) if they reveal a materially better UX than the plan above.

## Files touched (representative)

- `assets/logo/odm_logo_only.png` (read-only source)
- `browser-extension/chromium/icons/*.png`, `browser-extension/firefox/icons/*.png` (regenerated)
- `browser-extension/chromium/manifest.json`, `browser-extension/firefox/manifest.json`
- `browser-extension/chromium/overlay.js` (new), `browser-extension/firefox/overlay.js` (new)
- `browser-extension/chromium/service_worker.js`, `browser-extension/firefox/background.js`
- `browser-extension/chromium/popup.html/js/css`, `browser-extension/firefox/popup.html/js/css`
- `browser-extension/odm_chromium_edge_extension.zip`, `odm_firefox_extension.zip` (repackaged)
- `tools/package_browser_extensions.ps1` (new)
- `pyproject.toml` (add `yt-dlp`)
- `src/odm/media/models.py`, `src/odm/media/engine.py`, `src/odm/media/ytdlp.py` (new)
- `src/odm/integration/browser_bridge.py`
- `src/odm/gui/main_window.py`

## Verification

- `pip install -e .` picks up `yt-dlp`; `python -c "from odm.media.ytdlp import probe; print(probe('<a real YouTube URL>'))"` returns a populated format list.
- `odm-media analyze <youtube-url>` (via the existing CLI, once wired) prints VIDEO/AUDIO formats instead of erroring.
- Load the updated unpacked `chromium/` extension folder in `chrome://extensions` (Developer mode → Load unpacked): toolbar icon shows the mark only, correctly sized at each zoom level; open a YouTube video and confirm the floating button appears top-right, opens the format panel, lists resolutions, and a selection creates a queued/running job visible in ODM's Media Downloader dialog and main queue.
- Repeat load-and-check for `firefox/` via `about:debugging#/runtime/this-firefox`.
- Run existing test suite (`php` n/a here — this is the Python project) via `pytest`/`python -m pytest tests/` to confirm no regressions in `browser_bridge`/`media` tests (`tests/test_phase6_bridge.py` and any media tests).
- Manually re-zip and spot-check the two `.zip` packages open/load correctly.
