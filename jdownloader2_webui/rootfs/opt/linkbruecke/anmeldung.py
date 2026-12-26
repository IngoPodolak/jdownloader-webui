"""Anmeldung mit dem Home-Assistant-Konto (OAuth2 von Home Assistant) und Weiterleitung der JDownloader-Oberflaeche.

Es wird kein Passwort gesehen oder gespeichert: Home Assistant fragt es selbst ab und schickt
nur einen Einmal-Code zurueck. Danach gilt ein signiertes Cookie fuer DAYS Tage.
"""
import hashlib, hmac, http.client, json, os, secrets, select, socket, time
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from urllib.parse import urlencode, urlsplit

OPTIONS = Path(os.environ.get("LB_OPTIONS", "/data/options.json"))
KEY_FILE = Path(os.environ.get("LB_KEY_FILE", "/config/linkbruecke_sitzung"))
UI = ("127.0.0.1", int(os.environ.get("LB_UI_PORT", "5800")))
INTERNAL = os.environ.get("LB_HA_INTERN", "http://homeassistant:8123")
COOKIE, STATE = "jdlb_sitzung", "jdlb_anmeldung"
DAYS = 14
PAGES = ("/", "/jd/", "/waechter", "/listen")
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer",
       "transfer-encoding", "upgrade", "content-length"}


class LoginError(Exception):
    pass


def _option(name, default):
    try:
        value = json.loads(OPTIONS.read_text()).get(name)
    except (OSError, ValueError):
        return default
    return default if value is None else value


def ha_url():
    """Adresse von Home Assistant fuer den Browser, leer = Anmeldung aus."""
    raw = str(_option("ha_url", "") or "").strip()
    try:
        u = urlsplit(raw)
        return f"{u.scheme}://{u.netloc}" if u.scheme in ("http", "https") and u.hostname else ""
    except ValueError:
        return ""


def _load_key():
    try:
        key = KEY_FILE.read_bytes()
        if len(key) >= 32:
            return key
    except OSError:
        pass
    key = secrets.token_bytes(32)
    fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key)
    return key


class Login:
    def __init__(self):
        self.key = _load_key()

    def _sign(self, kind, value):
        return hmac.new(self.key, f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()

    def seal(self, kind, seconds, extra=""):
        value = f"{int(time.time()) + seconds}.{secrets.token_hex(16)}.{extra}"
        return f"{value}.{self._sign(kind, value)}"

    def unseal(self, kind, sealed):
        """Liefert den Zusatzwert, oder None wenn ungueltig oder abgelaufen."""
        value, _, mac = (sealed or "").rpartition(".")
        if not value or not hmac.compare_digest(mac.encode(), self._sign(kind, value).encode()):
            return None
        until, _, extra = value.split(".", 2)
        return extra if int(until) > time.time() else None

    @staticmethod
    def cookie(headers, name):
        try:
            c = SimpleCookie(headers.get("Cookie") or "").get(name)
        except CookieError:
            return ""
        return c.value if c else ""

    def valid(self, headers):
        return self.unseal("sitzung", self.cookie(headers, COOKIE)) is not None

    def start(self, base, wanted):
        """Adresse der Home-Assistant-Anmeldung und Cookie zum Wiedererkennen der Rueckkehr."""
        page = PAGES.index(wanted) if wanted in PAGES else 0
        state = self.seal("anmeldung", 600, str(page))
        query = urlencode({"response_type": "code", "client_id": base + "/", "state": state,
                           "redirect_uri": base + "/anmeldung"})
        return f"{ha_url()}/auth/authorize?{query}", state

    def finish(self, base, headers, code, state):
        expected = self.cookie(headers, STATE)
        page = self.unseal("anmeldung", state)
        if not code or not expected or page is None or not hmac.compare_digest(expected.encode(), state.encode()):
            raise LoginError("Die Anmeldung ist abgelaufen. Bitte noch einmal versuchen.")
        origin, status, data = self._token(base, code)
        if status != 200:
            raise LoginError("Home Assistant hat die Anmeldung nicht bestätigt.")
        try:
            tokens = json.loads(data)
            access, refresh = tokens["access_token"], tokens["refresh_token"]
        except (ValueError, KeyError, TypeError):
            raise LoginError("Unerwartete Antwort von Home Assistant.")
        try:
            admin = True
            if _option("only_admins", True):
                # Diese Schnittstelle beantwortet Home Assistant nur fuer Administratoren.
                status, _ = _post(origin, "/api/template", json.dumps({"template": "ok"}),
                                  {"Content-Type": "application/json", "Authorization": "Bearer " + access})
                admin = status == 200
        finally:
            # Der Zugang zu Home Assistant wird nicht weiter gebraucht.
            try:
                _post(origin, "/auth/revoke", urlencode({"token": refresh}), FORM)
            except (OSError, http.client.HTTPException):
                pass
        if not admin:
            raise LoginError("Dieses Konto ist in Home Assistant kein Administrator.")
        return self.seal("sitzung", DAYS * 86400), PAGES[int(page)]

    @staticmethod
    def _token(base, code):
        body = urlencode({"grant_type": "authorization_code", "code": code, "client_id": base + "/"})
        for origin in (INTERNAL, ha_url()):
            try:
                return (origin, *_post(origin, "/auth/token", body, FORM))
            except (OSError, http.client.HTTPException):
                continue
        raise LoginError("Home Assistant ist nicht erreichbar.")


FORM = {"Content-Type": "application/x-www-form-urlencoded"}


def _post(origin, path, body, headers):
    u = urlsplit(origin)
    cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    c = cls(u.hostname, u.port, timeout=10)
    try:
        c.request("POST", path, body=body, headers={"User-Agent": "JDownloader-Startseite", **headers})
        r = c.getresponse()
        return r.status, r.read(1024 * 1024)
    finally:
        c.close()


def same_origin(headers):
    """WebSocket-Aufrufe fremder Webseiten abweisen."""
    try:
        return urlsplit(headers.get("Origin") or "").netloc.lower() == (headers.get("Host") or "").lower()
    except ValueError:
        return False


def _forward_headers(handler):
    skip = HOP | {"host", "cookie", "x-kopplungscode", "authorization"}
    return {k: v for k, v in handler.headers.items() if k.lower() not in skip}


def proxy(handler, path, body):
    """Reicht /jd/... an die Oberflaeche im selben Container weiter."""
    c = http.client.HTTPConnection(*UI, timeout=30)
    try:
        c.request(handler.command, path, body=body, headers={**_forward_headers(handler), "Host": "127.0.0.1"})
        r = c.getresponse()
        handler.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in HOP - {"content-length"} | {"set-cookie", "server", "date"}:
                handler.send_header(k, v)
        handler.send_header("X-Frame-Options", "SAMEORIGIN")
        handler.send_header("Referrer-Policy", "no-referrer")
        handler.send_header("Connection", "close")
        handler.end_headers()
        handler.close_connection = True
        if handler.command != "HEAD":
            while chunk := r.read(65536):
                handler.wfile.write(chunk)
    finally:
        c.close()


def tunnel(handler, path):
    """WebSocket der Oberflaeche: nach dem Verbindungsaufbau nur noch Bytes durchreichen."""
    handler.close_connection = True
    client = handler.connection
    with socket.create_connection(UI, timeout=10) as up:
        lines = [f"GET {path} HTTP/1.1", "Host: 127.0.0.1", "Connection: Upgrade", "Upgrade: websocket"]
        lines += [f"{k}: {v}" for k, v in _forward_headers(handler).items() if k.lower() != "origin"]
        up.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
        up.settimeout(60)
        client.settimeout(60)
        while True:
            ready, _, _ = select.select([up, client], [], [], 3600)
            if not ready:
                return
            for s in ready:
                data = s.recv(65536)
                if not data:
                    return
                (client if s is up else up).sendall(data)
