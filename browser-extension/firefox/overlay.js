(() => {
  const D = { enabled: true, showOverlayButton: true };
  const cfg = () => browser.storage.local.get(D);

  const STYLE = `
    :host{all:initial}
    *{box-sizing:border-box}
    .odm-wrap{position:fixed;z-index:2147483647;top:12px;right:12px;
      font:600 13px/1 "Segoe UI",Arial,sans-serif;
      display:flex;flex-direction:column;align-items:flex-end;gap:6px}
    .odm-wrap.hidden{display:none}
    .odm-pill{display:flex;align-items:stretch;background:#e8eef5;color:#1b2a3d;
      border:1px solid #aebdd0;border-radius:5px;box-shadow:0 2px 8px rgba(0,0,0,.35);
      overflow:hidden;cursor:pointer;user-select:none}
    .odm-pill:hover{background:#dbe5f1}
    .odm-pill .odm-main{display:flex;align-items:center;gap:7px;padding:7px 12px}
    .odm-pill .odm-play{width:0;height:0;border-top:6px solid transparent;
      border-bottom:6px solid transparent;border-left:9px solid #1e8a3c;flex:none}
    .odm-pill .odm-label{white-space:nowrap}
    .odm-pill .odm-side{display:flex;align-items:center;justify-content:center;
      width:28px;border-left:1px solid #aebdd0;color:#4a5a6e;flex:none}
    .odm-pill .odm-side:hover{background:#c7d4e4}
    .odm-panel{width:300px;background:#f8fafc;color:#243447;border-radius:8px;
      box-shadow:0 8px 28px rgba(0,0,0,.4);font:13px "Segoe UI",Arial,sans-serif;
      overflow:hidden;border:1px solid #cbd5df}
    .odm-panel.hidden{display:none}
    .odm-head{background:#1976d2;color:#fff;padding:9px 12px;font-weight:600;
      display:flex;align-items:center;justify-content:space-between}
    .odm-head button{background:transparent;border:0;color:#fff;font-size:16px;cursor:pointer;line-height:1}
    .odm-body{max-height:340px;overflow-y:auto;padding:8px}
    .odm-group-title{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:#6d7888;
      margin:8px 4px 4px}
    .odm-row{display:flex;align-items:center;justify-content:space-between;padding:8px 10px;
      border-radius:7px;cursor:pointer;margin:2px 0}
    .odm-row:hover{background:#e7f0fb}
    .odm-row .label{font-weight:600}
    .odm-row .meta{color:#6d7888;font-size:11px}
    .odm-status{padding:10px 12px;color:#6d7888}
    .odm-status.ok{color:#176b48}
    .odm-status.bad{color:#a52b2b}
  `;

  let root = null, wrap = null, pill = null, panel = null, body = null, closeBtn = null;
  let probeToken = 0;
  let networkMedia = null;
  let networkMediaUntil = 0;
  let currentProbeUrl = location.href;

  function ensureUI() {
    if (root) return;
    const host = document.createElement('div');
    host.style.all = 'initial';
    (document.body || document.documentElement).appendChild(host);
    root = host.attachShadow({ mode: 'open' });

    const style = document.createElement('style');
    style.textContent = STYLE;
    root.appendChild(style);

    wrap = document.createElement('div');
    wrap.className = 'odm-wrap hidden';

    pill = document.createElement('div');
    pill.className = 'odm-pill';
    pill.title = 'Download this video with Open Download Manager';

    const main = document.createElement('div');
    main.className = 'odm-main';
    main.innerHTML = '<span class="odm-play"></span><span class="odm-label">Download this video</span>';
    main.addEventListener('click', togglePanel);

    closeBtn = document.createElement('div');
    closeBtn.className = 'odm-side';
    closeBtn.textContent = '×';
    closeBtn.title = 'Hide';
    closeBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      wrap.classList.add('hidden');
      dismissedThisPage = true;
    });

    pill.appendChild(main);
    pill.appendChild(closeBtn);

    panel = document.createElement('div');
    panel.className = 'odm-panel hidden';
    const head = document.createElement('div');
    head.className = 'odm-head';
    head.innerHTML = '<span>Choose a format</span>';
    const panelClose = document.createElement('button');
    panelClose.textContent = '×';
    panelClose.addEventListener('click', () => panel.classList.add('hidden'));
    head.appendChild(panelClose);
    body = document.createElement('div');
    body.className = 'odm-body';
    panel.appendChild(head);
    panel.appendChild(body);

    wrap.appendChild(pill);
    wrap.appendChild(panel);
    root.appendChild(wrap);
  }

  function setStatus(html, cls) {
    body.innerHTML = `<div class="odm-status ${cls || ''}">${html}</div>`;
  }

  function row(label, meta, onClick) {
    const el = document.createElement('div');
    el.className = 'odm-row';
    el.innerHTML = `<span class="label">${label}</span><span class="meta">${meta}</span>`;
    el.addEventListener('click', onClick);
    return el;
  }

  function renderFormats(data) {
    body.innerHTML = '';
    const variants = data?.variants || [];
    const audio = data?.audio_tracks || [];
    if (!variants.length && !audio.length) {
      setStatus('No downloadable formats were found on this page.', 'bad');
      return;
    }
    if (variants.length) {
      const t = document.createElement('div');
      t.className = 'odm-group-title';
      t.textContent = 'Video';
      body.appendChild(t);
      variants.forEach(v => {
        const quality = v.resolution || v.label || 'Video';
        const meta = [v.ext || '', v.filesize_label || ''].filter(Boolean).join(' • ');
        body.appendChild(row(quality, meta, () => selectFormat(v.id, `${quality} video`)));
      });
    }
    if (audio.length) {
      const t = document.createElement('div');
      t.className = 'odm-group-title';
      t.textContent = 'Audio only';
      body.appendChild(t);
      audio.forEach(a => {
        const meta = [a.ext || '', a.filesize_label || ''].filter(Boolean).join(' • ');
        body.appendChild(row(a.label || 'Audio', meta, () => selectFormat(a.id, `${a.label || 'Audio'} audio`)));
      });
    }
  }

  async function selectFormat(formatId, label) {
    setStatus(`Sending "${label}"…`);
    try {
      const r = await browser.runtime.sendMessage({
        type: 'download-format',
        pageUrl: currentProbeUrl,
        pageTitle: document.title || '',
        formatId,
      });
      if (r?.accepted) {
        setStatus(`Sent to ODM • ${label}`, 'ok');
        setTimeout(() => panel.classList.add('hidden'), 1200);
      } else {
        setStatus(r?.error || 'ODM could not accept this download.', 'bad');
      }
    } catch (e) {
      setStatus('ODM could not accept this download.', 'bad');
    }
  }

  async function togglePanel() {
    const willShow = panel.classList.contains('hidden');
    panel.classList.toggle('hidden');
    if (!willShow) return;
    setStatus('Looking for downloadable formats…');
    const token = ++probeToken;
    try {
      let result = null;
      for (const target of probeTargets()) {
        currentProbeUrl = target;
        result = await browser.runtime.sendMessage({ type: 'probe-formats', pageUrl: target });
        if (token !== probeToken) return;
        if (result?.ok) break;
      }
      if (result?.ok) renderFormats(result);
      else setStatus(result?.error || 'Open Download Manager is not reachable.', 'bad');
    } catch (e) {
      if (token !== probeToken) return;
      setStatus('Open Download Manager is not reachable.', 'bad');
    }
  }

  function isYouTubeWatchUrl(href) {
    try {
      const u = new URL(href);
      const host = u.hostname.replace(/^www\.|^m\./, '');
      if (host === 'youtu.be') return u.pathname.length > 1;
      if (host === 'youtube.com') return u.pathname === '/watch' && u.searchParams.has('v');
      return false;
    } catch (_) {
      return false;
    }
  }

  function mediaElements() {
    return [...document.querySelectorAll('video, audio')];
  }

  function visibleMediaElement() {
    return mediaElements().map(element => ({ element, rect: element.getBoundingClientRect() }))
      .filter(item => item.rect.width > 80 && item.rect.height > 30)
      .sort((a, b) => (b.rect.width * b.rect.height) - (a.rect.width * a.rect.height))[0] || null;
  }

  function hasPlayableMedia() {
    if (isYouTubeWatchUrl(location.href)) return true;
    if (Date.now() < networkMediaUntil) return true;
    return mediaElements().some(element => {
      const rect = element.getBoundingClientRect();
      return rect.width > 80 || rect.height > 30 || element.readyState > 0 ||
        Boolean(element.currentSrc || element.src || element.querySelector('source'));
    });
  }

  function probeTargets() {
    const targets = [];
    if (/^https?:\/\//i.test(location.href)) targets.push(location.href);
    const direct = networkMedia?.url || '';
    if (/^https?:\/\//i.test(direct)) {
      targets.push(direct);
    }
    return [...new Set(targets)];
  }

  function positionButton() {
    if (!wrap) return;
    const media = visibleMediaElement();
    if (!media || media.element.tagName === 'AUDIO') {
      wrap.style.top = '12px';
      wrap.style.right = '12px';
      return;
    }
    wrap.style.top = `${Math.max(8, media.rect.top + 8)}px`;
    wrap.style.right = `${Math.max(8, innerWidth - media.rect.right + 8)}px`;
  }

  let lastHref = '';
  let dismissedThisPage = false;

  async function evaluate() {
    try {
      const c = await cfg();
      if (!c.enabled || !c.showOverlayButton) {
        if (wrap) wrap.classList.add('hidden');
        return;
      }
      if (hasPlayableMedia()) {
        ensureUI();
        const hasVideo = Boolean(document.querySelector('video'));
        const isAudio = !hasVideo && (Boolean(document.querySelector('audio')) || networkMedia?.resource_type === 'Audio');
        const label = root.querySelector('.odm-label');
        if (label) label.textContent = isAudio ? 'Download this audio' : 'Download this video';
        positionButton();
        if (!dismissedThisPage) wrap.classList.remove('hidden');
      } else if (wrap) {
        wrap.classList.add('hidden');
        panel.classList.add('hidden');
      }
    } catch (e) {
      // browser.storage can throw if the extension context is invalidated
      // (e.g. after a reload); fail silently rather than spamming the host
      // page's console on every mutation.
      console.debug('[ODM overlay]', e);
    }
  }

  console.debug('[ODM overlay] content script loaded on', location.href);
  evaluate();
  setTimeout(evaluate, 1200);
  setInterval(evaluate, 4000);
  new MutationObserver(() => evaluate()).observe(document.documentElement || document.body, {
    subtree: true, childList: true,
  });
  // YouTube is a single-page app: watch-page navigations don't reload the
  // document, so also re-evaluate whenever the URL itself changes, and
  // reset the per-page dismiss state on navigation.
  setInterval(() => {
    if (location.href !== lastHref) {
      lastHref = location.href;
      dismissedThisPage = false;
      evaluate();
    }
  }, 800);
  window.addEventListener('resize', positionButton, { passive: true });
  window.addEventListener('scroll', positionButton, { passive: true });
  function acceptNetworkMedia(resource) {
    if (!resource) return;
    networkMedia = resource;
    networkMediaUntil = Date.now() + 120000;
    dismissedThisPage = false;
    evaluate();
  }
  browser.runtime.onMessage.addListener(message => {
    if (message?.type === 'network-media-detected') acceptNetworkMedia(message.resource);
  });
  browser.runtime.sendMessage({ type: 'get-network-media' }).then(result => acceptNetworkMedia(result?.resource)).catch(() => {});
  browser.storage.onChanged.addListener(() => evaluate());
})();
