const $ = (i) => document.getElementById(i);
const sites = (a = []) => {
  $('sites').textContent = a.length ? "Click'n'Load immer erlaubt für: " + a.join(', ') : '';
  $('reset').hidden = !a.length;
};
chrome.storage.local.get(['url', 'away', 'code', 'allowed', 'captchas']).then((s) => {
  $('url').value = s.url ?? 'http://homeassistant.local:9667';
  $('away').value = s.away || '';
  $('code').value = s.code || '';
  $('caps').checked = s.captchas !== false;
  sites(s.allowed);
});
const origin = (raw, scheme) => {
  raw = raw.trim();
  return raw ? new URL(/^https?:\/\//i.test(raw) ? raw : scheme + raw).origin : '';
};
$('save').onclick = async () => {
  let url, away;
  try {
    url = origin($('url').value, 'http://');
    away = origin($('away').value, 'https://');
  } catch { $('msg').textContent = 'Eine Adresse ist ungültig.'; return; }
  if (away && !away.startsWith('https://')) { $('msg').textContent = 'Unterwegs bitte nur mit https://, sonst geht der Code unverschlüsselt durchs Netz.'; return; }
  $('url').value = url;
  $('away').value = away;
  await chrome.storage.local.set({ url, away, code: $('code').value.trim() });
  $('msg').textContent = 'Teste …';
  $('msg').textContent = (await chrome.runtime.sendMessage({ type: 'test' })).m;
};
$('caps').onchange = () => chrome.storage.local.set({ captchas: $('caps').checked });
$('reset').onclick = async () => { await chrome.storage.local.remove('allowed'); sites(); };
