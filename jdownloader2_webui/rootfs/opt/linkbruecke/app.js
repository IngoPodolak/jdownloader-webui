// Gemeinsame Bausteine aller Seiten: Symbole, Leiste, Pop-ups, Theme-Auswahl, Anfragen
document.body.insertAdjacentHTML('afterbegin', `<svg hidden><defs>
<symbol id="i-dl" viewBox="0 0 24 24"><path d="M12 4v11m0 0-4.5-4.5M12 15l4.5-4.5M5 20h14"/></symbol><symbol id="i-open" viewBox="0 0 24 24"><path d="M4 5h16v14H4zM4 9h16"/></symbol>
<symbol id="i-puzzle" viewBox="0 0 24 24"><path d="M9 4h4v3a2 2 0 1 0 4 0h3v5h-3a2 2 0 1 0 0 4h3v4H4V9h3a2 2 0 1 0 2-2z"/></symbol><symbol id="i-book" viewBox="0 0 24 24"><path d="M7 4h10v16l-5-4-5 4z"/></symbol>
<symbol id="i-link" viewBox="0 0 24 24"><path d="M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1"/></symbol><symbol id="i-key" viewBox="0 0 24 24"><path d="M8 15a4 4 0 1 1 3.5-6H21v4h-3v3h-3v-3h-3.5A4 4 0 0 1 8 15z"/></symbol>
<symbol id="i-dir" viewBox="0 0 24 24"><path d="M3 6h6l2 2h10v11H3z"/></symbol><symbol id="i-copy" viewBox="0 0 24 24"><path d="M9 9h11v11H9zM5 15H4V4h11v1"/></symbol><symbol id="i-up" viewBox="0 0 24 24"><path d="M12 19V6M6 12l6-6 6 6"/></symbol><symbol id="i-dn" viewBox="0 0 24 24"><path d="M12 5v13M6 12l6 6 6-6"/></symbol><symbol id="i-top" viewBox="0 0 24 24"><path d="M12 20V9M7 13l5-5 5 5M5 4h14"/></symbol><symbol id="i-bot" viewBox="0 0 24 24"><path d="M12 4v11M7 11l5 5 5-5M5 20h14"/></symbol><symbol id="i-split" viewBox="0 0 24 24"><path d="M12 20v-7M12 13L6 7M12 13l6-6M6 12V6h6M18 12V6h-6"/></symbol><symbol id="i-box" viewBox="0 0 24 24"><path d="M4 7l8-4 8 4v10l-8 4-8-4zM4 7l8 4 8-4M12 11v10"/></symbol><symbol id="i-user" viewBox="0 0 24 24"><path d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c1-9 15-9 16 0"/></symbol><symbol id="i-again" viewBox="0 0 24 24"><path d="M20 12a8 8 0 1 1-2.5-5.8M20 3v5h-5"/></symbol><symbol id="i-flag" viewBox="0 0 24 24"><path d="M6 21V4h12l-3 4 3 4H6"/></symbol><symbol id="i-bolt" viewBox="0 0 24 24"><path d="M13 3L5 14h6l-1 7 8-11h-6z"/></symbol><symbol id="i-film" viewBox="0 0 24 24"><path d="M4 5h16v14H4zM8 5v14M16 5v14M4 12h16"/></symbol><symbol id="i-pause" viewBox="0 0 24 24"><path d="M9 5v14M15 5v14"/></symbol><symbol id="i-pen" viewBox="0 0 24 24"><path d="M4 20l1-4L16.5 4.5l3 3L8 19z"/></symbol><symbol id="i-play" viewBox="0 0 24 24"><path d="M7 5l12 7-12 7z"/></symbol><symbol id="i-check" viewBox="0 0 24 24"><path d="M5 13l4 4L19 7"/></symbol>
<symbol id="i-plus" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></symbol><symbol id="i-look" viewBox="0 0 24 24"><path d="M12 3a9 9 0 1 0 0 18zM12 3a9 9 0 0 1 0 18M12 8h7M12 12h9M12 16h7"/></symbol>
<symbol id="i-clock" viewBox="0 0 24 24"><path d="M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2"/></symbol><symbol id="i-disk" viewBox="0 0 24 24"><path d="M5 6c0-3 14-3 14 0v12c0 3-14 3-14 0zM5 12c0 3 14 3 14 0"/></symbol>
<symbol id="i-x" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></symbol><symbol id="i-out" viewBox="0 0 24 24"><path d="M10 4H5v16h5M14 8l4 4-4 4M18 12H9"/></symbol><symbol id="i-pc" viewBox="0 0 24 24"><path d="M4 5h16v11H4zM9 20h6M12 16v4"/></symbol>
<symbol id="i-home" viewBox="0 0 24 24"><path d="M4 11l8-7 8 7v9H4z"/></symbol><symbol id="i-list" viewBox="0 0 24 24"><path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01"/></symbol><symbol id="i-cog" viewBox="0 0 24 24"><path d="M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4"/></symbol><symbol id="i-more" viewBox="0 0 24 24"><path d="M5 11.5v1M12 11.5v1M19 11.5v1"/></symbol><symbol id="i-trash" viewBox="0 0 24 24"><path d="M5 7h14M10 4h4M7 7l1 13h8l1-13"/></symbol><symbol id="i-down" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></symbol><symbol id="i-star" viewBox="0 0 24 24"><path d="M12 4l2.5 5.2 5.7.8-4.1 4 1 5.7L12 17l-5.1 2.7 1-5.7-4.1-4 5.7-.8z"/></symbol><symbol id="i-find" viewBox="0 0 24 24"><path d="M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5L20 20"/></symbol><symbol id="i-off" viewBox="0 0 24 24"><path d="M12 7v6M12 17h.01M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z"/></symbol></defs></svg>`);
document.body.insertAdjacentHTML('beforeend', `<button id="capbtn" hidden></button><dialog id="p-cap" data-t="Captcha lösen" data-i="key"><div id="capbox"></div></dialog><dialog id="p-browse" data-t="Ordner wählen" data-i="dir"><div class="dir"><button type="button" class="ic s" id="b-up" aria-label="Eine Ebene nach oben"><svg><use href="#i-up"/></svg></button><b id="b-path"></b></div><input type="text" id="b-find" class="find" placeholder="In diesem Ordner suchen" aria-label="In diesem Ordner suchen" autocomplete="off" spellcheck="false"><div id="b-list" tabindex="-1" autofocus></div><button class="cta" id="b-ok">Diesen Ordner nehmen</button></dialog><dialog id="p-look" data-t="Theme" data-i="look"><div class="col" id="themes"></div></dialog><nav id="dock" aria-label="Seiten"><a class="ic" href="/" data-p="/" aria-label="Startseite"><svg><use href="#i-home"/></svg></a><a class="ic" href="/listen#downloads" data-p="downloads" aria-label="Downloads"><svg><use href="#i-dl"/></svg></a><a class="cta" id="ui" href="/jd/" hidden><svg><use href="#i-open"/></svg>JDownloader</a><a class="ic" href="/listen#sammler" data-p="sammler" aria-label="Linksammler"><svg><use href="#i-link"/></svg></a><button class="ic" data-pop="p-look" aria-label="Theme wählen"><svg><use href="#i-look"/></svg></button></nav>`);
if (!document.getElementById('toast')) document.body.insertAdjacentHTML('beforeend', '<div id="toast" role="status" hidden></div>');
const $ = (i) => document.getElementById(i), NS = 'http://www.w3.org/2000/svg';
const icon = (n) => { const s = document.createElementNS(NS, 'svg'), u = document.createElementNS(NS, 'use'); u.setAttribute('href', '#i-' + n); s.append(u); return s; };
const el = (tag, cls, ...kids) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...kids); return e; };
const num = (v, d = 1) => v.toLocaleString('de-DE', { minimumFractionDigits: d, maximumFractionDigits: d });
const size = (b) => b >= 1e12 ? num(b / 1e12) + ' TB' : b >= 1e9 ? num(b / 1e9) + ' GB' : b >= 1e6 ? num(b / 1e6, 0) + ' MB' : num(b / 1e3, 0) + ' KB';
const span = (s) => s < 60 ? 'unter 1 Min.' : s < 3600 ? Math.round(s / 60) + ' Min.' : s < 86400 ? Math.floor(s / 3600) + ' Std. ' + Math.round(s % 3600 / 60) + ' Min.' : Math.round(s / 86400) + ' Tage';
let timer; const toast = (t, bad) => { $('toast').textContent = t; $('toast').className = bad ? 'er' : ''; $('toast').hidden = false; const p = $('toast'); if (p.showPopover) { p.popover = 'manual'; if (p.matches(':popover-open')) p.hidePopover(); p.showPopover(); } clearTimeout(timer); timer = setTimeout(() => $('toast').hidden = true, 4000); };

for (const d of document.querySelectorAll('dialog')) {
  const x = el('button', 'ic s', icon('x')); x.setAttribute('aria-label', 'Schließen'); x.onclick = () => d.close();
  d.prepend(el('div', 'pill', el('span', 'ic ac', icon(d.dataset.i)), el('span', 't', el('b', '', d.dataset.t)), x));
  d.onclick = (e) => { if (e.target === d) d.close(); };
}
for (const b of document.querySelectorAll('[data-pop]')) b.onclick = () => $(b.dataset.pop).showModal();
// Zentrale Design-Wahl aus Home Assistant holen
const loadShared = async (tell) => { if (theme() !== 'dashboard' || !remember('code')) return; try { const { design } = await api('/api/design'); remember('dashboard', JSON.stringify(design || null)); applyTheme(); if (tell && !design) toast('In Home Assistant ist noch kein Design für alle Dashboards gewählt.'); } catch (e) { if (tell) toast(e.message, true); } };
const showThemes = () => $('themes').replaceChildren(...THEMES.map(([id, name, sub]) => {
  const on = theme() === id, b = el('button', 'pill', el('span', 'ic' + (on ? ' ac' : ''), icon(on ? 'check' : 'look')), el('span', 't', el('b', '', name), el('small', '', sub)));
  b.setAttribute('aria-pressed', on); b.onclick = () => { remember('theme', id); applyTheme(); showThemes(); if (id === 'dashboard') loadShared(true); }; return b;
}));
showThemes();

// Administratoren schalten zwischen eigenen Einträgen und allen um
let me = {};
const seeAll = () => me.admin && !!me.id && remember('ansicht') === 'alle';
const SCOPED = /^\/api\/(liste|dateien|archive|varianten|uebersicht|captcha)\b/;
function viewSwitch(box, changed) {
  box.hidden = !(me.admin && me.id);
  const paint = () => box.replaceChildren(...[['meine', 'Meine'], ['alle', 'Alle']].map(([id, name]) => { const b = el('button', '', name); b.setAttribute('aria-pressed', seeAll() === (id === 'alle')); b.onclick = () => { remember('ansicht', id); paint(); changed(); }; return b; }));
  paint();
}

async function api(path, body) {
  let r;
  if (seeAll() && SCOPED.test(path)) path += (path.includes('?') ? '&' : '?') + 'alle=1';
  try { r = await fetch(path, { method: body ? 'POST' : 'GET', headers: { 'X-Kopplungscode': remember('code'), ...(body && { 'Content-Type': 'application/json' }) }, body: body && JSON.stringify(body) }); }
  catch { throw new Error('Keine Verbindung.'); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(j.meldung || 'Fehler ' + r.status), { status: r.status });
  return j;
}

// Ordner durchsuchen: Administratoren sehen alles, andere nur freigegebene Ordner
let browseSeq = 0;
function browse(start, done) {
  let now = { pfad: '', ordner: [] };
  const draw = () => {
    const f = $('b-find').value.trim().toLowerCase(), hits = now.ordner.filter((o) => o.name.toLowerCase().includes(f)), max = 300;
    $('b-list').replaceChildren(...hits.slice(0, max).map((o) => { const b = el('button', 'line go', el('span', 'ic s', icon('dir')), el('span', 't', el('b', '', o.name), el('small', '', o.info || ''))); b.type = 'button'; b.title = o.pfad; b.onclick = () => go(o.pfad); return b; }),
      ...(hits.length ? [] : [el('p', 'mu', now.neu ? 'Dieser Ordner wird beim ersten Download angelegt.' : f ? 'Nichts gefunden.' : now.pfad ? 'Hier gibt es keine Unterordner.' : 'Für dich ist noch kein Ordner freigegeben.')]),
      ...(hits.length > max || now.mehr ? [el('p', 'mu', 'Es gibt noch mehr Ordner. Bitte oben suchen.')] : []));
  };
  const go = async (path) => {
    const my = ++browseSeq; $('b-list').setAttribute('aria-busy', 'true');
    try { const j = await api('/api/ordner?blaettern=1&pfad=' + encodeURIComponent(path)); if (my !== browseSeq) return; now = j; } catch (e) { if (my === browseSeq) toast(e.message, true); return; } finally { if (my === browseSeq) $('b-list').removeAttribute('aria-busy'); }
    $('b-path').textContent = $('b-path').title = now.pfad || 'Alle Ordner'; $('b-up').hidden = now.zurueck === null; $('b-ok').disabled = !now.waehlbar; $('b-find').value = ''; draw(); $('b-list').scrollTop = 0;
  };
  $('b-list').replaceChildren(el('p', 'mu', 'Lade …')); $('b-path').textContent = ''; $('b-up').hidden = true; $('b-ok').disabled = true; $('b-find').value = '';
  $('b-find').oninput = draw; $('b-up').onclick = () => go(now.zurueck); $('b-ok').onclick = () => { $('p-browse').close(); done(now.pfad); };
  $('p-browse').showModal(); go(start || '');
}

const markDock = () => { const here = location.pathname === '/listen' ? location.hash.slice(1).split('=')[0] || 'downloads' : location.pathname; for (const a of document.querySelectorAll('#dock [data-p]')) { const on = a.dataset.p === here; a.classList.toggle('ac', on); on ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'); } };
markDock(); addEventListener('hashchange', markDock);
// Nach der Anmeldung mit Home Assistant ist der Code automatisch da
const whoami = () => fetch('/api/ich', { headers: remember('code') ? { 'X-Kopplungscode': remember('code') } : {} }).then((r) => r.json()).then((j) => { if (j.angemeldet) { remember('code', j.code); $('ui').hidden = !j.oberflaeche; } me = j; return j; }).catch(() => ({}));
const ready = whoami();
ready.then(() => loadShared()); addEventListener('visibilitychange', () => { if (!document.hidden) loadShared(); });

// Captchas: neue öffnen sich von selbst, solange kein anderes Pop-up offen ist
let caps = [], capNow = null, capStop = false, capAck = 0;
const capSeen = new Set(), capDone = new Set();
addEventListener('message', (e) => { if (e.source === window && e.data?.__jdLinkBruecke === 4) capAck = Date.now(); });
async function capAct(id, body) { try { toast((await api('/api/captcha', { id, ...body })).meldung); capDone.add(id); capNow = null; $('p-cap').close(); } catch (e) { toast(e.message, true); } capPoll(); }
async function capShow(id) {
  capSeen.add(id);
  try {
    const { captcha } = await api('/api/captcha?id=' + id); capNow = id; $('p-cap').querySelector('.pill b').textContent = captcha.titel || 'Captcha lösen';
    showCaptcha($('capbox'), captcha, {
      send: (antwort, felder) => capAct(id, { aktion: 'loesen', antwort, felder }), skip: () => capAct(id, { aktion: 'ueberspringen' }), surface: $('ui').hidden ? '' : '/jd/', widgetHint: 'Dafür muss in diesem Browser die Erweiterung installiert sein.',
      openWidget: async () => { const t = Date.now(); window.postMessage({ __jdLinkBruecke: 3 }, location.origin); await new Promise((r) => setTimeout(r, 1500)); if (capAck < t) toast('Die Browser-Erweiterung antwortet nicht. Ist sie hier installiert und verbunden?', true); },
    });
    if (!$('p-cap').open) $('p-cap').showModal();
  } catch (e) { toast(e.message, true); }
}
// Startseite und Listen: fester Platz für wartende und verpasste Captchas (missed: Pakete, die deshalb übersprungen wurden)
let missed = [];
function capCard(box) {
  const key = JSON.stringify([caps.map((c) => [c.id, c.rest > 0 ? span(c.rest / 1000) : '']), missed]), kids = [];
  if (box.dataset.key === key) return;
  const line = (title, text, name, fn, cls) => { const b = el('button', 'chip', name); b.onclick = fn; return el('div', 'notice ' + cls, el('span', '', el('b', '', title), el('small', '', text)), b); };
  for (const c of caps) kids.push(line(c.titel || 'Captcha wartet', [c.hoster, c.rest > 0 ? 'noch ' + span(c.rest / 1000) : ''].filter(Boolean).join(' · '), c.art === 'frage' ? 'Ansehen' : 'Lösen', () => capShow(c.id), 'wa'));
  if (missed.length && !caps.length) kids.push(line(missed.length === 1 ? '1 Download wurde wegen eines Captchas übersprungen' : missed.length + ' Downloads wurden wegen Captchas übersprungen', 'Beim nächsten Versuch erscheint es hier. Kann JDownloader es nicht anzeigen, kommt eine Meldung.', 'Noch einmal versuchen', async (e) => { e.target.disabled = true; try { await api('/api/liste', { art: 'downloads', aktion: 'starten', pakete: missed }); toast('Neuer Versuch. Das Captcha kommt gleich.'); missed = []; } catch (x) { toast(x.message, true); } capCard(box); }, 'ca'));
  box.dataset.key = key; box.hidden = !kids.length; box.replaceChildren(...kids);
}
const capMissed = (list) => { missed = list || []; if ($('capcard')) capCard($('capcard')); };
async function capPoll() {
  const card = $('capcard');
  if (document.hidden || capStop || !remember('code')) return;
  try { caps = (await api('/api/captcha')).captchas.filter((c) => !capDone.has(c.id)); } catch (e) { if (e.status === 401 || e.status === 429) capStop = true; return; }
  if (capNow && !caps.some((c) => c.id === capNow)) { capNow = null; $('p-cap').close(); }
  if (card) capCard(card);
  $('capbtn').hidden = !caps.length || !!card; $('capbtn').textContent = caps.length > 1 ? caps.length + ' Fragen warten' : caps[0]?.titel || 'Captcha wartet';
  const fresh = caps.find((c) => !capSeen.has(c.id));
  if (fresh && !document.querySelector('dialog[open]')) capShow(fresh.id);
}
$('capbtn').onclick = () => caps[0] && capShow(caps[0].id);
ready.then(() => { capPoll(); setInterval(capPoll, 4000); });
document.addEventListener('visibilitychange', capPoll);
