importScripts('widget.js');
const MENUS = [
  ['link', 'Mit JDownloader herunterladen', ['link']],
  ['media', 'Bild/Video mit JDownloader herunterladen', ['image', 'video', 'audio']],
  ['selection', 'Markierte Links mit JDownloader herunterladen', ['selection']],
  ['page', 'Diese Seite an JDownloader senden', ['page']],
];
chrome.runtime.onInstalled.addListener(() => chrome.contextMenus.removeAll(() => {
  for (const [id, title, contexts] of MENUS) chrome.contextMenus.create({ id, title, contexts });
}));
// Nach Installation oder „Neu laden“ auch schon offene Seiten versorgen, sonst geht Click'n'Load dort bis zum Neuladen nicht
chrome.runtime.onInstalled.addListener(async () => {
  for (const t of await chrome.tabs.query({ url: ['http://*/*', 'https://*/*'] })) {
    const target = { tabId: t.id, allFrames: true };
    chrome.scripting.executeScript({ target, files: ['relay.js'], injectImmediately: true })
      .then(() => chrome.scripting.executeScript({ target, files: ['hook.js'], world: 'MAIN', injectImmediately: true })).catch(() => {});
  }
});
// Protokoll für Click'n'Load: Seite, Weg und Ergebnis, nie die Links. Nur bis zum Schließen des Browsers.
const trace = (host, text) => locked(async () => {
  const { spur = [] } = await chrome.storage.session.get('spur');
  await chrome.storage.session.set({ spur: [new Date().toLocaleTimeString('de-DE') + ' ' + host + ': ' + text, ...spur].slice(0, 12) });
});
const hostOf = (sender) => { try { return new URL(sender.origin || sender.url).hostname; } catch { return '?'; } };

const notify = (message, ok = true) => {
  chrome.action.setBadgeBackgroundColor({ color: ok ? '#2e7d32' : '#c62828' });
  chrome.action.setBadgeText({ text: ok ? '✓' : '!' });
  setTimeout(() => chrome.action.setBadgeText({ text: '' }), 4000);
  chrome.notifications.create({ type: 'basic', iconUrl: 'icon128.png', title: 'JDownloader', message });
};

// Zuhause-Adresse nur nutzen, wenn dort wirklich die eigene Brücke antwortet.
// Der Code selbst wird dafür nicht verschickt (fremde Netze könnten denselben Namen haben).
async function isOwnBridge(url, code) {
  try {
    const n = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, '0')).join('');
    const r = await fetch(url + '/api/ping?n=' + n, { signal: AbortSignal.timeout(2500) });
    const { beweis, beweise } = await r.json();
    const enc = new TextEncoder();
    const key = await crypto.subtle.importKey('raw', enc.encode(code), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
    const mac = new Uint8Array(await crypto.subtle.sign('HMAC', key, enc.encode('ping:' + n)));
    return (beweise || [beweis]).includes([...mac].map((b) => b.toString(16).padStart(2, '0')).join(''));
  } catch { return false; }
}

async function request(path, body) {
  const { url, away, code: raw } = await chrome.storage.local.get(['url', 'away', 'code']);
  const code = (raw || '').trim().toLowerCase();
  if (!(url || away) || !code) throw new Error('Bitte zuerst über das Symbol Adresse und Kopplungscode eintragen.');
  // Ohne Adresse für unterwegs direkt senden, damit ein falscher Code klar gemeldet wird
  const local = url && (!away || await isOwnBridge(url, code));
  const base = local ? url : away;
  let r;
  try {
    r = await fetch(base + path, {
      method: body ? 'POST' : 'GET',
      headers: { 'X-Kopplungscode': code, ...(body && { 'Content-Type': 'application/json' }) },
      body: body && JSON.stringify(body), signal: AbortSignal.timeout(25000),
    });
  } catch { throw new Error('Keine Verbindung zu ' + base); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(j.meldung || 'Fehler ' + r.status), { status: r.status });
  if (!j.meldung && !j.ok) throw new Error('Unerwartete Antwort von ' + base);
  if (path === '/api/status') j.meldung += local ? ' (Heimnetz)' : ' (unterwegs)';
  return { ...j, base };
}
const api = async (path, body) => (await request(path, body)).meldung;
const report = (p) => p.then((m) => { notify(m); trace('JDownloader', m); }, (e) => { notify(e.message, false); trace('JDownloader', e.message); });

function selectedLinks() {
  const s = getSelection();
  if (!s || s.isCollapsed) return [];
  const found = [...document.links].filter((a) => s.containsNode(a, true)).map((a) => a.href);
  return found.concat(s.toString().match(/(?:https?|ftp):\/\/[^\s"'<>]+|magnet:\?[^\s"'<>]+/gi) || []);
}

chrome.contextMenus.onClicked.addListener((info, tab) => report((async () => {
  let urls = [];
  if (info.menuItemId === 'link') urls = [info.linkUrl];
  if (info.menuItemId === 'media') urls = [info.srcUrl];
  if (info.menuItemId === 'page') urls = [info.pageUrl];
  if (info.menuItemId === 'selection') {
    const [r] = await chrome.scripting.executeScript({ target: { tabId: tab.id, frameIds: [info.frameId || 0] }, func: selectedLinks });
    urls = r?.result || [];
  }
  return api('/api/add', { urls, source: info.pageUrl || tab?.url || '' });
})()));

const sendCnl = ({ data, source }) => {
  const payload = { ...data, source };
  return data.crypted ? api('/api/cnl', payload) : api('/api/add', payload);
};

// Zugriffe auf die Warteliste nacheinander ausführen
let queue = Promise.resolve();
const locked = (fn) => (queue = queue.then(fn, fn));

async function handleCnl(data, sender) {
  let host;
  try { host = new URL(sender.origin).hostname; } catch { return; }
  if (!host || !data || typeof data !== 'object' || !(data.crypted || data.urls)) { trace(host || '?', 'Übergabe ohne Links'); return; }
  const item = { data, source: sender.tab?.url || sender.url, host };
  const { allowed = [] } = await chrome.storage.local.get('allowed');
  if (allowed.includes(host)) return report(sendCnl(item));
  await locked(async () => {
    const { pending = {} } = await chrome.storage.session.get('pending');
    // Eine offene Nachfrage je Seite, höchstens fünf insgesamt
    if (Object.values(pending).some((p) => p.host === host) || Object.keys(pending).length >= 5) return;
    const id = crypto.randomUUID();
    const win = await chrome.windows.create({ url: 'confirm.html?id=' + id, type: 'popup', width: 440, height: 390 });
    pending[id] = { ...item, win: win.id };
    await chrome.storage.session.set({ pending });
  });
}

const removePending = (test) => locked(async () => {
  const { pending = {} } = await chrome.storage.session.get('pending');
  const hit = Object.keys(pending).find((id) => test(id, pending[id]));
  if (!hit) return null;
  const item = pending[hit];
  delete pending[hit];
  await chrome.storage.session.set({ pending });
  return item;
});
chrome.windows.onRemoved.addListener((win) => { removePending((_, p) => p.win === win); });

// --- Captchas: JDownloader regelmäßig fragen und ein Fenster zum Lösen öffnen ---
const watch = () => chrome.alarms.get('captcha').then((a) => a || chrome.alarms.create('captcha', { periodInMinutes: 0.5 }));
chrome.runtime.onInstalled.addListener(watch); chrome.runtime.onStartup.addListener(watch); watch();
chrome.alarms.onAlarm.addListener((a) => { if (a.name === 'captcha') locked(checkCaptchas); });
const origins = async () => { const s = await chrome.storage.local.get(['url', 'away']); return [s.url, s.away].filter(Boolean); };

async function checkCaptchas() {
  const { code, captchas = true } = await chrome.storage.local.get(['code', 'captchas']);
  const { halt, seen = [] } = await chrome.storage.session.get(['halt', 'seen']);
  if (!code || !captchas || halt) return;
  let open;
  try { open = (await request('/api/captcha')).captchas || []; } catch (e) {
    if (e.status === 401 || e.status === 429) await chrome.storage.session.set({ halt: true }); // erst nach neuem Speichern weiter
    return;
  }
  await chrome.action.setBadgeBackgroundColor({ color: '#d97a12' });
  await chrome.action.setBadgeText({ text: open.length ? String(open.length) : '' });
  const ids = open.map((c) => c.id), fresh = ids.filter((id) => !seen.includes(id));
  if (!fresh.length) return chrome.storage.session.set({ seen: ids });
  const own = await origins(), tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  // Die Webseite zeigt es schon selbst, die JDownloader-Oberfläche unter /jd/ nicht. Ohne Merken: Wird es dort
  // nicht beantwortet und die Seite verlassen, kommt das Fenster beim nächsten Mal.
  if (tabs.some((t) => own.some((o) => t.url?.startsWith(o + '/') && !t.url.startsWith(o + '/jd')))) return;
  await chrome.storage.session.set({ seen: ids });
  await openCaptchaWindow();
}
async function openCaptchaWindow() {
  const [tab] = await chrome.tabs.query({ url: chrome.runtime.getURL('captcha.html') });
  if (tab) return chrome.windows.update(tab.windowId, { focused: true });
  return chrome.windows.create({ url: 'captcha.html', type: 'popup', width: 460, height: 600 });
}
async function openWidget(c) {
  const w = c?.widget; let page;
  try { page = new URL(/^https?:\/\//i.test(w.seite) ? w.seite : 'https://' + w.seite); } catch { throw new Error('Die Seite des Anbieters ist unbekannt.'); }
  if (!page.hostname.includes('.')) throw new Error('Die Seite des Anbieters ist unbekannt.');
  // robots.txt: leere Textseite unter derselben Adresse, ohne Werbung und Skripte
  const win = await chrome.windows.create({ url: 'https://' + page.hostname + '/robots.txt', type: 'popup', width: 460, height: 680 });
  const { widgets = {} } = await chrome.storage.session.get('widgets');
  widgets[win.tabs[0].id] = { id: c.id, host: page.hostname, w: { ...w, art: c.art, farben: (await chrome.storage.local.get('farben')).farben } };
  await chrome.storage.session.set({ widgets });
  const t = await chrome.tabs.get(win.tabs[0].id); if (t.status === 'complete') await inject(t);
}
async function inject(tab) {
  const { widgets = {} } = await chrome.storage.session.get('widgets'), x = widgets[tab.id];
  if (!x || x.da) return;
  const bare = (h) => h.replace(/^www\./, '');
  let host = ''; try { host = new URL(tab.url).hostname; } catch { /* noch keine Adresse */ }
  if (bare(host) !== bare(x.host)) return;
  // Kurz nach dem Öffnen kann noch die leere Startseite im Fenster sein, dann meldet widgetPage false
  const [res] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, world: 'MAIN', func: widgetPage, args: [{ ...x.w, host: bare(x.host) }] }).catch(() => []);
  if (res?.result) { x.da = true; await chrome.storage.session.set({ widgets }); }
}
chrome.tabs.onUpdated.addListener((id, info, tab) => { if (info.status === 'complete') locked(() => inject(tab)); });
chrome.tabs.onRemoved.addListener((id) => locked(async () => { const { widgets = {} } = await chrome.storage.session.get('widgets'); if (widgets[id]) { delete widgets[id]; await chrome.storage.session.set({ widgets }); } }));
async function gotToken(token, tab) {
  const { widgets = {} } = await chrome.storage.session.get('widgets'), x = widgets[tab?.id];
  if (!x?.da || typeof token !== 'string') return;
  try { notify(await api('/api/captcha', { id: x.id, aktion: 'loesen', antwort: token })); } catch (e) { notify(e.message, false); }
  chrome.tabs.remove(tab.id).catch(() => {});
}

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg.type === 'token') { gotToken(msg.token, sender.tab); return; }
  if (msg.type === 'zeigen') { // Knopf auf der eigenen Webseite
    origins().then(async (o) => { const ok = o.includes(sender.origin); if (ok) await openCaptchaWindow(); reply(ok); }).catch(() => reply(false));
    return true;
  }
  if (msg.type === 'spur') { trace(hostOf(sender), msg.how + ' ' + msg.path); return; }
  if (msg.type === 'cnl') { handleCnl(msg.data, sender); return; }
  // Alles Weitere nur von den eigenen Seiten der Erweiterung
  if (!sender.url?.startsWith(chrome.runtime.getURL(''))) return;
  if (msg.type === 'api') { request(msg.path, msg.body).then((j) => reply({ ok: true, j }), (e) => reply({ ok: false, m: e.message, s: e.status })); return true; }
  if (msg.type === 'fenster') { openCaptchaWindow(); return; }
  if (msg.type === 'base') { origins().then((o) => reply({ base: o.at(-1) })); return true; }
  if (msg.type === 'widget') { locked(() => openWidget(msg.captcha)).then(() => reply({ ok: true }), (e) => reply({ ok: false, m: e.message })); return true; }
  if (msg.type === 'test') {
    chrome.storage.session.remove('halt');
    api('/api/status').then((m) => reply({ ok: true, m }), (e) => reply({ ok: false, m: e.message, s: e.status }));
    return true;
  }
  if (msg.type === 'decide') {
    (async () => {
      const item = await removePending((id) => id === msg.id);
      if (item && msg.allow) {
        if (msg.always) {
          const { allowed = [] } = await chrome.storage.local.get('allowed');
          await chrome.storage.local.set({ allowed: [...new Set([...allowed, item.host])] });
        }
        report(sendCnl(item));
      }
      reply({});
    })();
    return true;
  }
});
