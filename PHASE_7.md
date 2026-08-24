# Phase 7 — Advanced Browser Capture

Phase 7 extends browser integration with interception rules and downloadable-resource discovery.

Implemented:
- `/decision` browser interception API
- file-type interception rules
- excluded domains and minimum size
- per-site Intercept / Ignore overrides
- direct video/audio discovery
- HLS `.m3u8` and DASH `.mpd` manifest discovery
- DOM/resource scanning in Chrome/Edge and Firefox development builds
- persistent browser resource database
- Capture GUI with search/type filters and multi-download

Limitation: manifests are discovered but Phase 7 does not decrypt DRM or assemble adaptive media tracks.
