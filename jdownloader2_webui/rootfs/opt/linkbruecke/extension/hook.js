// Läuft in der Seite: fängt Click'n'Load-Aufrufe an 127.0.0.1:9666 ab.
(() => {
  const target = (u) => {
    try {
      const x = new URL(u, document.baseURI);
      return /^(127\.0\.0\.1|localhost)$/.test(x.hostname) && x.port === '9666' ? x : null;
    } catch { return null; }
  };
  const collect = (x, body) => {
    const out = {};
    const put = (k, v) => { if (typeof v === 'string') { k = k.replace(/\[\]$/, ''); out[k] = out[k] ? out[k] + '\n' + v : v; } };
    x.searchParams.forEach((v, k) => put(k, v));
    if (typeof body === 'string') new URLSearchParams(body).forEach((v, k) => put(k, v));
    else if (body instanceof URLSearchParams || body instanceof FormData) body.forEach((v, k) => put(k, v));
    return out;
  };
  // Nur Weg und Adresse fürs Protokoll der Erweiterung, keine Inhalte
  const note = (how, x) => window.postMessage({ __jdLinkBruecke: 5, how, path: x.pathname }, '*');
  // null = geht uns nichts an, sonst die Antwort, die JDownloader geben würde
  const take = (u, body, how) => {
    const x = target(u);
    if (!x) return null;
    note(how, x);
    if (/^\/flash\/(add|addcrypted|addcrypted2)\/?$/.test(x.pathname)) {
      window.postMessage({ __jdLinkBruecke: 1, data: collect(x, body) }, '*');
      return 'success\r\n';
    }
    if (x.pathname === '/jdcheck.js') return "jdownloader=true;\r\nvar version='1';\r\n";
    return 'JDownloader\r\n';
  };

  // Seiten setzen die Variable oft erst auf false und warten auf jdcheck.js. Sie bleibt deshalb immer true.
  try { Object.defineProperty(window, 'jdownloader', { configurable: true, enumerable: true, get: () => true, set: () => {} }); } catch { try { window.jdownloader = true; } catch { /* Seite hat sie selbst festgelegt */ } }

  // <script src="http://127.0.0.1:9666/jdcheck.js"> scheitert (kein JDownloader auf diesem PC, Werbeblocker): als geladen melden
  window.addEventListener('error', (e) => {
    const s = e.target, x = s instanceof HTMLScriptElement && target(s.src);
    if (!x) return;
    e.stopImmediatePropagation(); note('script', x); s.dispatchEvent(new Event('load'));
  }, true);

  // Prüfung über ein Bild: eigenes leeres Bild unterschieben
  const EMPTY = 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==';
  const src = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, 'src');
  Object.defineProperty(HTMLImageElement.prototype, 'src', { ...src, set(v) { const x = target(v); if (x) note('bild', x); src.set.call(this, x ? EMPTY : v); } });
  const beacon = navigator.sendBeacon;
  if (beacon) Navigator.prototype.sendBeacon = function (u, body) { return take(u, body, 'beacon') === null ? beacon.apply(this, arguments) : true; };

  const submit = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () {
    if (take(this.getAttribute('action') || '', new FormData(this), 'formular') === null) return submit.call(this);
  };
  window.addEventListener('submit', (e) => {
    const f = e.target;
    if (e.defaultPrevented || !(f instanceof HTMLFormElement)) return;
    const url = (e.submitter && e.submitter.getAttribute('formaction')) || f.getAttribute('action') || '';
    if (target(url)) { e.preventDefault(); take(url, new FormData(f), 'formular'); }
  });

  const origFetch = window.fetch;
  window.fetch = function (input, init) {
    const url = input instanceof Request ? input.url : String(input);
    if (!target(url)) return origFetch.apply(this, arguments);
    const reply = (body) => new Response(take(url, body, 'fetch'), { status: 200 });
    if (input instanceof Request && !(init && init.body)) return input.clone().text().then(reply);
    return Promise.resolve(reply(init && init.body));
  };

  const open = XMLHttpRequest.prototype.open, send = XMLHttpRequest.prototype.send;
  const urls = new WeakMap();
  XMLHttpRequest.prototype.open = function (m, u) { urls.set(this, String(u)); return open.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function (body) {
    const u = urls.get(this);
    const answer = u && target(u) ? take(u, body, 'xhr') : null;
    if (answer === null) return send.apply(this, arguments);
    for (const [k, v] of Object.entries({ readyState: 4, status: 200, statusText: 'OK', responseText: answer, response: answer, responseURL: u, getAllResponseHeaders: () => 'content-type: text/html\r\n', getResponseHeader: (h) => /^content-type$/i.test(h) ? 'text/html' : null }))
      Object.defineProperty(this, k, { value: v, configurable: true });
    setTimeout(() => { for (const t of ['readystatechange', 'load', 'loadend']) this.dispatchEvent(new Event(t)); });
  };
})();
