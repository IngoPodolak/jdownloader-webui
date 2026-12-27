"""Assistent "Zuhause direkt": die Adressen von unterwegs zuhause ohne Umweg ueber das Internet nutzen.

Die App aendert weder den Router noch andere Apps. Sie fragt ab, wie der Fernzugang laeuft, liefert dazu passende
Einstellungen zum Kopieren, legt auf Wunsch die Datei fuer den NGINX-Verteiler an und prueft das Ergebnis.
Zugangsdaten (z. B. das Token des DNS-Anbieters) werden hier nie abgefragt.
"""
import http.client, ipaddress, json, os, re, secrets, socket, ssl
import hashlib, hmac
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import anmeldung
import hintergrund
from benutzer import write
from waechter import WatchError

FILE = Path(os.environ.get("LB_HOME_WAY", "/config/linkbruecke_heimweg.json"))
CONF = Path(os.environ.get("LB_PROXY_CONF", "/share/nginx_proxy/jdownloader.conf"))
PORT = int(os.environ.get("LB_TLS_PORT", "443"))
INSIDE = ipaddress.ip_network("172.30.32.0/23")  # Netz der Apps in Home Assistant, von Geraeten aus nicht erreichbar
MARK = "# Von der App JDownloader 2 (Web-Oberflaeche) angelegt."
WAYS = ("cloudflare", "domain", "proxy", "nabu", "vpn", "keiner")
ROUTERS = ("unifi", "fritz", "adguard", "pihole", "sense", "omada", "andere")
NAME = re.compile(r"(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]")
# Adressen, die dem Anbieter gehoeren: dafuer bekommt niemand sonst ein Zertifikat
FOREIGN = (".ui.nabu.casa", ".ts.net", ".trycloudflare.com")


def _load():
    try:
        d = json.loads(FILE.read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _name(value, what, empty=False):
    value = str(value or "").strip().lower()
    value = (urlsplit(value).hostname or "") if "://" in value else value.split("/")[0]
    if not value and empty:
        return ""
    if not NAME.fullmatch(value) or value.endswith((".local", ".internal", ".home.arpa")):
        raise WatchError(f"{what}: Bitte die Adresse von unterwegs eintragen, z. B. ha.example.com.")
    if value.endswith(FOREIGN):
        raise WatchError(f"{what}: Diese Adresse gehört dem Anbieter und lässt sich zuhause nicht umleiten.")
    return value


def _address(value):
    try:
        ip = ipaddress.ip_address(str(value or "").strip())
        if ip.version == 4 and ip.is_private and not (ip.is_loopback or ip.is_link_local or ip.is_unspecified):
            return str(ip)
    except ValueError:
        pass
    raise WatchError("Bitte die feste IP-Adresse im Heimnetz eintragen, z. B. 192.168.1.10.")


def _target(value, name):
    """Ziel einer weiteren Adresse: nur http(s) mit Heimnetz-Adresse oder App-Name in Home Assistant, ohne Pfad."""
    try:
        value = str(value or "").strip().lower().rstrip("/")
        u = urlsplit(value if "://" in value else "http://" + value)
        host, port = u.hostname or "", u.port
    except ValueError:
        host, u, port = "", None, None
    if u and u.scheme in ("http", "https") and not (u.path or u.query or u.fragment or u.username or u.password):
        if re.fullmatch(r"[a-z0-9-]{1,63}\.local\.hass\.io", host):
            return f"{u.scheme}://{host}:{port or (443 if u.scheme == 'https' else 80)}"
        try:
            return f"{u.scheme}://{_address(host)}:{port or (443 if u.scheme == 'https' else 80)}"
        except WatchError:
            pass
    raise WatchError(f"{name}: Als Ziel bitte eine Adresse im Heimnetz eintragen, z. B. http://192.168.1.10:32400.")


def _others(value, taken):
    if not isinstance(value, list) or len(value) > 40:
        raise WatchError("Höchstens 40 weitere Adressen.")
    out = []
    for e in value:
        if not isinstance(e, dict) or not (str(e.get("name") or "").strip() or str(e.get("ziel") or "").strip()):
            continue
        name = _name(e.get("name"), "Weitere Adresse")
        if name in taken:
            raise WatchError(f"{name} ist doppelt eingetragen.")
        taken.add(name)
        out.append({"name": name, "ziel": _target(e.get("ziel"), name)})
    return out


def _own_ip(host):
    """Vorschlag: Adresse, ueber die gerade zugegriffen wird, sonst die interne Adresse von Home Assistant."""
    found = [host]
    try:
        found.append((hintergrund.core("GET", "/config") or {}).get("internal_url") or "")
    except WatchError:
        pass
    for f in found:
        try:
            ip = _address(urlsplit(f if "://" in f else "//" + f).hostname)
            if ipaddress.ip_address(ip) not in INSIDE:
                return ip
        except (WatchError, ValueError):
            pass
    return ""


def route(handler):
    """Auf welchem Weg kam dieser Seitenaufruf an?"""
    h = handler.headers
    if h.get("Cf-Ray") or h.get("Cf-Connecting-Ip"):
        return "cloudflare"
    if not handler.external():
        return "heim"
    try:
        return "direkt" if ipaddress.ip_address((h.get("X-Forwarded-For") or "").split(",")[0].strip()).is_private else "fern"
    except ValueError:
        return "fern"


def _conf_state():
    try:
        return "eigen" if CONF.read_text().startswith(MARK) else "fremd"
    except FileNotFoundError:
        return ""
    except (OSError, ValueError):
        return "fremd"


def read(handler, me):
    me.need_admin()
    d, host = _load(), handler.headers.get("Host") or ""
    ha = urlsplit(anmeldung.ha_url()).hostname or ""
    here = (urlsplit("//" + host).hostname or "") if handler.external() else ""
    usable = lambda n: n if NAME.fullmatch(n) else ""
    return {"ok": True, "weg": d.get("weg", ""), "ha": d.get("ha") or usable(ha), "jd": d["jd"] if "jd" in d else usable(here),
            "weitere": d.get("weitere") or [], "ip": d.get("ip") or _own_ip(host), "router": d.get("router", ""), "datei": _conf_state(), "pfad": str(CONF), "jetzt": route(handler)}


def _own_target():
    target = os.environ.get("LB_PROXY_TARGET", "")
    if not target:
        own = socket.gethostname().lower()
        if not re.fullmatch(r"[a-z0-9-]{1,63}", own):
            raise WatchError("Der Name dieser App im Netz von Home Assistant ist unbekannt.")
        target = own + ".local.hass.io:9667"
    return "http://" + target


def conf(entries):
    # Ziel als Variable: ist diese App gerade aus, startet der Verteiler trotzdem und Home Assistant bleibt erreichbar
    return f"""{MARK}
# Wird im Assistenten "Zuhause direkt" erneuert oder entfernt.
""" + "".join(_server(e["name"], e["ziel"]) for e in entries)


def _server(name, target):
    return f"""
server {{
    server_name {name};
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    ssl_certificate /ssl/fullchain.pem;
    ssl_certificate_key /ssl/privkey.pem;
    client_max_body_size 0;
    proxy_buffering off;

    location / {{
        resolver 172.30.32.3 valid=30s ipv6=off;
        set $ziel {target};
        proxy_pass $ziel;
        proxy_http_version 1.1;
        proxy_read_timeout 3600s;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header Cf-Connecting-Ip "";
        proxy_set_header Cf-Ray "";
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
    }}
}}
"""


def _save(data):
    way, router, d = data.get("weg"), data.get("router") or "", _load()
    if way not in WAYS or router and router not in ROUTERS:
        raise WatchError("Bitte eine der Möglichkeiten wählen.")
    d.update(weg=way)
    if router:
        d["router"] = router
    if "ha" in data:
        ha, jd = _name(data["ha"], "Home Assistant"), _name(data.get("jd"), "JDownloader", empty=True)
        if ha == jd:
            raise WatchError("Beide brauchen eine eigene Adresse, z. B. ha.example.com und jd.example.com.")
        more = _others(data["weitere"], {ha, jd}) if "weitere" in data else d.get("weitere") or []
        d.update(ha=ha, jd=jd, ip=_address(data.get("ip")), weitere=more)
    write(FILE, json.dumps(d, ensure_ascii=False, indent=1))


def _get(ip, name, path):
    """Seite ueber die Heimnetz-Adresse holen und dabei das Zertifikat fuer den Namen pruefen."""
    with socket.create_connection((ip, PORT), timeout=6) as raw:
        with ssl.create_default_context(cafile=os.environ.get("LB_CA")).wrap_socket(raw, server_hostname=name) as s:
            s.sendall(f"GET {path} HTTP/1.1\r\nHost: {name}\r\nUser-Agent: JDownloader-Assistent\r\nConnection: close\r\n\r\n".encode())
            r = http.client.HTTPResponse(s)
            r.begin()
            return r.status, r.read(200_000)


def _probe(ip, name, path, good):
    try:
        status, body = _get(ip, name, path)
    except ssl.SSLCertVerificationError as e:
        return False, "Es antwortet etwas, aber das Zertifikat passt nicht: " + {10: "Es ist abgelaufen.", 62: f"Es gilt nicht für {name}."}.get(e.verify_code, "Browser erkennen es nicht an.")
    except ssl.SSLError:
        return False, "Es antwortet etwas, kennt diese Adresse aber nicht. Bitte die Einstellungen des Verteilers prüfen und ihn neu starten."
    except (OSError, http.client.HTTPException):
        return False, f"Unter {ip} antwortet auf Port {PORT} noch nichts. Läuft der Verteiler?"
    return good(status, body)


def _check_ha(status, body):
    if status == 200:
        return True, "Direkt erreichbar, Zertifikat gültig."
    if status == 400:
        return False, "Zertifikat gültig, aber Home Assistant lehnt den Verteiler ab. Er fehlt noch bei den vertrauenswürdigen Proxys unter Einstellungen → System → Netzwerk → HTTP-Server."
    return False, f"Zertifikat gültig, aber Home Assistant antwortet nicht richtig (Fehler {status})."


def _check_other(status, body):
    if status < 400 or status == 401:
        return True, "Direkt erreichbar, Zertifikat gültig."
    if status in (502, 503, 504):
        return False, "Zertifikat gültig, aber das Ziel antwortet nicht. Läuft die App, stimmt der Port?"
    return False, f"Zertifikat gültig, aber das Ziel lehnt ab (Fehler {status}). Manche Apps müssen die Adresse erst in ihren Einstellungen kennen."


def _lookup(name):
    try:
        return sorted({a[4][0] for a in socket.getaddrinfo(name, 443, socket.AF_INET, socket.SOCK_STREAM)})
    except OSError:
        return []


def _ech(name):
    """Verteilt Cloudflare fuer diesen Namen ECH-Schluessel? Dann lehnen Chrome und Edge den eigenen Verteiler ab. None = unbekannt."""
    u = urlsplit(os.environ.get("LB_DOH", "https://cloudflare-dns.com/dns-query"))
    c = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.hostname, u.port, timeout=6)
    try:
        c.request("GET", f"{u.path}?name={name}&type=HTTPS", headers={"Accept": "application/dns-json"})
        r = c.getresponse()
        answers = json.loads(r.read(200_000)).get("Answer") or [] if r.status == 200 else None
        if answers is None:
            return None
        # manche Antworten kommen als Text (ech=...), manche als rohe Bytes mit dem Namen cloudflare-ech.com
        found = " ".join(str(a.get("data") or "") for a in answers if a.get("type") == 65).lower()
        return "ech=" in found or b"cloudflare-ech.com".hex() in re.sub(r"[^0-9a-f]", "", found)
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return None
    finally:
        c.close()


def check(handler):
    d = _load()
    if not d.get("ha") or not d.get("ip"):
        raise WatchError("Bitte zuerst die Adressen eintragen.")
    ip, out = d["ip"], []
    ok, text = _probe(ip, d["ha"], "/manifest.json", _check_ha)
    out.append({"was": "verteiler", "name": d["ha"], "ok": ok, "text": text})
    if d.get("jd"):
        nonce = secrets.token_hex(16)

        def ours(status, body):
            try:
                proofs = json.loads(body).get("beweise") or []
            except (ValueError, AttributeError):
                proofs = []
            mine = [hmac.new(c.encode(), b"ping:" + nonce.encode(), hashlib.sha256).hexdigest() for c in handler.server.users.codes()]
            if status == 200 and set(proofs) & set(mine):
                return True, "Direkt erreichbar, Zertifikat gültig."
            return False, "Zertifikat gültig, aber dahinter antwortet nicht diese App."
        ok, text = _probe(ip, d["jd"], "/api/ping?n=" + nonce, ours)
        out.append({"was": "verteiler", "name": d["jd"], "ok": ok, "text": text})
    more = [e["name"] for e in d.get("weitere") or []]
    with ThreadPoolExecutor(8) as pool:
        for name, (ok, text) in zip(more, pool.map(lambda n: _probe(ip, n, "/", _check_other), more)):
            out.append({"was": "verteiler", "name": name, "ok": ok, "text": text})
    for name in filter(None, (d["ha"], d.get("jd"), *more)):
        got = _lookup(name)
        out.append({"was": "router", "name": name, "ok": got == [ip], "text": f"Zeigt im Heimnetz auf {ip}." if got == [ip] else
                    "Zeigt noch ins Internet. Nach einer Änderung kann es ein paar Minuten dauern." if got else "Wird im Heimnetz nicht gefunden."})
    if d.get("weg") == "cloudflare":
        hit = [n for n in filter(None, (d["ha"], d.get("jd"))) if _ech(n)]
        if hit:
            out.append({"was": "ech", "name": hit[0], "ok": False, "text": "Cloudflare verteilt für diese Domain ECH-Schlüssel. Damit öffnen Chrome und Edge die umgeleitete Adresse nicht."})
    return {"pruefung": out, "jetzt": route(handler)}


def act(data, handler, me):
    me.need_admin()
    action = data.get("aktion")
    if action == "speichern":
        _save(data)
        return "Gespeichert."
    if action == "pruefen":
        return check(handler)
    if action in ("datei", "datei_weg"):
        if _conf_state() == "fremd":
            raise WatchError(f"{CONF} gibt es schon und stammt nicht von dieser App. Sie bleibt unverändert.")
        if action == "datei_weg":
            CONF.unlink(missing_ok=True)
            return "Datei entfernt. Bitte den Verteiler neu starten."
        d = _load()
        entries = ([{"name": d["jd"], "ziel": _own_target()}] if d.get("jd") else []) + (d.get("weitere") or [])
        if not entries:
            raise WatchError("Bitte zuerst eine Adresse für JDownloader oder eine weitere Adresse eintragen.")
        text = conf(entries)
        CONF.parent.mkdir(parents=True, exist_ok=True)
        tmp = CONF.with_suffix(".neu")
        tmp.write_text(text)
        os.replace(tmp, CONF)
        return "Datei angelegt."
    raise WatchError("Ungültige Anfrage.")
