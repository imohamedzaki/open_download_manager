# Changelog

## 1.0.0 — 2026-08-23

First stable Open Download Manager release.

### Download engine
- segmented HTTP downloads
- adaptive work scheduling
- up to 32 concurrent connections
- robust resume
- ETag / Last-Modified validation
- retries and Retry-After handling
- HTTP Basic authentication
- HTTP/HTTPS/SOCKS proxy support
- checksums
- disk safety
- filename collision handling

### Desktop application
- PySide6 IDM-style interface
- queue manager
- scheduler
- categories
- progress and connection graphs
- system tray
- notifications
- speed limiting
- download properties

### Browser integration
- Chrome / Edge extension
- Firefox development extension
- download interception
- capture rules
- page resource discovery
- media/manifest discovery

### Media
- non-protected HLS analysis/download
- non-protected DASH analysis/download
- quality/track selection
- optional FFmpeg assembly

### Tools
- Grabber Projects
- Batch Downloads
- URL import/export

### Distribution
- Windows EXE build
- portable package
- Inno Setup installer
- LocalAppData runtime layout
- startup integration
- rotating logs
- crash reports
- diagnostics
