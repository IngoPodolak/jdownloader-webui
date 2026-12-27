// Übernimmt das Design der Webseite: Wahl dort (über relay.js), sonst die zentrale Wahl aus Home Assistant
const useLook = (l) => { if (!l) return; for (const k of ['theme', 'dashboard']) if (typeof l[k] === 'string') remember(k, l[k]); applyTheme(); keepColors(); };
// Farben für das Captcha-Fenster auf der Anbieterseite merken, dort gibt es design.css nicht
const keepColors = () => { const c = getComputedStyle(document.documentElement), v = (...n) => n.map((k) => c.getPropertyValue(k).trim()).find(Boolean) || ''; chrome.storage.local.set({ farben: { bg: v('--L-bg', '--bg'), tx: v('--tx'), ac: v('--ac'), on: v('--on') } }); };
chrome.storage.local.get('look').then(({ look }) => useLook(look || {}));
chrome.storage.onChanged.addListener((c) => { if (c.look) useLook(c.look.newValue); });
// Erst nach einer geglückten Anfrage aufrufen, damit ein falscher Code nicht doppelt zählt
let looked = false;
async function freshLook() {
  if (looked || theme() !== 'dashboard') return;
  looked = true;
  const r = await chrome.runtime.sendMessage({ type: 'api', path: '/api/design' }).catch(() => null);
  if (r?.ok) { remember('dashboard', JSON.stringify(r.j.design || null)); applyTheme(); keepColors(); }
}
