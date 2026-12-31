"""Live-Daten und Schalter fuer die Startseite (Tempo, Verlauf, Pakete)."""
import collections, os, shutil, threading, time

import listen
import schlange
import waechter
from waechter import Unreachable, WatchError, call

STEP = float(os.environ.get("LB_SAMPLE", "5"))
SHOWN = 30


class Space:
    """Freier Platz, im Hintergrund ermittelt: Ein haengender Netzwerkordner darf die Seite nicht aufhalten."""

    def __init__(self):
        self.known, self.busy, self.lock = {}, set(), threading.Lock()

    def get(self, folder, wait=1.0):
        with self.lock:
            value, when = self.known.get(folder, (None, 0))
            start = time.monotonic() - when > 30 and folder not in self.busy or not when and folder not in self.busy
            if start:
                self.busy.add(folder)
        if start:
            t = threading.Thread(target=self.look, args=(folder,), daemon=True)
            t.start()
            if not when:
                t.join(wait)
                value = self.known.get(folder, (None, 0))[0]
        return value

    def look(self, folder):
        value = None
        try:
            path = folder
            while path != "/" and not os.path.isdir(path):  # der eigene Ordner entsteht erst beim ersten Laden
                path = os.path.dirname(path)
            value = shutil.disk_usage(path).free if path != "/" else None
        except OSError:
            pass
        with self.lock:
            self.known[folder] = (value, time.monotonic())
            self.busy.discard(folder)


class Overview:
    def __init__(self):
        self.space = Space()
        self.history = collections.deque([0] * 120, maxlen=120)
        threading.Thread(target=self.sample, name="verlauf", daemon=True).start()

    def sample(self):
        while True:
            try:
                self.history.append(int(call("/downloadcontroller/getSpeedInBps", timeout=10) or 0))
            except (Unreachable, WatchError, TypeError, ValueError):
                self.history.append(0)
            time.sleep(STEP)

    def data(self, owners, me, everything):
        state = str(call("/downloadcontroller/getCurrentState") or "")
        speed = int(call("/downloadcontroller/getSpeedInBps") or 0)
        packages = call("/downloadsV2/queryPackages", {
            "bytesLoaded": True, "bytesTotal": True, "childCount": True, "enabled": True, "eta": True,
            "finished": True, "running": True, "speed": True, "status": True, "maxResults": -1, "startAt": 0}) or []
        view = owners.scope("downloadsV2", me, everything)
        if view is not None:
            packages = [p for p in packages if p.get("uuid") in view]
        rows, left = [], 0
        for p in packages:
            total, loaded = max(p.get("bytesTotal") or 0, 0), max(p.get("bytesLoaded") or 0, 0)
            done, on = bool(p.get("finished")), p.get("enabled") is True
            if on and not done:
                left += max(total - loaded, 0)
            rows.append({"id": str(p.get("uuid")), "name": p.get("name") or "Ohne Namen", "geladen": loaded, "gesamt": total,
                         "dateien": p.get("childCount") or 0, "fertig": done, "an": on, "laeuft": bool(p.get("running")),
                         "tempo": max(p.get("speed") or 0, 0), "status": p.get("status") or ""})
        rows.sort(key=lambda r: (not r["laeuft"], r["fertig"], not r["an"]))  # behaelt sonst die Reihenfolge
        folder = me.base() or waechter.default_folder()
        own_speed = speed if view is None else sum(r["tempo"] for r in rows)
        free = self.space.get(folder)
        return {"ok": True, "admin": me.admin, "name": me.name, "zustand": state, "tempo": speed, "verlauf": list(self.history), "frei": free, "ordner": folder,
                "rest": round(left / own_speed) if own_speed and left else None,
                "aktiv": sum(r["laeuft"] for r in rows),
                "captcha": [r["id"] for r in rows if r["an"] and not r["fertig"] and not r["laeuft"] and "captcha" in r["status"].lower()],
                "wartend": sum(r["an"] and not r["fertig"] and not r["laeuft"] for r in rows),
                "fertig": sum(r["fertig"] for r in rows), "davor": self.queue(owners, me, state), "anzahl": len(rows), "pakete": rows[:SHOWN]}

    def queue(self, owners, me, state=None):
        """Downloads anderer vor den eigenen. Tempo: Schnitt der letzten Minute, weil es zwischendurch schwankt."""
        state = str(call("/downloadcontroller/getCurrentState") or "") if state is None else state
        last = [v for v in list(self.history)[-12:] if v]
        return schlange.ahead(owners, me, sum(last) / len(last) if last else 0, state == "RUNNING")

    def notices(self, owners, me, everything):
        full = self.data(owners, me, everything)
        return {k: full[k] for k in ("ok", "davor", "captcha")}

    def act(self, data, owners, me, everything):
        action = data.get("aktion")
        if action in ("start", "pause"):
            me.need_admin()
        if action == "start":
            if "PAUSE" in str(call("/downloadcontroller/getCurrentState") or ""):
                call("/downloadcontroller/pause", False)
            call("/downloadcontroller/start")
            return "Downloads laufen."
        if action == "pause":
            call("/downloadcontroller/stop")
            return "Downloads angehalten."
        if action == "paket":
            pid = str(data.get("id") or "")
            if not pid.isdigit():
                raise WatchError("Unbekanntes Paket.")
            on = data.get("an") is True
            call("/downloadsV2/setEnabled", on, *owners.pick("downloadsV2", me, everything, [], [int(pid)]))
            if on:
                listen.run_if_stopped()
            return "Paket wird geladen." if on else "Paket wird übersprungen."
        raise WatchError("Ungültige Anfrage.")
