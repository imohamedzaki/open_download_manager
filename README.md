# Open Download Manager 1.0.0

Open Download Manager (ODM) is an open-source Python desktop download manager
with an IDM-inspired workflow and a modern PySide6 user interface.

Phase 13 completes the original development roadmap and marks the first stable
release target: **1.0.0**.

## Download

Windows builds are published on the [Releases page](https://github.com/imohamedzaki/open_download_manager/releases/latest).

- [**OpenDownloadManager-Setup-1.0.0.exe**](https://github.com/imohamedzaki/open_download_manager/releases/latest/download/OpenDownloadManager-Setup-1.0.0.exe) — installer (recommended). Adds Start Menu / desktop shortcuts and an uninstaller.
- [**OpenDownloadManager.exe**](https://github.com/imohamedzaki/open_download_manager/releases/latest/download/OpenDownloadManager.exe) — standalone executable. No installation; run it directly.

Requires Windows 10/11 (x64).

## Major capabilities

### Download engine

- HTTP and HTTPS
- secure certificate verification
- server probing
- HTTP Range downloads
- adaptive multi-connection segmentation
- up to 32 concurrent connections per file
- resume
- pause
- cancel
- retries and backoff
- `Retry-After`
- HTTP 429 handling
- ETag / Last-Modified resume validation
- disk-space safety
- file preallocation
- filename collision handling
- MD5 / SHA-1 / SHA-256 / SHA-512 verification
- HTTP Basic authentication
- HTTP/HTTPS proxies
- SOCKS proxies

### Desktop interface

- modern IDM-inspired layout
- download list
- categories
- queue manager
- scheduler
- system tray
- completion notifications
- speed limiting
- properties
- transfer-speed graph
- connection activity graph
- open file/folder
- redownload
- category-based destinations

### Browser integration

- Chrome / Edge integration
- Firefox development integration
- browser download interception
- context-menu capture
- interception rules
- per-site rules
- direct media discovery
- HLS/DASH manifest discovery
- browser resource capture

### Media engine

For legitimate non-protected media:

- HLS parsing
- HLS variants
- HLS segment downloads
- DASH MPD parsing
- DASH representations
- audio/video track selection
- optional FFmpeg assembly

ODM does not implement DRM bypass or protected-stream decryption.

### Grabber and batch tools

- website crawling
- crawl depth
- same-domain rules
- robots.txt support
- include/exclude filtering
- persistent Grabber Projects
- numbered URL sequences
- batch URL import/export
- deduplication

### Windows distribution

- standalone EXE build
- portable ZIP
- Inno Setup installer
- LocalAppData storage
- portable mode
- Start with Windows
- rotating logs
- crash reports
- diagnostics

## Upgrade from Phase 12

Keep:

```text
.venv\
odm.db
```

Replace the other files with this Phase 13 package.

Then:

```powershell
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
```

Run:

```powershell
odm-release-check
```

Then launch:

```powershell
odm-gui
```

## Test suite

Install pytest:

```powershell
pip install pytest
```

Run:

```powershell
pytest -q
```

Compile all Python files:

```powershell
python -m compileall src tests
```

Run the local engine stress harness:

```powershell
python tools\stress_suite.py --size-mb 32 --connections 16
```

Run with intermittent server failures:

```powershell
python tools\stress_suite.py --size-mb 32 --connections 16 --fail-every 9
```

## Build Windows executable

```powershell
.\build\windows\build_exe.ps1
```

## Build portable distribution

```powershell
.\build\windows\build_portable.ps1
```

## Build installer

After installing Inno Setup 6:

```powershell
.\build\windows\build_installer.ps1
```

## Release files

See:

- `CHANGELOG.md`
- `SECURITY.md`
- `CONTRIBUTING.md`
- `RELEASE_CHECKLIST.md`
- `PHASE_13.md`

## License

MIT.
