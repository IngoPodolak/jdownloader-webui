// Zeigt ein Captcha aus JDownloader zum Lösen an. Genutzt von der Webseite und von der Erweiterung.
// send(antwort) und skip() liefern Promises, openWidget(captcha) öffnet reCAPTCHA/hCaptcha auf der Anbieterseite.
function showCaptcha(box, c, { send, skip, openWidget, surface, widgetHint }) {
  const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
  const button = (text, cls, fn) => { const b = make('button', cls, text); b.type = 'button'; b.onclick = async () => { b.disabled = true; try { await fn(); } finally { b.disabled = false; } }; return b; };
  if (c.art === 'frage') return showQuestion();
  const parts = [make('p', 'cap-info', c.hoster + (c.hinweis ? ' · ' + c.hinweis : ''))], points = [];
  if (c.bild) {
    const frame = make('div', 'cap-frame'), img = make('img');
    img.src = c.bild; img.alt = 'Captcha von ' + c.hoster; frame.append(img); parts.push(frame);
    if (c.art === 'bild') {
      const f = make('form'), i = make('input', 'cap-in'); i.type = 'text'; i.autocomplete = 'off'; i.autocapitalize = 'off'; i.spellcheck = false; i.placeholder = 'Lösung eingeben'; i.setAttribute('aria-label', 'Lösung');
      const b = make('button', 'cta', 'Senden'); f.append(i, b);
      f.onsubmit = async (e) => { e.preventDefault(); if (!i.value.trim()) return i.focus(); b.disabled = true; try { await send(i.value); } finally { b.disabled = false; } };
      parts.push(f); setTimeout(() => i.focus());
    } else {
      parts.push(make('p', 'cap-info', c.art === 'klick' ? 'Tippe auf die gesuchte Stelle.' : 'Tippe alle gesuchten Stellen an, dann senden.'));
      img.onclick = (e) => {
        const r = img.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
        const p = [Math.round(x * img.naturalWidth), Math.round(y * img.naturalHeight)];
        if (c.art === 'klick') return send([p]);
        const dot = make('span', 'cap-dot', String(points.push(p))); dot.style.left = x * 100 + '%'; dot.style.top = y * 100 + '%'; frame.append(dot);
      };
      if (c.art === 'mehrklick') parts.push(button('Senden', 'cta', () => send(points)), button('Zurücksetzen', 'cap-skip', () => { points.length = 0; frame.querySelectorAll('.cap-dot').forEach((d) => d.remove()); }));
    }
  } else if (c.widget && openWidget) {
    parts.push(make('p', '', 'Dieses Captcha läuft nur auf der Seite des Anbieters. Es öffnet sich in einem eigenen Fenster.' + (widgetHint ? ' ' + widgetHint : '')), button('Captcha öffnen', 'cta', () => openWidget(c)));
  } else {
    parts.push(make('p', '', 'Diese Art lässt sich nur in der JDownloader-Oberfläche lösen.'));
  }
  if (!c.bild && surface) { const a = make('a', 'cap-link', 'JDownloader-Oberfläche öffnen'); a.href = surface; a.target = '_blank'; a.rel = 'noopener'; parts.push(a); }
  parts.push(button('Überspringen', 'cap-skip', skip));
  box.replaceChildren(...parts);

  // Rückfragen: Passwort, Zugangsdaten, „Datei existiert schon“, Ja/Nein
  function showQuestion() {
    const f = make('form'), inputs = {}, all = [make('p', 'cap-info', c.hoster)];
    if (c.text) { const t = make('p', '', c.text); t.style.whiteSpace = 'pre-line'; t.style.overflowWrap = 'anywhere'; all.push(t); }
    for (const [name, value] of c.angaben || []) { const p = make('p', 'cap-info', name + ': ' + value); p.style.overflowWrap = 'anywhere'; all.push(p); }
    for (const x of c.felder) {
      const l = make('label', x.art === 'checkbox' ? 'cap-check' : 'cap-label'), i = make('input', x.art === 'checkbox' ? '' : 'cap-in'); i.type = x.art; inputs[x.id] = i;
      if (x.art === 'checkbox') l.append(i, ' ' + x.name); else { i.value = x.wert || ''; i.autocomplete = x.art === 'password' ? 'new-password' : 'off'; i.autocapitalize = 'off'; i.spellcheck = false; l.append(x.name, i); }
      f.append(l);
    }
    if (c.hinweis) all.push(make('p', 'cap-info', c.hinweis));
    if (c.vorschlaege?.length && inputs.text) {
      const d = make('div', 'cap-list'); d.append(make('p', 'cap-info', 'Aus der Passwortliste:'));
      for (const w of c.vorschlaege) d.append(button(w, 'chip', async () => { inputs.text.value = w; inputs.text.focus(); }));
      f.append(d);
    }
    if (c.seite) { const a = make('a', 'cta', 'Seite des Anbieters öffnen'); a.href = c.seite; a.target = '_blank'; a.rel = 'noopener noreferrer'; f.append(a); }
    const values = () => Object.fromEntries(Object.entries(inputs).map(([k, i]) => [k, i.type === 'checkbox' ? i.checked : i.value]));
    let go;
    for (const [id, text] of c.knoepfe) {
      const b = button(text, id === 'nein' ? 'cap-skip' : 'cta', () => send(id, values()));
      if (!go && id !== 'nein') { go = b; b.type = 'submit'; b.onclick = null; }
      f.append(b);
    }
    f.onsubmit = async (e) => { e.preventDefault(); if (!go) return; go.disabled = true; try { await send(c.knoepfe.find(([id]) => id !== 'nein')[0], values()); } finally { go.disabled = false; } };
    all.push(f);
    if (!c.knoepfe.length) all.push(make('p', '', 'Diese Frage lässt sich nur in der JDownloader-Oberfläche beantworten.'));
    if (!c.knoepfe.length && surface) { const a = make('a', 'cap-link', 'JDownloader-Oberfläche öffnen'); a.href = surface; a.target = '_blank'; a.rel = 'noopener'; all.push(a); }
    box.replaceChildren(...all);
    const first = c.felder.find((x) => x.art !== 'checkbox'); if (first) setTimeout(() => inputs[first.id].focus());
  }
}
