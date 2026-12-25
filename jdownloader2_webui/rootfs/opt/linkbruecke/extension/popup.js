const $ = (i) => document.getElementById(i);
const sites = (a = []) => {
  $('sites').textContent = a.length ? "Click'n'Load immer erlaubt für: " + a.join(', ') : '';
  $('reset').hidden = !a.length;
};
chrome.storage.local.get(['url', 'code', 'allowed']).then((s) => {
  $('url').value = s.url || 'http://homeassistant.local:9667';
  $('code').value = s.code || '';
  sites(s.allowed);
});
$('save').onclick = async () => {
  let url;
  try {
    const raw = $('url').value.trim();
    url = new URL(/^https?:\/\//i.test(raw) ? raw : 'http://' + raw).origin;
  } catch { $('msg').textContent = 'Die Adresse ist ungültig.'; return; }
  $('url').value = url;
  await chrome.storage.local.set({ url, code: $('code').value.trim() });
  $('msg').textContent = 'Teste …';
  $('msg').textContent = (await chrome.runtime.sendMessage({ type: 'test' })).m;
};
$('reset').onclick = async () => { await chrome.storage.local.remove('allowed'); sites(); };
