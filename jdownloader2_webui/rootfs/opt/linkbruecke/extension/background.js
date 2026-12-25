const MENUS = [
  ['link', 'Mit JDownloader herunterladen', ['link']],
  ['media', 'Bild/Video mit JDownloader herunterladen', ['image', 'video', 'audio']],
  ['selection', 'Markierte Links mit JDownloader herunterladen', ['selection']],
  ['page', 'Diese Seite an JDownloader senden', ['page']],
];
chrome.runtime.onInstalled.addListener(() => chrome.contextMenus.removeAll(() => {
  for (const [id, title, contexts] of MENUS) chrome.contextMenus.create({ id, title, contexts });
}));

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
    const { beweis } = await r.json();
    const enc = new TextEncoder();
    const key = await crypto.subtle.importKey('raw', enc.encode(code), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
    const mac = new Uint8Array(await crypto.subtle.sign('HMAC', key, enc.encode('ping:' + n)));
    return beweis === [...mac].map((b) => b.toString(16).padStart(2, '0')).join('');
  } catch { return false; }
}

async function api(path, body) {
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
  if (!r.ok) throw new Error(j.meldung || 'Fehler ' + r.status);
  if (!j.meldung) throw new Error('Unerwartete Antwort von ' + base);
  return path === '/api/status' ? j.meldung + (local ? ' (Heimnetz)' : ' (unterwegs)') : j.meldung;
}
const report = (p) => p.then((m) => notify(m), (e) => notify(e.message, false));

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
  if (!host || !data || typeof data !== 'object' || !(data.crypted || data.urls)) return;
  const item = { data, source: sender.tab?.url || sender.url, host };
  const { allowed = [] } = await chrome.storage.local.get('allowed');
  if (allowed.includes(host)) return report(sendCnl(item));
  await locked(async () => {
    const { pending = {} } = await chrome.storage.session.get('pending');
    // Eine offene Nachfrage je Seite, höchstens fünf insgesamt
    if (Object.values(pending).some((p) => p.host === host) || Object.keys(pending).length >= 5) return;
    const id = crypto.randomUUID();
    const win = await chrome.windows.create({ url: 'confirm.html?id=' + id, type: 'popup', width: 440, height: 300 });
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

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg.type === 'cnl') { handleCnl(msg.data, sender); return; }
  // Alles Weitere nur von den eigenen Seiten der Erweiterung
  if (!sender.url?.startsWith(chrome.runtime.getURL(''))) return;
  if (msg.type === 'test') {
    api('/api/status').then((m) => reply({ ok: true, m }), (e) => reply({ ok: false, m: e.message }));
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
