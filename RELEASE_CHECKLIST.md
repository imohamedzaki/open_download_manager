# Open Download Manager 1.0.0 Release Checklist

## Core
- [ ] Single-stream HTTP download
- [ ] HTTPS certificate validation
- [ ] Range probing
- [ ] Segmented download
- [ ] Adaptive segmentation
- [ ] Pause/resume
- [ ] Cancel
- [ ] Retry / 429 / Retry-After
- [ ] ETag resume validation
- [ ] Last-Modified resume validation
- [ ] Filename collision handling
- [ ] Disk-space safety
- [ ] Checksum verification

## Persistence
- [ ] SQLite migration from previous release
- [ ] Restart recovery
- [ ] Queue recovery
- [ ] Media job recovery
- [ ] Grabber project persistence

## GUI
- [ ] Add URL
- [ ] Pause/resume/cancel
- [ ] Properties
- [ ] Progress graph
- [ ] Connection graph
- [ ] Queue manager
- [ ] Scheduler
- [ ] System tray
- [ ] Category routing

## Browser
- [ ] Chrome extension loads
- [ ] Edge extension loads
- [ ] Firefox development extension loads
- [ ] Browser bridge health
- [ ] Download interception
- [ ] Resource discovery
- [ ] Capture rules

## Media
- [ ] HLS master parsing
- [ ] HLS segment download
- [ ] DASH MPD parsing
- [ ] DASH segment generation
- [ ] DRM-protected stream rejection
- [ ] FFmpeg optional behavior

## Tools
- [ ] Grabber crawl
- [ ] robots.txt
- [ ] Batch URL generation
- [ ] URL import/export

## Packaging
- [ ] Windows EXE
- [ ] Portable ZIP
- [ ] Installer
- [ ] Startup option
- [ ] LocalAppData paths
- [ ] Logs
- [ ] Crash reports
- [ ] Uninstall

## Release
- [ ] README
- [ ] CHANGELOG
- [ ] LICENSE
- [ ] SECURITY
- [ ] CONTRIBUTING
- [ ] GitHub issue templates
- [ ] GitHub Actions
- [ ] Tag `v1.0.0`
