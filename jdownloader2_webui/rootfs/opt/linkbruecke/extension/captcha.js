// Zeigt ein Captcha aus JDownloader zum Lösen an. Genutzt von der Webseite und von der Erweiterung.
// send(antwort) und skip() liefern Promises, openWidget(captcha) öffnet reCAPTCHA/hCaptcha auf der Anbieterseite.
function showCaptcha(box, c, { send, skip, openWidget, surface }) {
  const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
  const button = (text, cls, fn) => { const b = make('button', cls, text); b.type = 'button'; b.onclick = async () => { b.disabled = true; try { await fn(); } finally { b.disabled = false; } }; return b; };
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
    parts.push(make('p', '', 'Dieses Captcha läuft nur auf der Seite des Anbieters. Es öffnet sich in einem eigenen Fenster.'), button('Captcha öffnen', 'cta', () => openWidget(c)));
  } else {
    parts.push(make('p', '', 'Diese Art lässt sich nur in der JDownloader-Oberfläche lösen.'));
  }
  if (!c.bild && surface) { const a = make('a', 'cap-link', 'JDownloader-Oberfläche öffnen'); a.href = surface; a.target = '_blank'; a.rel = 'noopener'; parts.push(a); }
  parts.push(button('Überspringen', 'cap-skip', skip));
  box.replaceChildren(...parts);
}
