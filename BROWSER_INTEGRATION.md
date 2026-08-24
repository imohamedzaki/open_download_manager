# Open Download Manager Browser Integration — Phase 6

## Architecture

```text
Chrome / Edge / Firefox
        │
        │ URL + filename + referrer + optional current-session cookies
        ▼
127.0.0.1:17654
ODM Browser Bridge
        │
        ▼
DownloadManager
        │
        ▼
Segmented Downloader
```

The browser extension never exposes a network listener. The ODM application owns a local-only HTTP bridge bound to `127.0.0.1`.

Normal websites are rejected by the capture endpoint. `/capture` accepts browser-extension origins only and requires the `X-ODM-Client` header.

## Chrome / Edge

1. Run `odm-gui`.
2. Open `chrome://extensions` or `edge://extensions`.
3. Enable Developer mode.
4. Click **Load unpacked**.
5. Choose `browser-extension/chromium`.

## Firefox

1. Run `odm-gui`.
2. Open `about:debugging#/runtime/this-firefox`.
3. Click **Load Temporary Add-on**.
4. Choose `browser-extension/firefox/manifest.json`.

## Interception behavior

The extension first asks the local ODM bridge whether the URL matches the capture rules. The browser download is cancelled only after the bridge accepts it, then ODM opens **Confirm Browser Download**. No ODM task is created until the user reviews the URL, filename, destination, and presses OK.

Repeat protection is enabled by default. ODM coalesces duplicate confirmation prompts and blocks the fourth matching request within 30 seconds for five minutes. The limit, detection window, block duration, and the protection itself are configurable under **Settings → Desktop & Integration**. If ODM is unavailable or integration is disabled, the browser keeps downloading normally.

## Cookies and credentials

The extension can pass cookies needed to download session-protected files. Phase 6 deliberately does **not** persist Cookie or Authorization headers into `odm.db` in plaintext. They are held only in memory for the current ODM process.

This means a protected browser-captured download may require recapturing from the browser after a full ODM restart if its server requires session cookies to resume.
