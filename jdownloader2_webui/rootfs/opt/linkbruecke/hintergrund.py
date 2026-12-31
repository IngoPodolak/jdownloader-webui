"""Nebenaufgaben: Tempo nach Uhrzeit und Meldungen ueber Home Assistant (fertig, Captcha wartet)."""
import http.client, json, os, re, threading, time
from pathlib import Path
from urllib.parse import urlsplit

import anmeldung
import captcha
import fragen
from benutzer import write
from traffic import STEP as TRAFFIC_STEP
from waechter import Unreachable, WatchError, call

FILE = Path(os.environ.get("LB_TIMES", "/config/linkbruecke_zeit.json"))
CORE = os.environ.get("LB_CORE", "http://supervisor/core/api")
SETTINGS = "org.jdownloader.settings.GeneralSettings"
STEP = float(os.environ.get("LB_STEP", "8"))
CLOCK = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


def _token():
    if os.environ.get("SUPERVISOR_TOKEN"):
        return os.environ["SUPERVISOR_TOKEN"]
    try:  # der Dienst bekommt nicht immer die Umgebung des Containers
        for part in Path("/proc/1/environ").read_bytes().split(b"\0"):
            if part.startswith(b"SUPERVISOR_TOKEN="):
                return part.split(b"=", 1)[1].decode()
    except OSError:
        pass
    return ""


def core(method, path, body=None):
    """Aufruf an Home Assistant ueber den Supervisor."""
    u, token = urlsplit(CORE), _token()
    if not token:
        raise WatchError("Home Assistant ist von der App aus nicht erreichbar.")
    c = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=10)
    try:
        c.request(method, u.path + path, json.dumps(body) if body is not None else None,
                  {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        r = c.getresponse()
        raw = r.read(8 * 1024 * 1024)
        if r.status not in (200, 201):
            raise WatchError(f"Home Assistant meldet einen Fehler ({r.status}).")
        return json.loads(raw or b"null")
    except (OSError, ValueError, http.client.HTTPException):
        raise WatchError("Home Assistant ist von der App aus nicht erreichbar.")
    finally:
        c.close()


_design = (0, None)


def design():
    """Design, das in Home Assistant fuer alle Dashboards gewaehlt wurde. Fehlt es, bleibt die Wahl der Seite."""
    global _design
    if time.monotonic() - _design[0] > 10 or not _design[0]:
        u, token, found = urlsplit(CORE), _token(), None
        try:
            value = token and (anmeldung.ask(f"{u.scheme}://{u.netloc}", token, {"type": "frontend/get_system_data", "key": "hc_glass"},
                                             u.path.rsplit("/api", 1)[0] + "/websocket") or {}).get("value")
            if isinstance(value, dict) and isinstance(value.get("style"), str):
                found = {k: value[k] for k in ("style", "transparency", "blur") if isinstance(value.get(k), (str, int, float))}
        except (OSError, ValueError, TypeError, KeyError):
            pass
        _design = (time.monotonic(), found)
    return {"ok": True, "design": _design[1]}


def services():
    """Moegliche Ziele fuer Meldungen."""
    out = ["persistent_notification.create"]
    for d in core("GET", "/services") or []:
        if d.get("domain") == "notify":
            out += ["notify." + s for s in sorted(d.get("services") or {}) if s not in ("send_message", "persistent_notification")]
    return out


def notify(service, title, text):
    core("POST", "/services/" + service.replace(".", "/", 1), {"title": title, "message": text})


class Background:
    def __init__(self, users, owners, filing, usage):
        self.users, self.owners, self.lock = users, owners, threading.RLock()
        self.plan = {"an": False, "von": "08:00", "bis": "22:00", "tempo": 10, "drin": False}
        try:
            self.plan.update(json.loads(FILE.read_text()))
        except (OSError, ValueError, TypeError):
            pass
        self.open, self.told, self.error = None, None, ""
        for job, name, step in ((self.speed, "tempo", STEP), (self.news, "meldungen", STEP), (captcha.wait_for_people, "captcha", STEP), (fragen.try_list, "fragen", min(STEP, 3)), (filing.run, "ablage", min(STEP, 3)), (usage.run, "traffic", TRAFFIC_STEP)):
            threading.Thread(target=self.loop, args=(job, step), name=name, daemon=True).start()

    @staticmethod
    def loop(job, step):
        while True:
            try:
                job()
            except (Unreachable, WatchError):
                pass
            except Exception as e:  # Nebenaufgaben sollen weiterlaufen
                print(f"Link-Bruecke: {type(e).__name__} in einer Nebenaufgabe: {e}", flush=True)
            time.sleep(step)

    # --- Tempo nach Uhrzeit
    def inside(self):
        p, now = self.plan, time.strftime("%H:%M")
        if not p["an"] or p["von"] == p["bis"]:
            return False
        return p["von"] <= now < p["bis"] if p["von"] < p["bis"] else now >= p["von"] or now < p["bis"]

    def speed(self, force=False):
        """Schaltet nur beim Wechsel, damit zwischendurch von Hand geaendert werden kann."""
        with self.lock:
            now = self.inside()
            if now == self.plan["drin"] and not (force and now):
                return
            if now:
                call("/config/set", SETTINGS, None, "DownloadSpeedLimit", int(self.plan["tempo"] * 1e6))
            call("/config/set", SETTINGS, None, "DownloadSpeedLimitEnabled", now)
            self.plan["drin"] = now
            write(FILE, json.dumps(self.plan))

    def set_plan(self, data):
        start, end = str(data.get("von") or ""), str(data.get("bis") or "")
        try:
            limit = float(data.get("tempo"))
        except (TypeError, ValueError):
            limit = 0
        if not CLOCK.fullmatch(start) or not CLOCK.fullmatch(end) or start == end:
            raise WatchError("Bitte zwei verschiedene Uhrzeiten eintragen.")
        if not 0.1 <= limit <= 2000:
            raise WatchError("Erlaubt sind 0,1 bis 2000 MB/s.")
        with self.lock:
            self.plan.update(an=data.get("an") is True, von=start, bis=end, tempo=limit)
            write(FILE, json.dumps(self.plan))
            self.speed(True)
        return "Zeitplan gespeichert."

    # --- Meldungen
    def news(self):
        people = [u for u in self.users.everyone() if u.notify]
        if not people:
            self.open = self.told = None
            return
        now, done = {}, []
        owner = {}
        for l in call("/downloadsV2/queryLinks", {"jobUUID": True, "maxResults": -1, "startAt": 0}) or []:
            owner.setdefault(l.get("packageUUID"), set()).add(self.owners.owner(l))
        for p in call("/downloadsV2/queryPackages", {"finished": True, "running": True, "bytesLoaded": True, "bytesTotal": True,
                                                     "maxResults": -1, "startAt": 0}) or []:
            i, name, who = p.get("uuid"), p.get("name") or "Paket", owner.get(p.get("uuid"), {""})
            if not p.get("finished"):
                almost = bool(p.get("running")) and (p.get("bytesLoaded") or 0) >= 0.9 * (p.get("bytesTotal") or 1)
                now[i] = (name, who, almost)
            elif self.open and i in self.open:
                done.append((name, who))
            if self.open:
                self.open.pop(i, None)
        # JDownloader kann fertige Eintraege nach dem Entpacken sofort loeschen
        done += [(name, who) for name, who, almost in (self.open or {}).values() if almost]
        self.open = now
        jobs = {j["id"]: j for j in captcha.pending()}
        fresh = [j for i, j in jobs.items() if self.told is not None and i not in self.told]
        self.told = set(jobs)
        for name, who in done:
            self.tell(people, who, "Download fertig", name)
        for j in fresh:
            self.tell(people, {captcha.owner_of(j, self.owners)}, j.get("titel") or "Captcha wartet", j["hoster"] or "JDownloader")

    def tell(self, people, owners, title, text):
        for u in people:
            if u.id in owners or u.admin and "" in owners:
                try:
                    notify(u.notify, title, text)
                    self.error = ""
                except WatchError as e:
                    if str(e) != self.error:
                        print(f"Link-Bruecke: Meldung nicht zugestellt. {e}", flush=True)
                    self.error = str(e)
