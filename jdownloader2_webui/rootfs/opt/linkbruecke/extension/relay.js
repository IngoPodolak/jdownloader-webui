window.addEventListener('message', (e) => {
  if (e.source !== window || !e.data || !chrome.runtime?.id) return; // ohne id: Erweiterung wurde neu geladen, die neue übernimmt
  const kind = e.data.__jdLinkBruecke;
  if (kind === 2) chrome.runtime.sendMessage({ type: 'token', token: e.data.token }).catch(() => {});
  if (kind === 3) chrome.runtime.sendMessage({ type: 'zeigen' }).then((ok) => { if (ok) window.postMessage({ __jdLinkBruecke: 4 }, location.origin); }, () => {});
  if (kind === 5) { chrome.runtime.sendMessage({ type: 'spur', how: String(e.data.how).slice(0, 12), path: String(e.data.path).slice(0, 40) }).catch(() => {}); return; }
  if (kind !== 1) return;
  chrome.runtime.sendMessage({ type: 'cnl', data: e.data.data }).catch(() => {});
});
// Auf der eigenen Webseite: deren Design für die Fenster der Erweiterung merken
if (window === top) chrome.storage.local.get(['url', 'away']).then(({ url, away }) => {
  if (![url, away].includes(location.origin)) return;
  const read = () => { try { const s = localStorage; if (chrome.runtime?.id) chrome.storage.local.set({ look: { theme: s.getItem('theme') || '', dashboard: s.getItem('dashboard') || '' } }); } catch { /* Speicher gesperrt */ } };
  read(); new MutationObserver(read).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'data-nine', 'style'] });
}).catch(() => {});
