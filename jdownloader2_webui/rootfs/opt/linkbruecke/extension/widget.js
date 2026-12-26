// Läuft auf einer leeren Seite des Anbieters (eigenes Fenster): zeigt das echte Captcha, gelöst wird von Hand.
function widgetPage(w) {
  if (location.hostname.replace(/^www\./, '') !== w.host) return false;
  const make = (tag, text, css) => { const e = document.createElement(tag); if (text) e.textContent = text; if (css) e.style.cssText = css; return e; };
  const root = document.documentElement; root.replaceChildren();
  const body = make('body', '', 'font:16px/1.5 system-ui,sans-serif;margin:0;padding:22px;background:#fff;color:#171a20');
  const note = make('p', 'Captcha wird geladen …'), spot = make('div');
  body.append(make('h1', 'Captcha für JDownloader', 'font-size:19px;margin:0 0 8px'), make('p', location.hostname), spot, note);
  root.append(make('head'), body);
  const fail = () => { note.textContent = 'Diese Seite lässt das Captcha hier nicht zu. Bitte in der JDownloader-Oberfläche lösen.'; };
  const done = (token) => { if (token) { note.textContent = 'Gelöst, wird gesendet …'; window.postMessage({ __jdLinkBruecke: 2, token }, location.origin); } };
  document.addEventListener('securitypolicyviolation', fail);
  const go = (fn) => { const b = make('button', 'Weiter', 'font:inherit;border:0;border-radius:99px;padding:10px 24px;background:#1769d2;color:#fff;cursor:pointer'); b.onclick = () => { b.disabled = true; note.textContent = ''; fn(); }; note.textContent = ''; body.append(b); };
  window.jdLinkBrueckeBereit = () => {
    try {
      if (w.art === 'hcaptcha') {
        const id = hcaptcha.render(spot, { sitekey: w.schluessel, size: w.unsichtbar ? 'invisible' : 'normal', callback: done, 'error-callback': fail });
        note.textContent = ''; if (w.unsichtbar) go(() => hcaptcha.execute(id));
        return;
      }
      const g = w.enterprise ? grecaptcha.enterprise : grecaptcha;
      if (w.aktion) return go(() => g.execute(w.schluessel, w.aktion).then(done, fail));
      const id = g.render(spot, { sitekey: w.schluessel, size: w.unsichtbar ? 'invisible' : 'normal', callback: done, 'error-callback': fail });
      note.textContent = ''; if (w.unsichtbar) go(() => g.execute(id));
    } catch { fail(); }
  };
  const s = make('script'); s.onerror = fail;
  s.src = w.art === 'hcaptcha' ? 'https://js.hcaptcha.com/1/api.js?render=explicit&onload=jdLinkBrueckeBereit'
    : `https://www.google.com/recaptcha/${w.enterprise ? 'enterprise' : 'api'}.js?render=${w.aktion ? encodeURIComponent(w.schluessel) : 'explicit'}&onload=jdLinkBrueckeBereit`;
  body.append(s);
  return true;
}
