#!/usr/bin/env python3
"""Link-Bruecke: nimmt Links aus dem Heimnetz an und reicht sie an JDownloader weiter.

/api/*            nur mit Kopplungscode; jeder Benutzer hat seinen eigenen (siehe benutzer.py, besitz.py)
/jd/*, /          Oberflaeche und Startseite, nur nach Anmeldung mit Home Assistant (siehe anmeldung.py)
/api/ping         beweist der Erweiterung, dass sie mit der richtigen Bruecke spricht
/api/waechter     Links regelmaessig auf neue Dateien pruefen (siehe waechter.py)
/flash/*, jdcheck klassisches Click'n'Load ohne Code, nur im Heimnetz; JDownloader fragt je Webseite nach
"""
import hashlib, hmac, html, io, ipaddress, json, os, re, socket, sys, threading, time, zipfile
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import ablage
import anmeldung
import benutzer
import besitz
import captcha
import hintergrund
import listen
import freigaben
import heimweg
import traffic
import ordner
import uebersicht
import verwaltung
import waechter

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("LB_PORT", "9667"))
JD = ("127.0.0.1", int(os.environ.get("LB_JD_PORT", "9666")))
OPTIONS = Path(os.environ.get("LB_OPTIONS", "/data/options.json"))
WAIT = float(os.environ.get("LB_WAIT", "15"))
MAX_BODY = 8 * 1024 * 1024
MAX_FAILS, FAIL_WINDOW = 10, 600  # Fehlversuche je Absender in Sekunden
# Muss zum Eintrag in 56-ha-options.sh passen.
TRUSTED = "jdownloader-webui.local"
NATIVE = {"/jdcheck.js", "/jdcheckjson", "/crossdomain.xml", "/flash", "/flash/",
          "/flash/add", "/flash/addcrypted", "/flash/addcrypted2"}


# Lief unter dieser Adresse frueher direkt die klassische Oberflaeche, sitzt deren Hintergrunddienst noch im Browser und faengt
# diese Seiten ab. Der Browser fragt hier nach einer neuen Fassung. Diese raeumt auf und meldet sich ab.
OLD_WORKER = """self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith('gui-shell')) await caches.delete(k);
  await self.registration.unregister();
  for (const c of await self.clients.matchAll({ type: 'window' })) c.navigate(c.url).catch(() => {});
})()));
"""


def native_enabled():
    try:
        return bool(json.loads(OPTIONS.read_text()).get("click_n_load", True))
    except (OSError, ValueError):
        return True


def host_of(value):
    try:
        return (urlsplit(value).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def forbidden_source(value):
    """Quellen, denen JDownloader ohne Rueckfrage traut, duerfen nicht von aussen kommen."""
    h = host_of(value)
    return (h == TRUSTED or h.endswith("." + TRUSTED) or h == "localhost" or h.startswith("127.")
            or h in ("::1", "0.0.0.0") or TRUSTED in (value or "").lower()
            or "/flashgot" in (value or "").lower())


def to_jd(method, path, body=None, headers=None):
    c = http.client.HTTPConnection(*JD, timeout=WAIT)
    try:
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        return r.status, r.getheader("Content-Type", "text/html"), r.read(MAX_BODY)
    finally:
        c.close()


def clean_links(value):
    if isinstance(value, str):
        value = re.split(r"\s+", value)
    out = []
    for u in value if isinstance(value, list) else []:
        if isinstance(u, str) and re.match(r"(?i)^(https?|ftp|magnet):\S+$", u.strip()) and u.strip() not in out:
            out.append(u.strip())
    return out


def is_local_name(host):
    """IP aus privatem Netz, localhost, *.local oder Name ohne Punkt."""
    try:
        name = (urlsplit("//" + (host or "")).hostname or "").lower()
    except ValueError:
        return False
    try:
        ip = ipaddress.ip_address(name)
        return ip.is_private or ip.is_loopback
    except ValueError:
        return bool(name) and ("." not in name or name.endswith(".local"))


class FailLimit:
    def __init__(self):
        self.lock, self.fails = threading.Lock(), {}

    def recent(self, who):
        now = time.monotonic()
        return [t for t in self.fails.get(who, []) if now - t < FAIL_WINDOW]

    def blocked(self, who):
        with self.lock:
            return len(self.recent(who)) >= MAX_FAILS

    def add(self, who):
        with self.lock:
            if len(self.fails) > 2000:
                self.fails = {k: v for k in list(self.fails) if (v := self.recent(k))}
                if len(self.fails) > 2000:
                    self.fails.clear()
            self.fails[who] = self.recent(who) + [time.monotonic()]


class Handler(BaseHTTPRequestHandler):
    server_version = "LinkBruecke"
    sys_version = ""
    timeout = 60

    def log_message(self, fmt, *args):  # keine Links ins Protokoll
        pass

    def send(self, status, data, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(data, (dict, list)):
            data = json.dumps(data, ensure_ascii=False)
        if isinstance(data, str):
            data = data.encode()
        try:
            self._send(status, data, ctype, extra)
        except ConnectionError:  # Browser hat nicht mehr gewartet
            self.close_connection = True

    def _send(self, status, data, ctype, extra):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        start = anmeldung.start_url() if ctype.startswith("text/html") else ""
        if start and re.fullmatch(r"https?://[\w.:-]+", start):
            self.send_header("Content-Security-Policy", f"frame-ancestors 'self' {start}")
        else:
            self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0 or n > MAX_BODY:
            self.close_connection = True
            return None
        return self.rfile.read(n)

    def external(self):
        """Kam die Anfrage ueber Tunnel/Proxy oder einen oeffentlichen Namen? Im Zweifel ja."""
        proxied = any(self.headers.get(h) for h in ("Cf-Connecting-Ip", "Cf-Ray", "X-Forwarded-For", "Forwarded"))
        return proxied or not is_local_name(self.headers.get("Host"))

    def who(self):
        """Benutzer zum mitgeschickten Kopplungscode; None bei falschem Code oder zu vielen Versuchen."""
        sender = self.headers.get("Cf-Connecting-Ip") or self.headers.get("X-Real-Ip") or self.client_address[0]
        if self.server.limit.blocked(sender):
            return None, 429, "Zu viele falsche Codes. Bitte in 10 Minuten erneut versuchen."
        me = self.server.users.by_code(self.headers.get("X-Kopplungscode") or "")
        if me:
            return me, 200, ""
        self.server.limit.add(sender)
        return None, 401, "Kopplungscode stimmt nicht."

    def authorized(self):
        """Prueft den Code und beantwortet die Anfrage bei Fehler gleich selbst."""
        me, status, text = self.who()
        if not me:
            self.close_connection = True
            self.send(status, {"ok": False, "meldung": text})
        return me

    def base(self):
        host = self.headers.get("Host") or ""
        return ("https://" if self.external() else "http://") + host

    def redirect(self, target, *cookies):
        self.send_response(303)
        self.send_header("Location", target)
        secure = "; Secure" if self.external() else ""
        for name, value, age in cookies:
            self.send_header("Set-Cookie", f"{name}={value}; Path=/; Max-Age={age}; HttpOnly; SameSite=Lax{secure}")
        for k, v in (("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"), ("Content-Length", "0")):
            self.send_header(k, v)
        self.end_headers()

    def signed_in(self):
        """Mit Home Assistant angemeldeter Benutzer oder None."""
        return self.server.users.by_id(self.server.login.user_id(self.headers)) if anmeldung.ha_url() else None

    def ask_login(self, wanted):
        target, state = self.server.login.start(self.base(), wanted)
        self.redirect(target, (anmeldung.STATE, state, 600))

    def start_card(self):
        """Fuer RAIDPool Start und RAIDPool OS: Wer einen gueltigen Zugang zu Home Assistant vorzeigt, bekommt eine Einmal-Karte fuer genau diesen Benutzer.
        Ob der Zugang gilt, entscheidet Home Assistant. Fehlversuche werden wie beim Kopplungscode gebremst."""
        self.close_connection = True
        sender = self.headers.get("Cf-Connecting-Ip") or self.headers.get("X-Real-Ip") or self.client_address[0]
        access = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
        if not anmeldung.start_url() or not anmeldung.ha_url() or not re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", access):
            return self.send(404, {"ok": False, "meldung": "Nicht gefunden."})
        if self.server.limit.blocked(sender):
            return self.send(429, {"ok": False, "meldung": "Zu viele Versuche."})
        try:
            card, user = self.server.login.by_start(access)
        except anmeldung.LoginError as e:
            self.server.limit.add(sender)
            return self.send(403, {"ok": False, "meldung": str(e)})
        self.server.users.signed_in(user["id"], user["name"], user["admin"])
        return self.send(200, {"ok": True, "karte": card})

    def frame_login(self):
        """In der Startseite eingebettet laesst sich Home Assistant nicht oeffnen. Die Anmeldung laeuft in einem eigenen Tab."""
        page = ('<!doctype html><html lang="de" data-rahmenlos><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                '<title>JDownloader</title><link rel="stylesheet" href="/design.css"><script src="/design.js"></script>'
                '<body style="display:grid;place-items:center;text-align:center"><div><h1>JDownloader</h1>'
                '<p class="mu" style="margin:10px 0 22px">Melde dich einmal mit deinem Home-Assistant-Konto an.</p>'
                '<a class="cta" href="/" target="_blank" rel="opener">Anmelden</a></div>'
                "<script>addEventListener('focus',()=>location.reload());document.addEventListener('visibilitychange',()=>{if(!document.hidden)location.reload()})</script></body></html>")
        self.send(200, page, "text/html; charset=utf-8")

    def notice(self, status, text):
        page = ('<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                '<title>JDownloader</title><style>:root{color-scheme:light dark}body{font:17px/1.5 system-ui;max-width:32rem;'
                f'margin:20vh auto;padding:0 1rem}}</style><p>{html.escape(text)}</p><p><a href="/">Zur Startseite</a></p></html>')
        self.send(status, page, "text/html; charset=utf-8")

    def surface(self):
        """JDownloader-Oberflaeche, nur nach Anmeldung mit Home Assistant."""
        if not anmeldung.ha_url():
            return self.notice(403, "Für die Oberfläche bitte zuerst in den App-Optionen die Adresse von Home Assistant (ha_url) eintragen.")
        websocket = (self.headers.get("Upgrade") or "").lower() == "websocket"
        me = self.signed_in()
        if me and not me.surface:
            self.close_connection = True
            return self.notice(403, "Die JDownloader-Oberfläche ist für dich nicht freigeschaltet. Ein Administrator kann das unter Verwaltung → Benutzer ändern.")
        if not me:
            self.close_connection = True
            if websocket or self.command != "GET" or urlsplit(self.path).path != "/jd/":
                return self.send(401, "Nicht angemeldet.", "text/plain; charset=utf-8")
            return self.ask_login("/jd/")
        if (websocket or self.command == "POST") and not anmeldung.same_origin(self.headers):
            self.close_connection = True
            return self.send(403, "Nicht erlaubt.", "text/plain; charset=utf-8")
        body = self.body() if self.command == "POST" else None
        started = False
        try:
            if websocket:
                started = True
                return anmeldung.tunnel(self, self.path[3:], lambda: getattr(self.server.users.by_id(me.id), "surface", False))
            return anmeldung.proxy(self, self.path[3:], body)
        except (OSError, http.client.HTTPException):
            self.close_connection = True
            if not started and not getattr(self, "_headers_buffer", None):
                try:
                    self.notice(503, "Die JDownloader-Oberfläche antwortet gerade nicht. Bitte gleich noch einmal versuchen.")
                except OSError:
                    pass

    def do_OPTIONS(self):
        if urlsplit(self.path).path in NATIVE and native_enabled() and not self.external():
            return self.send(204, b"", extra={
                "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET, POST",
                "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Allow-Private-Network": "true"})
        self.send(404, {"ok": False})

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in NATIVE:
            return self.native("GET")
        if path == "/service-worker.js":
            return self.send(200, OLD_WORKER, "text/javascript; charset=utf-8")
        if path == "/jd":
            return self.redirect("/jd/")
        if path.startswith("/jd/"):
            return self.surface()
        if path == "/anmeldung":
            if not anmeldung.ha_url():
                return self.redirect("/")
            q = parse_qs(urlsplit(self.path).query)
            try:
                session, page, user = self.server.login.finish(
                    self.base(), self.headers, q.get("code", [""])[0], q.get("state", [""])[0])
            except anmeldung.LoginError as e:
                return self.notice(403, str(e))
            self.server.users.signed_in(user["id"], user["name"], user["admin"])
            me = self.server.users.by_id(user["id"])
            if page == "/jd/" and not (me and me.surface) or page == "/waechter" and not user["admin"]:
                page = "/"
            return self.redirect(page, (anmeldung.COOKIE, session, anmeldung.DAYS * 86400), (anmeldung.STATE, "", 0))
        if path == "/von-start":   # RAIDPool Start hat seinen Benutzer schon angemeldet
            q = parse_qs(urlsplit(self.path).query)
            own = self.headers.get("Sec-Fetch-Site") in ("same-site", "same-origin")
            card = q.pop("karte", [""])[0]
            session = self.server.login.use_card(card) if own and anmeldung.start_url() else None
            to = "/?" + urlencode({k: v[0] for k, v in q.items()})
            return self.redirect(to, *([(anmeldung.COOKIE, session, anmeldung.DAYS * 86400)] if session else []))
        if path == "/abmelden":
            return self._logout()
        if path == "/api/ich":
            me = self.signed_in()
            answer = {"angemeldet": bool(me), "anmeldung": bool(anmeldung.ha_url()), "code": self.server.users.code_of(me) if me else ""}
            if not me and self.headers.get("X-Kopplungscode"):
                me = self.who()[0]
            if me:
                answer.update(name=me.name, admin=me.admin, id=me.id, ordner=me.base(), oberflaeche=me.surface)
            return self.send(200, answer)
        if path in ("/", "/waechter", "/listen", "/verwaltung") and anmeldung.ha_url() and not self.signed_in():
            if self.headers.get("Sec-Fetch-Dest") == "iframe" and anmeldung.start_url():
                return self.frame_login()
            return self.ask_login(path)
        if path == "/waechter" and anmeldung.ha_url() and not self.signed_in().admin:
            return self.notice(403, "Den Link-Wächter können nur Administratoren öffnen.")
        if path in ("/", "/senden", "/waechter", "/listen", "/verwaltung"):
            page = "index.html" if path == "/" else path[1:] + ".html"
            return self.send(200, (HERE / page).read_bytes(), "text/html; charset=utf-8")
        if path in ("/design.css", "/design.js", "/app.js", "/teile.js", "/captcha.js", "/heimweg.js"):
            kind = "text/css" if path.endswith("css") else "text/javascript"
            return self.send(200, (HERE / ("extension" if path == "/captcha.js" else "") / path[1:]).read_bytes(), kind + "; charset=utf-8")
        if path == "/erweiterung.zip":
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                # design.css und design.js der Webseite kommen mit hinein, damit die Fenster gleich aussehen
                for f in [*sorted((HERE / "extension").iterdir()), HERE / "design.css", HERE / "design.js"]:
                    z.write(f, "jdownloader-link-bruecke/" + f.name)
            return self.send(200, buf.getvalue(), "application/zip", {
                "Content-Disposition": 'attachment; filename="jdownloader-link-bruecke.zip"'})
        if path == "/api/ping":
            nonce = parse_qs(urlsplit(self.path).query).get("n", [""])[0]
            if not re.fullmatch(r"[0-9a-f]{32}", nonce):
                return self.send(400, {"ok": False})
            proofs = [hmac.new(c.encode(), b"ping:" + nonce.encode(), hashlib.sha256).hexdigest() for c in self.server.users.codes()]
            return self.send(200, {"ok": True, "beweis": proofs[0], "beweise": proofs})
        q = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
        art, package, everything, owners = q.get("art", ""), q.get("paket", ""), q.get("alle") == "1", self.server.owners
        reads = {
            "/api/liste": lambda me: listen.packages(art, owners, me, everything),
            "/api/dateien": lambda me: listen.files(art, package, owners, me, everything, q.get("vorschlag") == "1"),
            "/api/archive": lambda me: listen.archives(art, package, owners, me, everything),
            "/api/varianten": lambda me: listen.variants(q.get("datei", ""), owners, me, everything),
            "/api/ordner": lambda me: ordner.browse(me, q.get("pfad", "")) if q.get("blaettern") == "1" else ordner.children(me, q["pfad"]) if q.get("pfad") else ordner.listing(me),
            "/api/captcha": lambda me: captcha.detail(q["id"], owners, me) if q.get("id") else captcha.listing(owners, me, everything),
            "/api/uebersicht": lambda me: self.server.overview.notices(owners, me, everything) if q.get("nur") == "davor" else self.server.overview.data(owners, me, everything),
            "/api/traffic": lambda me: self.server.traffic.data(me),
            "/api/design": lambda me: hintergrund.design(),
            "/api/verwaltung": lambda me: verwaltung.read(q.get("teil"), self.server, me),
            "/api/heimweg": lambda me: heimweg.read(self, me),
            "/api/waechter": lambda me: me.need_admin() or self.server.watcher.listing(),
            "/api/waechter/vorschlaege": lambda me: me.need_admin() or {"ok": True, "links": self.server.watcher.suggestions()},
        }
        if path in reads:
            me = self.authorized()
            return me and self.answer(lambda: reads[path](me))
        if path == "/api/status":
            if not self.authorized():
                return
            try:
                to_jd("GET", "/jdcheck.js")
                return self.send(200, {"ok": True, "meldung": "Verbunden, JDownloader läuft."})
            except (OSError, http.client.HTTPException):
                return self.send(503, {"ok": False, "meldung": "Code stimmt, aber JDownloader antwortet noch nicht."})
        self.send(404, {"ok": False, "meldung": "Nicht gefunden."})

    do_HEAD = do_GET

    def _logout(self):
        self.send(200, '<!doctype html><html lang="de"><meta charset="utf-8"><title>Abgemeldet</title><p>Abgemeldet. <a href="/">Wieder anmelden</a></p></html>',
                  "text/html; charset=utf-8", {"Set-Cookie": f"{anmeldung.COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"})

    def do_POST(self):
        path = urlsplit(self.path).path
        if path in NATIVE:
            return self.native("POST")
        if path.startswith("/jd/"):
            return self.surface()
        if path == "/api/startkarte":
            return self.start_card()
        if path not in ("/api/add", "/api/cnl", "/api/waechter", "/api/uebersicht", "/api/liste", "/api/ordner", "/api/captcha", "/api/verwaltung", "/api/traffic", "/api/heimweg"):
            self.close_connection = True
            return self.send(404, {"ok": False, "meldung": "Nicht gefunden."})
        me = self.authorized()
        if not me:
            return
        raw = self.body()
        try:
            data = json.loads(raw or b"")
            assert isinstance(data, dict)
        except (ValueError, AssertionError):
            return self.send(400, {"ok": False, "meldung": "Ungültige Anfrage."})
        everything, owners = parse_qs(urlsplit(self.path).query).get("alle") == ["1"], self.server.owners
        w = self.server.watcher
        guard = {"speichern": lambda: w.store(data), "loeschen": lambda: w.delete(data.get("id")), "pruefen": lambda: w.check_now(data.get("id"))}
        acts = {
            "/api/liste": lambda: listen.act(data, owners, me, everything, self.server.filing),
            "/api/ordner": lambda: ordner.favorite(me, data),
            "/api/captcha": lambda: captcha.act(data, owners, me),
            "/api/uebersicht": lambda: self.server.overview.act(data, owners, me, everything),
            "/api/traffic": lambda: self.server.traffic.refresh(me),
            "/api/verwaltung": lambda: verwaltung.act(data, self.server, me),
            "/api/heimweg": lambda: heimweg.act(data, self, me),
            "/api/waechter": lambda: me.need_admin() or guard[str(data.get("aktion"))](),
        }
        if path in acts:
            if path == "/api/waechter" and str(data.get("aktion")) not in guard:
                return self.send(400, {"ok": False, "meldung": "Ungültige Anfrage."})

            def run():
                result = acts[path]()
                return {"ok": True, **(result if isinstance(result, dict) else {"meldung": result})}
            return self.answer(run)
        links = None
        if path == "/api/add":
            links = clean_links(data.get("urls"))
            if not links:
                return self.send(400, {"ok": False, "meldung": "Keine Links gefunden."})
        elif not isinstance(data.get("crypted"), str) or not data["crypted"].strip():
            return self.send(400, {"ok": False, "meldung": "Click'n'Load-Daten unvollständig."})
        self.answer(lambda: {"ok": True, "meldung": listen.add(data, links, owners, me)})

    def answer(self, action):
        try:
            return self.send(200, action())
        except benutzer.Forbidden as e:
            return self.send(403, {"ok": False, "meldung": str(e)})
        except waechter.WatchError as e:
            return self.send(400, {"ok": False, "meldung": str(e)})
        except waechter.Unreachable:
            return self.send(503, {"ok": False, "meldung": "JDownloader antwortet nicht. Läuft er schon?"})
        except OSError:
            return self.send(500, {"ok": False, "meldung": "Speichern fehlgeschlagen."})

    def native(self, method):
        raw = self.body() if method == "POST" else None
        if self.external() or not native_enabled():
            return self.send(403, "failed\r\n", "text/plain")
        if method == "POST" and raw is None:
            return self.send(413, "failed\r\n", "text/plain")
        referer = self.headers.get("Referer")
        params = parse_qs(urlsplit(self.path).query)
        try:
            form = parse_qs((raw or b"").decode("utf-8", "replace"))
        except ValueError:
            return self.send(400, "failed\r\n", "text/plain")
        sources = [referer or ""] + params.get("source", []) + form.get("source", [])
        if any(forbidden_source(s) for s in sources if s):
            return self.send(403, "failed\r\n", "text/plain")
        headers = {"User-Agent": self.headers.get("User-Agent", "Browser")}
        if referer:
            headers["Referer"] = referer
        if method == "POST":
            headers["Content-Type"] = self.headers.get("Content-Type", "application/x-www-form-urlencoded")
        cors = {"Access-Control-Allow-Origin": "*"}
        try:
            status, ctype, answer = to_jd(method, self.path, raw, headers)
        except socket.timeout:
            return self.send(200, "success\r\n", "text/plain", cors)  # wartet auf Erlaubnis in JDownloader
        except (OSError, http.client.HTTPException):
            return self.send(503, "failed\r\n", "text/plain", cors)
        if urlsplit(self.path).path == "/jdcheck.js":
            ctype = "text/javascript"
        self.send(status, answer, ctype, cors)


def main():
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    srv.daemon_threads = True
    srv.users = benutzer.Users()
    freigaben.ask()
    srv.owners = besitz.Owners(srv.users)
    srv.limit = FailLimit()
    srv.login = anmeldung.Login()
    srv.watcher = waechter.start()
    srv.overview = uebersicht.Overview()
    srv.filing = ablage.Filing(srv.users, srv.owners, srv.watcher)
    srv.traffic = traffic.Traffic()
    srv.background = hintergrund.Background(srv.users, srv.owners, srv.filing, srv.traffic)
    print(f"Link-Bruecke bereit auf Port {PORT}. Kopplungscode: {srv.users.code}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
