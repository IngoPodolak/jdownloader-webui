const $ = (i) => document.getElementById(i);
// Status: verbunden, Tempo, laufende Pakete
const num = (v, d = 1) => v.toLocaleString('de-DE', { minimumFractionDigits: d, maximumFractionDigits: d });
const size = (b) => b >= 1e12 ? num(b / 1e12) + ' TB' : b >= 1e9 ? num(b / 1e9) + ' GB' : num(b / 1e6, 0) + ' MB';
const span = (s) => s < 60 ? 'unter 1 Min.' : s < 3600 ? Math.round(s / 60) + ' Min.' : s < 86400 ? Math.floor(s / 3600) + ' Std. ' + Math.round(s % 3600 / 60) + ' Min.' : Math.round(s / 86400) + ' Tage';
const icon = (d) => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); s.setAttribute('viewBox', '0 0 24 24'); p.setAttribute('d', d); s.append(p); return s; };
const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
let wanted = false, stop = false, timer; // wanted: Einstellungen von Hand geöffnet, stop: Code falsch, nicht weiter probieren
const ask = async (path, body) => { const r = await chrome.runtime.sendMessage({ type: 'api', path, body }); if (!r?.ok) throw Object.assign(new Error(r?.m || 'Keine Verbindung.'), { status: r?.s }); return r.j; };
function off(title, text) { $('dot').className = 'er'; $('state').textContent = title; $('where').textContent = text; $('live').hidden = true; $('setup').hidden = false; }
$('gear').onclick = () => { wanted = !wanted; $('setup').hidden = !wanted; if (!wanted && !stop) poll(); };
async function poll() {
  clearTimeout(timer);
  try {
    const s = await ask('/api/uebersicht'), q = await ask('/api/captcha').catch(() => ({ captchas: [] })); // nacheinander: ein falscher Code zählt so nur einmal
    const { url, away } = await chrome.storage.local.get(['url', 'away']), site = away || s.base, paused = s.zustand.includes('PAUSE');
    const running = !paused && !['IDLE', 'STOPPED_STATE', 'STOPPING', ''].includes(s.zustand);
    $('dot').className = 'ok'; $('state').textContent = 'Verbunden'; $('where').textContent = [s.name, s.base === url ? 'Heimnetz' : 'unterwegs', running ? 'lädt' : paused ? 'pausiert' : 'angehalten'].filter(Boolean).join(' · ');
    $('speed').textContent = num(s.tempo / 1e6); $('info').textContent = s.anzahl ? [s.aktiv + ' aktiv', s.wartend + ' wartend', s.rest && 'noch ' + span(s.rest)].filter(Boolean).join(' · ') : 'Keine Downloads';
    $('run').hidden = !s.admin; $('run').title = running ? 'Downloads anhalten' : 'Downloads starten'; $('run').setAttribute('aria-label', $('run').title); $('run').className = 'ic ' + (running ? 'wa' : 'ok'); $('run').replaceChildren(icon(running ? 'M9 5v14M15 5v14' : 'M7 5l12 7-12 7z'));
    $('run').onclick = async () => { $('run').disabled = true; try { await ask('/api/uebersicht', { aktion: running ? 'pause' : 'start' }); } catch (e) { $('info').textContent = e.message; } $('run').disabled = false; setTimeout(poll, 400); };
    showQueue($('queue'), s.davor);
    $('packs').replaceChildren(...s.pakete.filter((p) => !p.fertig).slice(0, 3).map((p) => {
      const pct = p.gesamt ? Math.min(100, p.geladen / p.gesamt * 100) : 0, e = make('div', 'pack pk'), row = make('div', 'pill'), f = make('i', 'fill'), c = make('span', 'ic' + (p.an && p.laeuft ? ' ac' : '')), t = make('span', 't'); f.style.width = pct + '%'; e.title = p.name;
      c.append(icon(!p.an ? 'M9 5v14M15 5v14' : p.laeuft ? 'M12 4v11m0 0-4.5-4.5M12 15l4.5-4.5M5 20h14' : 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2'));
      t.append(make('b', '', p.name), make('small', '', [Math.floor(pct) + ' %', size(p.gesamt), !p.an ? 'übersprungen' : p.laeuft ? size(p.tempo) + '/s' : 'wartet'].join(' · '))); row.append(f, c, t); e.append(row); return e;
    }));
    $('ask').hidden = !q.captchas.length; $('ask').textContent = q.captchas.length > 1 ? q.captchas.length + ' Fragen beantworten' : (q.captchas[0]?.titel || 'Captcha wartet') + ' – beantworten';
    $('free').textContent = s.frei === null ? '' : size(s.frei) + ' frei';
    $('page').href = site + '/'; $('dls').href = site + '/listen#downloads'; $('lgs').href = site + '/listen#sammler';
    freshLook(); $('live').hidden = false; $('setup').hidden = !wanted;
  } catch (e) {
    if (e.status === 401 || e.status === 429) stop = true;
    off('Nicht verbunden', e.message);
  }
  if (!stop) timer = setTimeout(poll, 2500);
}
$('ask').onclick = () => { chrome.runtime.sendMessage({ type: 'fenster' }); window.close(); };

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
  s.code ? poll() : off('Noch nicht verbunden', 'Bitte Adresse und Kopplungscode eintragen');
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
  const r = await chrome.runtime.sendMessage({ type: 'test' });
  $('msg').textContent = r.m;
  if (r.s !== 401 && r.s !== 429) { stop = false; wanted = false; await poll(); }
};
$('log').ontoggle = async () => { const { spur = [] } = await chrome.storage.session.get('spur'); $('trace').textContent = spur.length ? spur.join('\n') : 'Seit dem Start des Browsers hat keine Seite Click\'n\'Load benutzt.'; };
$('caps').onchange = () => chrome.storage.local.set({ captchas: $('caps').checked });
$('reset').onclick = async () => { await chrome.storage.local.remove('allowed'); sites(); };
