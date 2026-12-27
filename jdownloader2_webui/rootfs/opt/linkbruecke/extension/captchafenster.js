const $ = (i) => document.getElementById(i);
const ask = async (path, body) => { const r = await chrome.runtime.sendMessage({ type: 'api', path, body }); if (!r?.ok) throw new Error(r?.m || 'Keine Verbindung.'); return r.j; };
let current = null, busy = false;
const skipped = new Set();
async function act(id, body) {
  try { $('msg').textContent = (await ask('/api/captcha', { id, ...body })).meldung; skipped.add(id); current = null; } catch (e) { $('msg').textContent = e.message; return; }
  setTimeout(next, 600);
}
async function next() {
  if (busy) return;
  busy = true;
  try {
    const open = (await ask('/api/captcha')).captchas.filter((c) => !skipped.has(c.id));
    freshLook();
    if (current && !open.some((c) => c.id === current)) current = null;
    if (!open.length) return window.close();
    if (!current) {
      const { captcha } = await ask('/api/captcha?id=' + open[0].id);
      const { base } = await chrome.runtime.sendMessage({ type: 'base' });
      current = captcha.id; document.querySelector('h1').textContent = document.title = captcha.titel || 'Captcha lösen'; $('msg').textContent = open.length > 1 ? 'Danach noch ' + (open.length - 1) : '';
      showCaptcha($('capbox'), captcha, {
        send: (antwort, felder) => act(captcha.id, { aktion: 'loesen', antwort, felder }), skip: () => act(captcha.id, { aktion: 'ueberspringen' }),
        openWidget: async (c) => { const r = await chrome.runtime.sendMessage({ type: 'widget', captcha: c }); if (!r?.ok) $('msg').textContent = r?.m || 'Das Fenster ließ sich nicht öffnen.'; },
        surface: base && base + '/jd/',
      });
    }
  } catch (e) { $('msg').textContent = e.message; } finally { busy = false; }
}
next(); setInterval(next, 3000);
