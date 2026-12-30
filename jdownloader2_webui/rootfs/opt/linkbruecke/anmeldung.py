"""Anmeldung mit dem Home-Assistant-Konto (OAuth2 von Home Assistant) und Weiterleitung der JDownloader-Oberflaeche.

Es wird kein Passwort gesehen oder gespeichert: Home Assistant fragt es selbst ab und schickt
nur einen Einmal-Code zurueck. Danach gilt ein signiertes Cookie fuer DAYS Tage.
"""
import base64, hashlib, hmac, http.client, json, os, re, secrets, select, socket, ssl, time, threading
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from urllib.parse import urlencode, urlsplit

OPTIONS = Path(os.environ.get("LB_OPTIONS", "/data/options.json"))
KEY_FILE = Path(os.environ.get("LB_KEY_FILE", "/config/linkbruecke_sitzung"))
UI = ("127.0.0.1", int(os.environ.get("LB_UI_PORT", "5800")))
INTERNAL = os.environ.get("LB_HA_INTERN", "http://homeassistant:8123")
COOKIE, STATE = "jdlb_sitzung", "jdlb_anmeldung"
DAYS = 14
PAGES = ("/", "/jd/", "/waechter", "/listen", "/verwaltung")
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
    return _origin("ha_url")


def start_url():
    """Startseite, die diese Seiten einbetten darf, leer = niemand."""
    return _origin("start_url")


def _origin(name):
    raw = str(_option(name, "") or "").strip()
    try:
        u = urlsplit(raw)
        return f"{u.scheme}://{u.netloc}" if u.scheme in ("http", "https") and u.hostname else ""
    except ValueError:
        return ""


def only_admins():
    return _option("only_admins", True) is not False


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
        self.lock, self.used = threading.Lock(), {}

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

    def user_id(self, headers):
        """Kennung des angemeldeten Benutzers oder "" (auch bei Sitzungen aus aelteren Versionen)."""
        return self.unseal("sitzung", self.cookie(headers, COOKIE)) or ""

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
            user = _current_user(origin, access)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise LoginError("Home Assistant hat nicht verraten, wer sich angemeldet hat. Bitte noch einmal versuchen.")
        finally:
            # Der Zugang zu Home Assistant wird nicht weiter gebraucht.
            try:
                _post(origin, "/auth/revoke", urlencode({"token": refresh}), FORM)
            except (OSError, http.client.HTTPException):
                pass
        if not user["admin"] and only_admins():
            raise LoginError("Dieses Konto ist in Home Assistant kein Administrator.")
        return self.seal("sitzung", DAYS * 86400, user["id"]), PAGES[int(page)], user

    def by_start(self, access):
        """RAIDPool Start weist sich mit dem Zugang seines Benutzers aus. Home Assistant sagt, wem er gehoert. Dafuer gibt es eine Einmal-Karte."""
        for origin in (INTERNAL, ha_url()):
            try:
                user = _current_user(origin, access)
                break
            except (OSError, http.client.HTTPException):
                continue
            except (ValueError, KeyError, TypeError, AttributeError):
                raise LoginError("Home Assistant kennt diese Anmeldung nicht.")
        else:
            raise LoginError("Home Assistant ist nicht erreichbar.")
        if not user["admin"] and only_admins():
            raise LoginError("Dieses Konto ist in Home Assistant kein Administrator.")
        return self.seal("startkarte", 60, user["id"]), user

    def use_card(self, card):
        """Einmal-Karte einloesen: Kennung des Benutzers und Sitzung, sonst None."""
        uid = self.unseal("startkarte", card)
        now = time.time()
        with self.lock:
            self.used = {k: t for k, t in self.used.items() if t > now - 120}
            if not uid or card in self.used:
                return None
            self.used[card] = now
        return self.seal("sitzung", DAYS * 86400, uid)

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


def ask(origin, access, command, path="/api/websocket"):
    """Ein einzelner Befehl an den WebSocket von Home Assistant."""
    u = urlsplit(origin)
    secure = u.scheme == "https"
    s = socket.create_connection((u.hostname, u.port or (443 if secure else 80)), timeout=10)
    try:
        if secure:
            s = ssl.create_default_context().wrap_socket(s, server_hostname=u.hostname)
        s.sendall((f"GET {path} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   f"Sec-WebSocket-Key: {base64.b64encode(secrets.token_bytes(16)).decode()}\r\n"
                   "Sec-WebSocket-Version: 13\r\nUser-Agent: JDownloader-Startseite\r\n\r\n").encode())
        f = s.makefile("rb")
        if b" 101 " not in f.readline(1000):
            raise ValueError("kein WebSocket")
        while f.readline(8000) not in (b"\r\n", b""):
            pass

        def send(data):
            raw, mask = json.dumps(data).encode(), secrets.token_bytes(4)
            size = bytes([128 | len(raw)]) if len(raw) < 126 else b"\xfe" + len(raw).to_bytes(2, "big")
            s.sendall(b"\x81" + size + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(raw)))

        def receive(wanted):
            text, end = b"", time.monotonic() + 15
            while time.monotonic() < end:
                a, b = f.read(2)
                n = b & 127
                if n > 125:
                    n = int.from_bytes(f.read(2 if n == 126 else 8), "big")
                if n > 1_000_000:
                    raise ValueError("Antwort zu gross")
                part = f.read(n)
                if a & 15 == 8:
                    raise ValueError("Verbindung beendet")
                if a & 15 in (9, 10):
                    continue
                text += part
                if a & 128:
                    data, text = json.loads(text), b""
                    if data.get("type") == wanted:
                        return data
                    if data.get("type") == "auth_invalid":
                        raise ValueError("nicht angemeldet")
            raise ValueError("keine Antwort")

        receive("auth_required")
        send({"type": "auth", "access_token": access})
        receive("auth_ok")
        send({"id": 1, **command})
        return receive("result")["result"]
    finally:
        s.close()


def _current_user(origin, access):
    """Wem gehoert der gerade erhaltene Zugang?"""
    user = ask(origin, access, {"type": "auth/current_user"})
    if not re.fullmatch(r"[0-9A-Za-z_-]{8,64}", user["id"]):
        raise ValueError("unbekannte Kennung")
    return {"id": user["id"], "name": user.get("name") or "", "admin": bool(user.get("is_admin") or user.get("is_owner"))}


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


def tunnel(handler, path, allowed=lambda: True):
    """WebSocket der Oberflaeche: nach dem Verbindungsaufbau nur noch Bytes durchreichen."""
    handler.close_connection = True
    client, seen, checked = handler.connection, time.monotonic(), time.monotonic()
    with socket.create_connection(UI, timeout=10) as up:
        lines = [f"GET {path} HTTP/1.1", "Host: 127.0.0.1", "Connection: Upgrade", "Upgrade: websocket"]
        lines += [f"{k}: {v}" for k, v in _forward_headers(handler).items() if k.lower() != "origin"]
        up.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
        up.settimeout(60)
        client.settimeout(60)
        while True:
            ready, _, _ = select.select([up, client], [], [], 5)
            now = time.monotonic()
            if now - checked > 5:  # Recht entzogen: offenes Fenster trennen
                checked = now
                if not allowed():
                    return
            if not ready:
                if now - seen > 3600:
                    return
                continue
            seen = now
            for s in ready:
                data = s.recv(65536)
                if not data:
                    return
                (client if s is up else up).sendall(data)
