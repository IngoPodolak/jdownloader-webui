"""Link-Waechter: liest gespeicherte Links regelmaessig neu ein und laedt nur neue Dateien.

Ablauf je Pruefung: JDownloader liest den Link in den Linksammler ein, bekannte Dateien
werden dort wieder entfernt, neue wandern in die Downloadliste. Angefasst werden nur
Eintraege, die zur eigenen Pruefung gehoeren.
"""
import hashlib, http.client, json, os, posixpath, re, secrets, threading, time
from pathlib import Path

API = ("127.0.0.1", int(os.environ.get("LB_API_PORT", "3128")))
STATE = Path(os.environ.get("LB_WATCH_FILE", "/config/linkwaechter.json"))
OPTIONS = Path(os.environ.get("LB_OPTIONS", "/data/options.json"))
JD_SETTINGS = Path(os.environ.get("LB_JD_SETTINGS", "/config/cfg/org.jdownloader.settings.GeneralSettings.json"))
POLL = float(os.environ.get("LB_WATCH_POLL", "3"))
CRAWL_MAX = float(os.environ.get("LB_WATCH_MAX", "1800"))
RETRY = float(os.environ.get("LB_WATCH_RETRY", "300"))
INTERVALS = (1, 3, 6, 12, 24, 72, 168)  # Stunden
ROOTS = tuple(os.environ.get("LB_ROOTS", "/media:/share").split(":"))
MAX_WATCHES = 200


class Unreachable(Exception):
    """JDownloader laeuft (noch) nicht."""


class WatchError(Exception):
    """Fehler mit Text fuer die Oberflaeche."""


def call(path, *params, timeout=60):
    body = json.dumps({"apiVer": 1, "url": path, "params": list(params), "rid": time.time_ns() // 1000})
    c = http.client.HTTPConnection(*API, timeout=timeout)
    try:
        c.request("POST", path, body.encode(), {"Content-Type": "application/json; charset=utf-8"})
        r = c.getresponse()
        raw = r.read()
    except (OSError, http.client.HTTPException) as e:
        raise Unreachable(str(e)) from e
    finally:
        c.close()
    try:
        answer = json.loads(raw) if raw.strip() else {}
    except ValueError:
        answer = None
    if r.status != 200 or not isinstance(answer, dict):
        kind = answer.get("type") if isinstance(answer, dict) else None
        raise WatchError(f"JDownloader meldet einen Fehler ({kind or r.status}) bei {path}.")
    return answer.get("data")


def default_folder():
    """Ordner, der in JDownloader eingestellt ist, sonst der aus den App-Optionen."""
    try:
        p = json.loads(JD_SETTINGS.read_text()).get("defaultdownloadfolder")
        if isinstance(p, str) and p.startswith("/"):
            return p
    except (OSError, ValueError, AttributeError):
        pass
    try:
        p = json.loads(OPTIONS.read_text()).get("download_path")
    except (OSError, ValueError):
        p = None
    return p or "/media/jdownloader"


def clean_folder(value, name):
    if not value:
        value = posixpath.join(default_folder(), re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", name).strip(" .") or "Download")
    value = posixpath.normpath(value.strip())
    if not any(value.startswith(r.rstrip("/") + "/") for r in ROOTS + (posixpath.dirname(default_folder()),) if r.strip("/")):
        raise WatchError("Der Zielordner muss unter /media oder /share liegen.")
    return value


def digest(*parts):
    return hashlib.sha256("\0".join(str(p) for p in parts).encode()).hexdigest()[:20]


def keys_of(link):
    """Merkmale einer Datei: Adresse+Name, dazu Name+Groesse (falls sich die Adresse aendert)."""
    url, name, size = link.get("url") or "", link.get("name") or "", link.get("bytesTotal") or -1
    keys = [digest("un", url, name)] if url else []
    keys.append(digest("ns", name, size) if size > 0 else digest("pn", url.split("?")[0], name))
    return keys


def files_in(folder):
    names = set()
    for _, _, files in os.walk(folder):
        names.update(files)
        if len(names) > 500000:
            break
    return names


class Watcher:
    def __init__(self):
        self.cond = threading.Condition(threading.RLock())
        self.running = None
        self.watches = []
        self.jd_wait = 0
        try:
            data = json.loads(STATE.read_text())
            self.watches = [w for w in data["links"] if isinstance(w, dict) and w.get("id") and w.get("url")]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError):
            broken = STATE.with_suffix(".defekt")
            try:
                STATE.replace(broken)
            except OSError:
                pass
            print(f"Link-Waechter: Liste war nicht lesbar und liegt jetzt unter {broken}.", flush=True)

    def save(self):
        tmp = STATE.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"links": self.watches}, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, STATE)

    def find(self, wid):
        return next((w for w in self.watches if w["id"] == wid), None)

    # --- Oberflaeche -------------------------------------------------------
    def listing(self):
        with self.cond:
            return {"ok": True, "ordner": default_folder(), "laeuft": self.running, "links": [
                {**{k: v for k, v in w.items() if k != "bekannt"}, "bekannt": len(w["bekannt"]),
                 "naechste": self.due(w)} for w in self.watches]}

    def store(self, data):
        url = str(data.get("url") or "").strip()
        if not re.match(r"(?i)^(https?|ftp)://\S+$", url):
            raise WatchError("Bitte einen vollständigen Link eintragen (https://…).")
        name = " ".join(str(data.get("name") or "").split())[:120]
        if not name:
            name = re.sub(r"^\w+://(www\.)?", "", url).split("?")[0].rstrip("/")[-80:]
        folder = clean_folder(str(data.get("ordner") or ""), name)
        hours = data.get("stunden")
        if hours not in INTERVALS:
            raise WatchError("Unbekannter Abstand.")
        fields = {"url": url, "name": name, "ordner": folder, "stunden": hours,
                  "aktiv": data.get("aktiv") is not False, "starten": data.get("starten") is not False}
        with self.cond:
            if any(w["url"] == url and w["id"] != data.get("id") for w in self.watches):
                raise WatchError("Dieser Link wird schon überwacht.")
            w = self.find(data["id"]) if data.get("id") else None
            if data.get("id") and not w:
                raise WatchError("Eintrag nicht gefunden.")
            if w and w["id"] == self.running:
                raise WatchError("Der Link wird gerade geprüft. Bitte kurz warten.")
            fresh = {"bekannt": [], "eingelesen": False, "zuletzt": 0, "ergebnis": "", "fehler": False, "neu": [],
                     "erstes": "alle" if data.get("erstes") == "alle" else "nur_neue", "sofort": True}
            if w:
                if w["url"] != url:
                    w.update(fresh)
                w.update(fields)
            else:
                if len(self.watches) >= MAX_WATCHES:
                    raise WatchError(f"Mehr als {MAX_WATCHES} Links sind nicht vorgesehen.")
                self.watches.append({"id": secrets.token_hex(6), **fresh, **fields})
            self.save()
            self.cond.notify_all()
        return "Gespeichert."

    def delete(self, wid):
        with self.cond:
            if wid == self.running:
                raise WatchError("Der Link wird gerade geprüft. Bitte kurz warten.")
            if not self.find(wid):
                raise WatchError("Eintrag nicht gefunden.")
            self.watches = [w for w in self.watches if w["id"] != wid]
            self.save()
        return "Entfernt. Geladene Dateien bleiben erhalten."

    def check_now(self, wid):
        with self.cond:
            w = self.find(wid)
            if not w:
                raise WatchError("Eintrag nicht gefunden.")
            w["sofort"] = True
            self.jd_wait = 0
            self.save()
            self.cond.notify_all()
        return "Prüfung läuft gleich los."

    def suggestions(self):
        """Ordner- und Sammellinks, aus denen die aktuelle Downloadliste entstanden ist."""
        packages = {p["uuid"]: p for p in call("/downloadsV2/queryPackages",
                    {"saveTo": True, "childCount": True, "maxResults": -1, "startAt": 0}) or []}
        if not packages:
            return []
        owner = {l["uuid"]: l.get("packageUUID") for l in call("/downloadsV2/queryLinks",
                 {"maxResults": -1, "startAt": 0}) or []}
        with self.cond:
            watched = {w["url"] for w in self.watches}
        found = {}
        for kind in ("CONTAINER", "ORIGIN"):
            try:
                urls = call("/downloadsV2/getDownloadUrls", [], list(packages), [kind]) or {}
            except WatchError:
                continue
            for url, ids in urls.items():
                if url in watched or url in found or not re.match(r"(?i)^(https?|ftp)://", url):
                    continue
                if kind == "ORIGIN" and len(ids) < 2:
                    continue  # einfacher Dateilink, da kommt nichts Neues dazu
                pkg = packages.get(next((owner[i] for i in ids if owner.get(i) in packages), None))
                if pkg:
                    found[url] = {"url": url, "name": pkg.get("name") or "", "ordner": pkg.get("saveTo") or "",
                                  "dateien": len(ids)}
        return sorted(found.values(), key=lambda s: s["name"].lower())[:500]

    # --- Pruefung ----------------------------------------------------------
    @staticmethod
    def due(w):
        if w.get("sofort"):
            return 0
        return w["zuletzt"] + w["stunden"] * 3600 if w["aktiv"] else None

    def run(self):
        self.selftest()
        while True:
            with self.cond:
                now = time.time()
                todo = sorted((d, w["id"]) for w in self.watches if (d := self.due(w)) is not None)
                if not todo:
                    self.cond.wait()
                    continue
                wait = max(todo[0][0], self.jd_wait) - now
                if wait > 0:
                    self.cond.wait(min(wait, 60))
                    continue
                w = self.find(todo[0][1])
                self.running = w["id"]
                job = json.loads(json.dumps(w))
            result = {}
            try:
                result = self.check(job)
            except Unreachable:
                result = None
            except WatchError as e:
                result = {"ergebnis": str(e), "fehler": True}
            except Exception as e:  # der Waechter soll weiterlaufen
                result = {"ergebnis": f"Unerwarteter Fehler ({type(e).__name__}: {e}).", "fehler": True}
            with self.cond:
                self.running = None
                if result is None:
                    w["ergebnis"], w["fehler"] = "JDownloader antwortet nicht, neuer Versuch in Kürze.", True
                    self.jd_wait = time.time() + RETRY
                else:
                    w.update(result, sofort=False, zuletzt=int(time.time()))
                try:
                    self.save()
                except OSError as e:
                    print(f"Link-Waechter: Speichern fehlgeschlagen ({e}).", flush=True)
            if result:
                print(f"Link-Waechter: Prüfung beendet, {len(result.get('neu', []))} neue Datei(en)"
                      + (", mit Fehler." if result.get("fehler") else "."), flush=True)

    @staticmethod
    def selftest():
        for _ in range(60):
            try:
                n = len(call("/downloadsV2/queryLinks", {"maxResults": -1, "startAt": 0}) or [])
                kinds = []
                for kind in ("CONTAINER", "ORIGIN"):
                    try:
                        call("/downloadsV2/getDownloadUrls", [], [], [kind])
                        kinds.append(kind)
                    except WatchError:
                        pass
                print(f"Link-Waechter bereit: JDownloader-Schnittstelle antwortet, {n} Einträge in der "
                      f"Downloadliste, Herkunft lesbar: {', '.join(kinds) or 'nein'}.", flush=True)
                return
            except Unreachable:
                time.sleep(POLL * 3)
            except WatchError as e:
                print(f"Link-Waechter: {e}", flush=True)
                return
        print("Link-Waechter: JDownloader-Schnittstelle antwortet nicht.", flush=True)

    @staticmethod
    def query(area, job=None):
        q = {"url": True, "bytesTotal": True, "maxResults": -1, "startAt": 0}
        q["availability" if area == "linkgrabberv2" else "finished"] = True
        if job is not None:
            q["jobUUIDs"] = [job]
        return call(f"/{area}/queryLinks", q) or []

    def check(self, w):
        before_lg = {l["uuid"] for l in self.query("linkgrabberv2")}
        dl_list = self.query("downloadsV2")
        before_dl = {l["uuid"] for l in dl_list}
        answer = call("/linkgrabberv2/addLinks", {
            "links": w["url"], "packageName": w["name"], "destinationFolder": w["ordner"],
            "overwritePackagizerRules": True, "autostart": False, "assignJobID": True})
        job = answer.get("id") if isinstance(answer, dict) else None
        if not job:
            raise WatchError("JDownloader hat den Link nicht angenommen.")

        def mine():
            return ([l for l in self.query("linkgrabberv2", job) if l["uuid"] not in before_lg],
                    [l for l in self.query("downloadsV2", job) if l["uuid"] not in before_dl])

        moved = False
        try:
            grabbed, loading = self.wait_for(job, mine)
            links = grabbed + loading
            if not links:
                raise WatchError("Keine Dateien gefunden. Ist der Link noch online oder geschützt?")
            known = set(w["bekannt"])
            for l in dl_list:
                known.update(keys_of(l))
            first = not w["eingelesen"]
            on_disk = files_in(w["ordner"]) if first and w["erstes"] == "alle" else set()
            new, seen, offline = [], [], 0
            for l in links:
                if known.intersection(keys_of(l)) or l.get("name") in on_disk:
                    seen.append(l)
                elif l.get("availability") == "OFFLINE":
                    offline += 1  # nicht merken, vielleicht ist sie spaeter da
                elif first and w["erstes"] == "nur_neue":
                    seen.append(l)
                else:
                    new.append(l)
            new_ids = {l["uuid"] for l in new}
            # Bei eingeschalteter automatischer Uebernahme landen Links direkt in der Downloadliste.
            drop = [l["uuid"] for l in loading if l["uuid"] not in new_ids]
            if drop:
                call("/downloadsV2/removeLinks", drop, [])
            move = [l["uuid"] for l in grabbed if l["uuid"] in new_ids]
            if move:
                call("/linkgrabberv2/moveToDownloadlist", move, [])
            moved = True
            if new and w["starten"]:
                self.start_downloads()
        finally:
            self.cleanup(job, before_lg, keep_running=moved)
        text = (f"{len(new)} neue Datei(en) an die Downloadliste übergeben." if new else
                f"Eingelesen: {len(seen)} vorhandene Datei(en) gemerkt." if first else "Nichts Neues.")
        if offline:
            text += f" {offline} Datei(en) offline."
        remembered = dict.fromkeys(w["bekannt"])
        for l in seen + new:
            remembered.update(dict.fromkeys(keys_of(l)))
        result = {"bekannt": list(remembered), "eingelesen": True, "ergebnis": text, "fehler": False}
        if new:
            result.update(neu=[l.get("name") or "?" for l in new][:50], neu_am=int(time.time()))
        return result

    def wait_for(self, job, mine):
        """Wartet, bis das Einlesen fertig ist und die Anzahl sich nicht mehr aendert."""
        end, last, stable = time.monotonic() + CRAWL_MAX, None, 0
        while time.monotonic() < end:
            time.sleep(POLL)
            state = call("/linkgrabberv2/queryLinkCrawlerJobs", {"jobIds": [job], "collectorInfo": True}) or []
            busy = any(s.get("crawling") or s.get("checking") for s in state)
            if not state:
                busy = bool(call("/linkgrabberv2/isCollecting"))
            links = mine()
            count = (len(links[0]), len(links[1]))
            stable = stable + 1 if not busy and count == last else 0
            last = count
            if stable >= (2 if any(count) else 5):
                return links
        raise WatchError("Das Einlesen hat zu lange gedauert und wurde abgebrochen.")

    def cleanup(self, job, before, keep_running):
        try:
            if not keep_running:
                call("/linkgrabberv2/abort", job)
        except (Unreachable, WatchError):
            pass
        try:
            rest = [l["uuid"] for l in self.query("linkgrabberv2", job) if l["uuid"] not in before]
            if rest:
                call("/linkgrabberv2/removeLinks", rest, [])
        except (Unreachable, WatchError):
            pass

    @staticmethod
    def start_downloads():
        try:
            state = str(call("/downloadcontroller/getCurrentState") or "")
            if state in ("IDLE", "STOPPED_STATE"):
                call("/downloadcontroller/start")
        except WatchError:
            pass


def start():
    w = Watcher()
    threading.Thread(target=w.run, name="waechter", daemon=True).start()
    return w
