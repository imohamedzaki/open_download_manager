# Phase 8 — HLS / DASH Media Engine

## Objective

Phase 8 adds a dedicated media pipeline for legitimate, non-protected adaptive
streaming manifests discovered manually or through Phase 7 browser capture.

## Implemented

- HLS `.m3u8` detection
- HLS master-playlist parsing
- HLS quality/variant selection
- HLS media-playlist parsing
- HLS media segment downloading
- `EXT-X-MAP` initialization segment handling
- HLS output assembly
- optional FFmpeg remux from MPEG-TS to MP4
- DASH `.mpd` detection
- static DASH MPD parsing
- DASH Representation quality selection
- DASH separate audio-track selection
- DASH `SegmentTemplate` with `$Number$`
- DASH `SegmentTemplate` with `$Time$` / `SegmentTimeline`
- basic DASH `SegmentList`
- DASH initialization segment handling
- parallel media-segment downloading
- resumable media segment workspace (already-downloaded segment files are reused)
- persistent media jobs in `odm.db`
- Media Downloader PySide6 window
- Media toolbar action
- Browser Capture -> Open Manifest in Media Downloader
- `odm-media` command-line tool
- optional FFmpeg audio/video merge

## Explicitly unsupported

Phase 8 does not bypass or break content protection.

The media engine rejects:

- HLS playlists declaring encryption with `EXT-X-KEY` methods other than `NONE`
- DASH manifests declaring `ContentProtection`
- DRM decryption / license acquisition
- access-control bypass

Live/dynamic DASH is also deferred.
