// Assistent "Zuhause direkt": führt Schritt für Schritt zur lokalen Umleitung der Adressen von unterwegs
const WAY = '/api/heimweg', P = (t, c = '') => el('p', c, t);
const WAYS = [['cloudflare', 'Cloudflare Tunnel', 'eigene Domain bei Cloudflare'], ['domain', 'Andere eigene Domain oder DynDNS', 'z. B. DuckDNS, IONOS, Hetzner, mit Portfreigabe oder Tunnel'], ['proxy', 'Eigener Reverse-Proxy', 'z. B. NGINX Proxy Manager, Caddy, Traefik'], ['nabu', 'Home Assistant Cloud (Nabu Casa)', 'Adresse endet auf ui.nabu.casa'], ['vpn', 'VPN', 'z. B. WireGuard, Tailscale, UniFi Teleport'], ['keiner', 'Gar nicht', 'nur zuhause']];
const ROUTERS = [['unifi', 'UniFi-Gateway'], ['fritz', 'FRITZ!Box'], ['adguard', 'AdGuard Home'], ['pihole', 'Pi-hole'], ['sense', 'OPNsense oder pfSense'], ['omada', 'TP-Link Omada'], ['andere', 'Anderer Router']];
const DNS = [['dns-duckdns', 'DuckDNS'], ['dns-desec', 'deSEC'], ['dns-hetzner', 'Hetzner'], ['dns-inwx', 'INWX'], ['dns-ionos', 'IONOS'], ['dns-netcup', 'netcup'], ['dns-ovh', 'OVH'], ['dns-porkbun', 'Porkbun'], ['dns-dynu', 'Dynu'], ['dns-godaddy', 'GoDaddy'], ['dns-namecheap', 'Namecheap'], ['dns-route53', 'Amazon Route 53'], ['dns-google', 'Google Cloud DNS'], ['mehr', 'Anderer Anbieter']];
const steps = (...items) => el('ol', '', ...items.map((i) => el('li', '', ...[i].flat())));
const code = (t) => el('code', '', t);
const link = (t, href) => Object.assign(el('a', '', t), { href, target: '_blank', rel: 'noopener' });
const pick = (label, list, value) => { const s = el('select', '', ...list.map(([v, n]) => Object.assign(el('option', '', n), { value: v }))); if (value) s.value = value; return Object.assign(el('label', 'f', el('span', '', label), s), { input: s }); };
// Öffnet die Seite genau dieser App in Home Assistant, damit der Text nicht in der falschen landet
const openApp = (name, slug) => { const a = link(name + ' öffnen', 'https://my.home-assistant.io/redirect/supervisor_addon/?addon=' + slug); a.className = 'chip go'; return el('div', 'chips', a); };
function copyBox(text) {
  const b = chip('Kopieren', async () => {
    try { await navigator.clipboard.writeText(text); } catch { const t = el('textarea'); t.value = text; $('waybox').append(t); t.select(); const ok = document.execCommand('copy'); t.remove(); if (!ok) return toast('Bitte von Hand markieren und kopieren.', true); }
    toast('Kopiert.');
  });
  return el('div', '', el('pre', '', text), el('div', 'chips', b));
}
const NOW = { cloudflare: 'Diese Seite läuft gerade über Cloudflare.', direkt: 'Diese Seite läuft gerade direkt im Heimnetz.', heim: 'Diese Seite ist gerade über die Heimnetz-Adresse geöffnet.', fern: 'Diese Seite läuft gerade über den Fernzugang.' };

async function homeWay() {
  const w = await api(WAY);
  return [P('Zuhause laufen die Adressen von unterwegs sonst oft über das Internet und zurück. Der Assistent leitet sie im Heimnetz direkt auf Home Assistant um. Unterwegs ändert sich nichts.', 'mu'), P(NOW[w.jetzt]), cta(w.weg ? 'Assistent fortsetzen' : 'Assistent starten', () => wayOpen(w))];
}

function wayOpen(w) {
  let at = 0, dns = 'dns-duckdns', noDns = false;
  const own = () => w.weg === 'cloudflare' || w.weg === 'domain';
  const pages = () => !w.weg ? [wayPick] : own() ? noDns ? [wayPick, noProvider] : [wayPick, names, cert, spread, test, router, done] : w.weg === 'proxy' ? [wayPick, names, ownProxy, test, router, done] : [wayPick, stop];
  const post = (body) => api(WAY, body), save = (more = {}) => post({ aktion: 'speichern', weg: w.weg, ...more });
  const both = () => [w.ha, w.jd, ...w.weitere.map((e) => e.name)].filter(Boolean), needFile = () => w.jd || w.weitere.length;
  const go = (n) => { at = n; const p = pages(); draw(p[Math.min(at, p.length - 1)]()); };
  const draw = ({ title, body, next, text = 'Weiter' }) => {
    const all = pages(), nav = el('div', 'chips'), run = cta(text, async () => { run.disabled = true; try { if (await next?.() !== false) go(at + 1); } catch (e) { toast(e.message, true); } run.disabled = false; });
    if (at) nav.append(chip('Zurück', () => go(at - 1)));
    $('waybox').replaceChildren(...(all.length > 2 ? [P('Schritt ' + (at + 1) + ' von ' + all.length, 'mu')] : []), el('h2', '', title), ...body.filter(Boolean), ...(next ? [run] : []), nav);
    $('p-way').scrollTop = 0;
  };
  const results = (list, info, only) => { list.replaceChildren(...info.pruefung.filter((r) => !only || r.was === only).map((r) => { const l = line(r.ok ? 'check' : 'off', r.ok ? 'ok' : 'wa', ({ router: 'Router: ', ech: 'Cloudflare: ' }[r.was] || 'Verteiler: ') + r.name, ''); return el('div', '', l, P(r.text, 'mu')); })); };

  const wayPick = () => ({ title: 'Wie kommst du von unterwegs auf Home Assistant?', body: WAYS.map(([id, name, sub]) => { const b = el('button', 'pill', el('span', 'ic' + (w.weg === id ? ' ac' : ''), icon(w.weg === id ? 'check' : id === 'keiner' ? 'home' : 'link')), el('span', 't', el('b', '', name), el('small', '', sub))); b.setAttribute('aria-pressed', w.weg === id); b.onclick = async () => { w.weg = id; noDns = false; try { await save(); go(1); } catch (e) { toast(e.message, true); } }; return b; }) });

  const names = () => {
    const ha = field('Home Assistant unterwegs', 'text', w.ha, { placeholder: 'ha.example.com', spellcheck: false, autocomplete: 'off' }), jd = field('JDownloader unterwegs (leer lassen, wenn nicht genutzt)', 'text', w.jd, { placeholder: 'jd.example.com', spellcheck: false, autocomplete: 'off' });
    const ip = field(w.weg === 'proxy' ? 'IP-Adresse des Reverse-Proxys im Heimnetz' : 'IP-Adresse von Home Assistant im Heimnetz', 'text', w.weg === 'proxy' ? w.proxyIp ?? w.ip : w.ip, { placeholder: '192.168.1.10', inputMode: 'decimal', autocomplete: 'off' });
    const rows = el('div'), add = (e = {}) => { const n = field('Adresse unterwegs', 'text', e.name, { placeholder: 'plex.example.com', spellcheck: false, autocomplete: 'off' }), z = field('Ziel im Heimnetz', 'text', e.ziel, { placeholder: 'http://192.168.1.10:32400', spellcheck: false, autocomplete: 'off' }), row = el('div', 'way', n, z, el('div', 'chips', chip('Entfernen', () => row.remove()))); row.get = () => ({ name: n.input.value, ziel: z.input.value }); rows.append(row); };
    w.weitere.forEach(add); const own = w.weg !== 'proxy';
    return { title: 'Welche Adressen?', body: [ha, jd, ip, P('Die IP-Adresse muss fest sein. Das stellst du im Router beim Gerät ein.', 'mu'), own && el('b', '', 'Weitere Adressen'), own && P('Andere Dienste mit eigener Adresse, z. B. Plex oder Fotos. Das Ziel ist die Adresse, unter der du sie zuhause erreichst.', 'mu'), own && rows, own && el('div', 'chips', chip('Adresse hinzufügen', () => add()))], next: async () => { await save({ ha: ha.input.value, jd: jd.input.value, ip: ip.input.value, ...(own && { weitere: [...rows.children].map((x) => x.get()) }) }); Object.assign(w, await api(WAY)); } };
  };

  const cert = () => {
    const box = el('div'), cf = w.weg === 'cloudflare', list = pick('Bei wem liegt deine Domain?', DNS, dns), show = () => {
      dns = list.input.value; noDns = false; const more = dns === 'mehr';
      const secret = cf ? '  provider: dns-cloudflare\n  cloudflare_api_token: HIER-DEIN-TOKEN' : dns === 'dns-duckdns' ? '  provider: dns-duckdns\n  duckdns_token: HIER-DEIN-TOKEN' : '  provider: ' + (more ? 'dns-…' : dns) + '\n  # Zugangsdaten wie in der Anleitung der App';
      const yaml = 'email: name@example.com\ndomains:\n' + both().map((n) => '  - ' + n + '\n').join('') + 'keyfile: privkey.pem\ncertfile: fullchain.pem\nchallenge: dns\ndns:\n' + secret + '\n';
      box.replaceChildren(...[openApp('Let’s Encrypt', 'core_letsencrypt'), steps(
        ['In Home Assistant unter ', el('b', '', 'Einstellungen → Apps'), ' die App ', el('b', '', 'Let’s Encrypt'), ' installieren.'],
        ['Dort unter ', el('b', '', 'Konfiguration → Netzwerk'), ' den Port 80 leeren und speichern. Er wird für diesen Weg nicht gebraucht und kann schon belegt sein.'],
        cf ? ['Bei Cloudflare ein ', link('API-Token anlegen', 'https://dash.cloudflare.com/profile/api-tokens'), ': Vorlage „Zonen-DNS bearbeiten“ (Edit zone DNS). Dort die Richtlinie auf deine Domain beschränken und das Token gleich kopieren, es wird nur einmal angezeigt.'] : more ? ['In der Anleitung der App nachsehen, ob dein Anbieter unter „Supported DNS providers“ steht, und dort die nötigen Zugangsdaten nachlesen.'] : ['Beim Anbieter den API-Zugang anlegen. Welche Angaben nötig sind, steht in der Anleitung der App unter dem Namen des Anbieters.'],
        ['In der Konfiguration von ', el('b', '', 'Let’s Encrypt'), ' (nicht von JDownloader) oben rechts ', el('b', '', '⋮ → Als YAML bearbeiten'), ' wählen, den vorhandenen Text durch diesen ersetzen und deine E-Mail und die Zugangsdaten eintragen:']), copyBox(yaml), steps('App starten. Im Protokoll steht nach ein bis zwei Minuten, dass das Zertifikat angelegt wurde. Danach beendet sie sich selbst, das ist richtig.', ['Damit es sich erneuert: eine Automation anlegen, die ', el('b', '', 'Let’s Encrypt'), ' einmal pro Woche neu startet (Aktion „App neu starten“).']),
        P('Token und Zugangsdaten gehören nur in die App Let’s Encrypt. Zeige sie niemandem, auch nicht auf Bildschirmfotos.', 'mu'), more && chip('Mein Anbieter ist nicht dabei', () => { noDns = true; go(1); })].filter(Boolean));
      box.querySelectorAll('ol')[1].start = 5;
    };
    list.input.onchange = show; show();
    return { title: 'Zertifikat holen', body: [P('Damit der Browser zuhause nicht warnt, braucht Home Assistant ein eigenes gültiges Zertifikat. Es ist kostenlos, und am Router wird nichts geöffnet.'), !cf && list, box], next: () => {}, text: 'Zertifikat ist da' };
  };

  const noProvider = () => ({ title: 'So geht es leider nicht', body: [P('Ohne unterstützten DNS-Anbieter bekommt Home Assistant kein Zertifikat, das sich selbst erneuert. Dann würde der Browser zuhause warnen.'), P('Zwei Auswege:'), steps('Die Verwaltung der Domain kostenlos zu einem unterstützten Anbieter umziehen, z. B. Cloudflare oder deSEC. Die Domain bleibt dabei, wo sie gekauft wurde.', ['Zuhause die Heimnetz-Adresse nutzen: ', code('http://' + (w.ip || '192.168.1.10') + ':9667'), '. Die Browser-Erweiterung wechselt von selbst, wenn beide Adressen eingetragen sind.'])] });

  const spread = () => {
    const state = P('', 'mu'), paint = () => state.textContent = w.datei === 'eigen' ? 'Die Datei ist angelegt.' : w.datei === 'fremd' ? w.pfad + ' gibt es schon und bleibt unverändert. Bitte dort selbst ergänzen.' : 'Die Datei fehlt noch.';
    const file = chip(w.datei === 'eigen' ? 'Datei erneuern' : 'Datei anlegen', async () => { try { toast((await post({ aktion: 'datei' })).meldung); w.datei = 'eigen'; paint(); } catch (e) { toast(e.message, true); } }); paint();
    const yaml = 'domain: ' + w.ha + '\nhsts: ""\ncertfile: fullchain.pem\nkeyfile: privkey.pem\ncloudflare: false\nuse_ssl_backend: false\nclient_max_body_size_megabytes: 0\ncustomize:\n  active: true\n  default: nginx_proxy_default*.conf\n  servers: nginx_proxy/*.conf\nreal_ip_from: []\n';
    return { title: 'Verteiler einrichten', body: [P('Der Verteiler nimmt die Adressen im Heimnetz an und gibt sie an die richtige App weiter.'), needFile() && P('Zuerst die Datei anlegen, die dem Verteiler die Adressen neben Home Assistant bekannt macht. Nach jeder Änderung an den Adressen erneuern und den Verteiler neu starten:'), needFile() && state, needFile() && el('div', 'chips', file, ...(w.datei === 'eigen' ? [chip('Datei entfernen', async () => { try { toast((await post({ aktion: 'datei_weg' })).meldung); w.datei = ''; go(at); } catch (e) { toast(e.message, true); } })] : [])),
      openApp('NGINX SSL proxy', 'core_nginx_proxy'), steps(['In Home Assistant die App ', el('b', '', 'NGINX Home Assistant SSL proxy'), ' installieren.'], ['Dort unter ', el('b', '', 'Konfiguration → ⋮ → Als YAML bearbeiten'), ' einfügen:']), copyBox(yaml), P('Dann die App starten. Der erste Start dauert einige Minuten.'), P('Home Assistant muss dem Verteiler vertrauen:'),
      steps(['Unter ', el('b', '', 'Einstellungen → System → Netzwerk → HTTP-Server → Reverse-Proxy'), ' das Vertrauen in ', code('X-Forwarded-For'), ' einschalten.'], ['Bei den vertrauenswürdigen Proxys ', code('172.30.33.0/24'), ' hinzufügen. Vorhandene Einträge stehen lassen.'], 'Speichern. Home Assistant startet neu. Danach musst du die Änderung innerhalb von 5 Minuten bestätigen, sonst wird sie zurückgenommen.'),
      P('Bis Home Assistant 2026.7 steht das stattdessen in der configuration.yaml im Abschnitt http (use_x_forwarded_for und trusted_proxies).', 'mu')], next: () => {}, text: 'Verteiler läuft' };
  };

  const ownProxy = () => ({ title: 'Reverse-Proxy ergänzen', body: [P('Dein Reverse-Proxy hat schon ein Zertifikat. Er muss nur beide Adressen kennen:'), steps([code(w.ha), ' führt wie bisher zu Home Assistant.'], ...(w.jd ? [[code(w.jd), ' führt zu ', code('http://IP-VON-HOME-ASSISTANT:9667'), '. WebSockets einschalten und die Header ', code('Host'), ', ', code('X-Forwarded-For'), ' und ', code('X-Forwarded-Proto'), ' weitergeben.']] : []), 'Für beide muss ein gültiges Zertifikat hinterlegt sein, auf Port 443.')], next: () => {} });

  const echHelp = () => el('div', '', P('Das muss vorher weg, sonst sind die Adressen zuhause in vielen Browsern nicht erreichbar. Eine der drei Möglichkeiten reicht:'), steps(['Bei Cloudflare unter ', el('b', '', 'SSL/TLS → Edge Certificates'), ' „Encrypted ClientHello (ECH)“ ausschalten. In kostenlosen Tarifen fehlt der Schalter meist.'], ['Über die Schnittstelle von Cloudflare: die Zonen-Einstellung ', code('ech'), ' auf ', code('off'), ' setzen. Laut Berichten klappt das auch in manchen kostenlosen Tarifen.'], 'HTTPS-Einträge im eigenen DNS sperren, z. B. mit AdGuard Home. Diese Prüfung bleibt dann orange, das ist in Ordnung.'));
  const test = () => {
    let ech = false, sure = false;
    const list = el('div'), run = async () => { list.replaceChildren(P('Prüfe …', 'mu')); try { const j = await post({ aktion: 'pruefen' }); results(list, { pruefung: j.pruefung.filter((r) => r.was !== 'router') }); ech = j.pruefung.some((r) => r.was === 'ech'); if (ech) list.append(echHelp()); return j.pruefung.filter((r) => r.was === 'verteiler').every((r) => r.ok); } catch (e) { list.replaceChildren(P(e.message)); return false; } };
    run();
    return { title: 'Prüfen, bevor der Router umgestellt wird', body: [P('Erst wenn hier alles grün ist, geht es an den Router. Sonst wären die Adressen zuhause nicht mehr erreichbar.'), list, el('div', 'chips', chip('Noch einmal prüfen', run))], next: async () => { if (!await run()) { toast('Noch nicht alles grün.', true); return false; } if (ech && !sure) { sure = true; toast('ECH ist noch aktiv. Zum Fortfahren trotzdem noch einmal drücken.', true); return false; } } };
  };

  const router = () => {
    const box = el('div'), sel = pick('Wer verteilt bei dir die DNS-Adressen?', ROUTERS, w.router || 'unifi'), pairs = () => el('div', '', ...both().map((n) => el('p', '', code(n), ' → ', code(w.ip))));
    const guard = ['In der FRITZ!Box unter ', el('b', '', 'Heimnetz → Netzwerk → Netzwerkeinstellungen → IPv4-Einstellungen'), ' bei „Lokaler DNS-Server“ die IP-Adresse von AdGuard Home eintragen. Bei IPv6 ebenso, sonst fragen manche Geräte daran vorbei.'];
    const rewrite = [['In AdGuard Home unter ', el('b', '', 'Filter → DNS-Umschreibungen'), ' diese Einträge anlegen:', pairs()], w.weg === 'cloudflare' && ['In den DNS-Einstellungen von AdGuard Home das Sperren von HTTPS-Einträgen einschalten, falls vorhanden.']].filter(Boolean);
    const text = { unifi: () => [steps(['In UniFi Network unter ', el('b', '', 'Einstellungen → Richtlinientabelle → Neue Richtlinie → DNS'), ' öffnen (ältere Versionen: Policy Engine → DNS).'], ['Je Adresse einen Eintrag vom Typ ', el('b', '', 'Host (A)'), ' anlegen:', pairs()])],
      fritz: () => [P('Die FRITZ!Box kann selbst keine eigenen DNS-Einträge anlegen. Als Ausweg übernimmt das die App AdGuard Home in Home Assistant:'), steps(['Die App ', el('b', '', 'AdGuard Home'), ' installieren und starten.'], ...rewrite, guard), P('Ist Home Assistant aus, funktioniert dann auch die Namensauflösung im Heimnetz nicht.', 'mu')],
      adguard: () => [steps(...rewrite)], pihole: () => [steps(['In Pi-hole unter den Einstellungen für lokale DNS-Einträge anlegen:', pairs()])],
      sense: () => [steps(['Unter ', el('b', '', 'Services → Unbound DNS bzw. DNS Resolver → Host Overrides'), ' anlegen:', pairs()])],
      omada: () => [steps(['Im Omada Controller unter LAN DNS anlegen:', pairs()])],
      andere: () => [P('Suche im Router nach „lokale DNS-Einträge“, „Host-Einträge“ oder „statisches DNS“ und lege an:'), pairs(), P('Gibt es das nicht, geht es mit diesem Router allein nicht. Der Ausweg ist AdGuard Home oder Pi-hole im Heimnetz, das der Router als DNS-Server verteilt.')] };
    const show = () => box.replaceChildren(...text[sel.input.value]()); sel.input.onchange = show; show();
    return { title: 'Router umstellen', body: [sel, box], next: async () => { await save({ router: sel.input.value }); w.router = sel.input.value; }, text: 'Einträge sind angelegt' };
  };

  const done = () => {
    const list = el('div'), run = async () => { list.replaceChildren(P('Prüfe …', 'mu')); try { results(list, await post({ aktion: 'pruefen' })); } catch (e) { list.replaceChildren(P(e.message)); } }; run();
    return { title: 'Ergebnis', body: [list, el('div', 'chips', chip('Noch einmal prüfen', run)), w.jd && el('p', '', 'Gegenprobe: im WLAN ', link(w.jd, 'https://' + w.jd + '/verwaltung'), ' öffnen. Unter „Zuhause direkt“ steht, welchen Weg die Seite gerade nimmt.'), el('b', '', 'Wenn etwas nicht geht'), steps(
      ...(w.weg === 'cloudflare' ? [['Chrome oder Edge meldet ', code('ERR_ECH_FALLBACK_CERTIFICATE_INVALID'), ', oder die Seite lädt gar nicht: Cloudflare verteilt noch ECH-Schlüssel. Zurück zum Schritt „Prüfen“, dort steht, was hilft. Bis dahin die Einträge im Router pausieren.']] : []),
      'Ein Gerät nimmt weiter den Umweg: dort „Privates DNS“ oder „Sicheres DNS“ ausschalten oder WLAN einmal trennen. Es funktioniert auch so, nur nicht direkt.', 'Rückgängig machen: die Einträge im Router löschen. Dann läuft alles wie vorher.')] };
  };

  const stop = () => ({ nabu: { title: 'Umleiten geht hier nicht', body: [P('Die Adresse von Nabu Casa gehört dem Anbieter. Dafür kann Home Assistant zuhause kein eigenes Zertifikat bekommen.'), P('Trotzdem direkt geht es so:'), steps(['In der Home-Assistant-App unter ', el('b', '', 'Einstellungen → Begleit-App → Server'), ' die Heimnetz-Adresse und den Namen des WLANs eintragen. Sie wechselt dann von selbst.'], ['Für JDownloader zuhause ', code('http://' + (w.ip || '192.168.1.10') + ':9667'), ' nutzen.'], 'Unterwegs erreichst du JDownloader über die Seitenleiste von Home Assistant. Diese Webseite und die Erweiterung brauchen dafür eine eigene Domain, z. B. mit Cloudflare Tunnel.')] },
    vpn: { title: 'Nicht nötig', body: [P('Mit VPN bist du auch unterwegs im Heimnetz. Nutze einfach überall die Heimnetz-Adresse:'), el('p', '', code('http://' + (w.ip || '192.168.1.10') + ':9667')), P('Es gibt keinen Umweg, den man abkürzen könnte. Adressen, die auf ts.net enden, lassen sich nicht umleiten.', 'mu')] },
    keiner: { title: 'Nicht nötig', body: [P('Ohne Fernzugang läuft schon alles direkt im Heimnetz:'), el('p', '', code('http://' + (w.ip || '192.168.1.10') + ':9667'))] } })[w.weg];

  if (!$('p-way').open) $('p-way').showModal(); go(0);
}
