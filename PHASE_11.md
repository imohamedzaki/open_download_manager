# Phase 11 — Grabber Projects & Batch Downloads

Phase 11 activates the website-grabber and high-volume URL workflows planned in
the original ODM roadmap.

## Website Grabber Projects

- persistent Grabber projects in SQLite
- HTTP/HTTPS site crawling
- maximum crawl depth
- maximum page count
- same-domain restriction
- robots.txt support enabled by default
- include/exclude URL patterns
- resource-extension filters
- downloadable resource discovery from links and page assets
- direct media / manifest discovery by extension
- background GUI scanning
- scan cancellation
- resource list with type/source/status
- queue selected resources into the normal ODM engine
- export discovered URLs to `.txt`
- project deletion / rescan

The grabber does not submit forms or automatically authenticate into private
websites. It is intentionally bounded and defaults to respecting robots.txt.

## Batch Downloads

- numbered URL generation
- `{num}` templates
- `{num:03d}` Python-style numeric formatting
- `###` shorthand numbering
- ascending or descending ranges
- configurable step
- maximum 10,000 generated URLs per GUI batch
- paste URL lists
- import URLs from text files
- URL normalization and deduplication
- export URL lists
- background queue creation
- paused or immediate-start batches

## CLI

```powershell
odm-grabber crawl "https://example.com/" --depth 2 --pages 100 --export resources.txt
odm-grabber list
odm-grabber resources PROJECT_ID

odm-batch generate "https://example.com/file{num:03d}.zip" --start 1 --end 100 --export files.txt
odm-batch queue files.txt -o downloads -c 8
```
