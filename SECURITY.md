# Security Policy

## Supported version

The current stable release is Open Download Manager 1.0.x.

## Reporting security issues

Do not publish credentials, browser cookies, authorization headers, private
download URLs, or other sensitive data in public issue reports.

A security report should include:

- affected ODM version
- reproduction steps
- expected behavior
- observed behavior
- sanitized logs if relevant

## Security design principles

ODM:

- validates HTTPS certificates by default
- does not intentionally disable TLS verification
- keeps browser cookies session-scoped where possible
- avoids persisting HTTP Basic/proxy passwords in SQLite
- redacts sensitive request headers in diagnostic contexts
- does not implement DRM or access-control bypass
