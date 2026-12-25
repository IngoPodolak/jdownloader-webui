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
  // true = abgefangen
  const take = (u, body) => {
    const x = target(u);
    if (!x) return null;
    if (/^\/flash\/(add|addcrypted|addcrypted2)\/?$/.test(x.pathname)) {
      window.postMessage({ __jdLinkBruecke: 1, data: collect(x, body) }, '*');
      return 'success\r\n';
    }
    if (x.pathname === '/jdcheck.js') return "jdownloader=true;\r\nvar version='1';\r\n";
    return 'JDownloader\r\n';
  };

  try { if (window.jdownloader === undefined) window.jdownloader = true; } catch {}

  const submit = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () {
    if (take(this.getAttribute('action') || '', new FormData(this)) === null) return submit.call(this);
  };
  window.addEventListener('submit', (e) => {
    const f = e.target;
    if (e.defaultPrevented || !(f instanceof HTMLFormElement)) return;
    const url = (e.submitter && e.submitter.getAttribute('formaction')) || f.getAttribute('action') || '';
    if (target(url)) { e.preventDefault(); take(url, new FormData(f)); }
  });

  const origFetch = window.fetch;
  window.fetch = function (input, init) {
    const url = input instanceof Request ? input.url : String(input);
    if (!target(url)) return origFetch.apply(this, arguments);
    const reply = (body) => new Response(take(url, body), { status: 200 });
    if (input instanceof Request && !(init && init.body)) return input.clone().text().then(reply);
    return Promise.resolve(reply(init && init.body));
  };

  const open = XMLHttpRequest.prototype.open, send = XMLHttpRequest.prototype.send;
  const urls = new WeakMap();
  XMLHttpRequest.prototype.open = function (m, u) { urls.set(this, String(u)); return open.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function (body) {
    const u = urls.get(this);
    const answer = u && target(u) ? take(u, body) : null;
    if (answer === null) return send.apply(this, arguments);
    for (const [k, v] of Object.entries({ readyState: 4, status: 200, statusText: 'OK', responseText: answer, response: answer }))
      Object.defineProperty(this, k, { value: v, configurable: true });
    setTimeout(() => { for (const t of ['readystatechange', 'load', 'loadend']) this.dispatchEvent(new Event(t)); });
  };
})();
