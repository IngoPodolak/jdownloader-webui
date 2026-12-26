#!/usr/bin/env python3
"""Link-Bruecke: nimmt Links aus dem Heimnetz an und reicht sie an JDownloader weiter.

/api/*            nur mit Kopplungscode (Erweiterung, Lesezeichen)
/jd/*, /          Oberflaeche und Startseite, nur nach Anmeldung mit Home Assistant (siehe anmeldung.py)
/api/ping         beweist der Erweiterung, dass sie mit der richtigen Bruecke spricht
/api/waechter     Links regelmaessig auf neue Dateien pruefen (siehe waechter.py)
/flash/*, jdcheck klassisches Click'n'Load ohne Code, nur im Heimnetz; JDownloader fragt je Webseite nach
"""
import hashlib, hmac, html, io, ipaddress, json, os, re, secrets, socket, sys, threading, time, zipfile
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import anmeldung
import captcha
import listen
import ordner
import uebersicht
import waechter

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("LB_PORT", "9667"))
JD = ("127.0.0.1", int(os.environ.get("LB_JD_PORT", "9666")))
CODE_FILE = Path(os.environ.get("LB_CODE_FILE", "/config/linkbruecke_code"))
OPTIONS = Path(os.environ.get("LB_OPTIONS", "/data/options.json"))
WAIT = float(os.environ.get("LB_WAIT", "15"))
MAX_BODY = 8 * 1024 * 1024
MAX_FAILS, FAIL_WINDOW = 10, 600  # Fehlversuche je Absender in Sekunden
# Muss zum Eintrag in 56-ha-options.sh passen.
TRUSTED = "jdownloader-webui.local"
NATIVE = {"/jdcheck.js", "/jdcheckjson", "/crossdomain.xml", "/flash", "/flash/",
          "/flash/add", "/flash/addcrypted", "/flash/addcrypted2"}


def load_code():
    try:
        code = CODE_FILE.read_text().strip()
        if len(code) >= 12:
            return code
    except OSError:
        pass
    raw = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(16))
    code = "-".join(raw[i:i + 4] for i in range(0, 16, 4))
    fd = os.open(CODE_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(code + "\n")
    return code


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
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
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

    def authorized(self):
        """Prueft den Code und beantwortet die Anfrage bei Fehler gleich selbst."""
        who = self.headers.get("Cf-Connecting-Ip") or self.client_address[0]
        if self.server.limit.blocked(who):
            self.close_connection = True
            self.send(429, {"ok": False, "meldung": "Zu viele falsche Codes. Bitte in 10 Minuten erneut versuchen."})
            return False
        got = (self.headers.get("X-Kopplungscode") or "").strip().lower()
        if hmac.compare_digest(got.encode(), self.server.code.encode()):
            return True
        self.server.limit.add(who)
        self.close_connection = True
        self.send(401, {"ok": False, "meldung": "Kopplungscode stimmt nicht."})
        return False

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
        return bool(anmeldung.ha_url()) and self.server.login.valid(self.headers)

    def ask_login(self, wanted):
        target, state = self.server.login.start(self.base(), wanted)
        self.redirect(target, (anmeldung.STATE, state, 600))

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
        if not self.signed_in():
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
                return anmeldung.tunnel(self, self.path[3:])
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
        if path == "/jd":
            return self.redirect("/jd/")
        if path.startswith("/jd/"):
            return self.surface()
        if path == "/anmeldung":
            if not anmeldung.ha_url():
                return self.redirect("/")
            q = parse_qs(urlsplit(self.path).query)
            try:
                session, page = self.server.login.finish(
                    self.base(), self.headers, q.get("code", [""])[0], q.get("state", [""])[0])
            except anmeldung.LoginError as e:
                return self.notice(403, str(e))
            return self.redirect(page, (anmeldung.COOKIE, session, anmeldung.DAYS * 86400), (anmeldung.STATE, "", 0))
        if path == "/abmelden":
            return self._logout()
        if path == "/api/ich":
            ok = self.signed_in()
            return self.send(200, {"angemeldet": ok, "anmeldung": bool(anmeldung.ha_url()),
                                   "code": self.server.code if ok else ""})
        if path in ("/", "/waechter", "/listen") and anmeldung.ha_url() and not self.signed_in():
            return self.ask_login(path)
        if path in ("/", "/senden", "/waechter", "/listen"):
            page = "index.html" if path == "/" else path[1:] + ".html"
            return self.send(200, (HERE / page).read_bytes(), "text/html; charset=utf-8")
        if path in ("/design.css", "/design.js", "/app.js", "/teile.js", "/captcha.js"):
            kind = "text/css" if path.endswith("css") else "text/javascript"
            return self.send(200, (HERE / ("extension" if path == "/captcha.js" else "") / path[1:]).read_bytes(), kind + "; charset=utf-8")
        if path == "/erweiterung.zip":
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                for f in sorted((HERE / "extension").iterdir()):
                    z.write(f, "jdownloader-link-bruecke/" + f.name)
            return self.send(200, buf.getvalue(), "application/zip", {
                "Content-Disposition": 'attachment; filename="jdownloader-link-bruecke.zip"'})
        if path == "/api/ping":
            nonce = parse_qs(urlsplit(self.path).query).get("n", [""])[0]
            if not re.fullmatch(r"[0-9a-f]{32}", nonce):
                return self.send(400, {"ok": False})
            proof = hmac.new(self.server.code.encode(), b"ping:" + nonce.encode(), hashlib.sha256).hexdigest()
            return self.send(200, {"ok": True, "beweis": proof})
        if path in ("/api/liste", "/api/dateien", "/api/einstellungen", "/api/ordner", "/api/captcha"):
            if not self.authorized():
                return
            q = parse_qs(urlsplit(self.path).query)
            art = q.get("art", [""])[0]
            if path == "/api/captcha":
                return self.watch(lambda w: captcha.detail(q["id"][0]) if q.get("id") else captcha.listing())
            if path == "/api/ordner":
                return self.watch(lambda w: ordner.children(q["pfad"][0]) if q.get("pfad") else ordner.listing())
            if path == "/api/liste":
                return self.watch(lambda w: listen.packages(art))
            if path == "/api/dateien":
                return self.watch(lambda w: listen.files(art, q.get("paket", [""])[0]))
            return self.watch(lambda w: listen.settings())
        if path == "/api/uebersicht":
            if not self.authorized():
                return
            return self.watch(lambda w: self.server.overview.data())
        if path in ("/api/waechter", "/api/waechter/vorschlaege"):
            if not self.authorized():
                return
            if path == "/api/waechter":
                return self.send(200, self.server.watcher.listing())
            return self.watch(lambda w: {"ok": True, "links": w.suggestions()})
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
        if path not in ("/api/add", "/api/cnl", "/api/waechter", "/api/uebersicht", "/api/liste", "/api/einstellungen", "/api/ordner", "/api/captcha"):
            self.close_connection = True
            return self.send(404, {"ok": False, "meldung": "Nicht gefunden."})
        if not self.authorized():
            return
        raw = self.body()
        try:
            data = json.loads(raw or b"")
            assert isinstance(data, dict)
        except (ValueError, AssertionError):
            return self.send(400, {"ok": False, "meldung": "Ungültige Anfrage."})
        if path in ("/api/liste", "/api/einstellungen", "/api/ordner", "/api/captcha"):
            action = {"/api/liste": listen.act, "/api/ordner": ordner.favorite, "/api/captcha": captcha.act}.get(path, listen.save_settings)
            return self.watch(lambda w: {"ok": True, "meldung": action(data)})
        if path == "/api/uebersicht":
            return self.watch(lambda w: {"ok": True, "meldung": self.server.overview.act(data)})
        if path == "/api/waechter":
            actions = {"speichern": lambda w: w.store(data), "loeschen": lambda w: w.delete(data.get("id")),
                       "pruefen": lambda w: w.check_now(data.get("id"))}
            action = actions.get(str(data.get("aktion")))
            if not action:
                return self.send(400, {"ok": False, "meldung": "Ungültige Anfrage."})
            return self.watch(lambda w: {"ok": True, "meldung": action(w)})
        fields = {}
        for key in ("source", "package", "passwords"):
            if isinstance(data.get(key), str) and data[key]:
                fields[key] = data[key]
        if path == "/api/add":
            links = clean_links(data.get("urls"))
            if not links:
                return self.send(400, {"ok": False, "meldung": "Keine Links gefunden."})
            fields["urls"] = "\r\n".join(links)
            target, text = "/flash/add", f"{len(links)} Link(s) an JDownloader gesendet."
        else:
            for key in ("crypted", "jk", "k"):
                if isinstance(data.get(key), str) and data[key]:
                    fields[key] = data[key]
            if "crypted" not in fields:
                return self.send(400, {"ok": False, "meldung": "Click'n'Load-Daten unvollständig."})
            target = "/flash/addcrypted2" if ("jk" in fields or "k" in fields) else "/flash/addcrypted"
            text = "Click'n'Load an JDownloader gesendet."
        try:
            _, _, answer = to_jd("POST", target, urlencode(fields), {
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": f"http://{TRUSTED}/", "User-Agent": "Link-Bruecke"})
        except socket.timeout:
            return self.send(202, {"ok": True, "meldung": "Bitte in der JDownloader-Oberfläche einmal auf Erlauben klicken."})
        except (OSError, http.client.HTTPException):
            return self.send(503, {"ok": False, "meldung": "JDownloader antwortet nicht. Läuft er schon?"})
        if answer.strip().lower().startswith(b"failed"):
            return self.send(502, {"ok": False, "meldung": "JDownloader hat die Links abgelehnt."})
        self.send(200, {"ok": True, "meldung": text})

    def watch(self, action):
        try:
            return self.send(200, action(self.server.watcher))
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
    srv.code = load_code()
    srv.limit = FailLimit()
    srv.login = anmeldung.Login()
    srv.watcher = waechter.start()
    srv.overview = uebersicht.Overview()
    print(f"Link-Bruecke bereit auf Port {PORT}. Kopplungscode: {srv.code}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
