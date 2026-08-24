# Phase 13 — v1.0 Hardening & Release

Phase 13 finalizes the original ODM roadmap.

## Added

- Open Download Manager version 1.0.0
- runtime health checker
- release-check CLI
- recovery audit helpers
- sensitive-header redaction helpers
- credential-redacting URL formatter
- download benchmark helper
- local stress-test harness
- regression tests for release metadata
- regression tests for security redaction
- regression tests for stale-download recovery
- regression tests for runtime health checks
- GitHub Actions test workflow
- MIT LICENSE
- SECURITY.md
- CONTRIBUTING.md
- CHANGELOG.md
- issue templates
- pull-request template
- v1.0 release checklist

## Release command

```powershell
odm-release-check
```

## Engine stress test

```powershell
python tools\stress_suite.py --size-mb 32 --connections 16
```

Test with injected transient HTTP 503 responses:

```powershell
python tools\stress_suite.py --size-mb 32 --connections 16 --fail-every 9
```

## Benchmark

```powershell
python tools\benchmark_download.py "YOUR_DIRECT_URL" -c 8 -n 3
```

## Public release target

```text
Open Download Manager 1.0.0
```
