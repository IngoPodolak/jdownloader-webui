"""Live-Daten und Schalter fuer die Startseite (Tempo, Verlauf, Pakete)."""
import collections, os, shutil, threading, time

import listen
import waechter
from waechter import Unreachable, WatchError, call

STEP = float(os.environ.get("LB_SAMPLE", "5"))
SHOWN = 30


class Overview:
    def __init__(self):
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
        try:
            free = shutil.disk_usage(folder if os.path.isdir(folder) else waechter.default_folder()).free
        except OSError:
            free = None
        return {"ok": True, "admin": me.admin, "name": me.name, "zustand": state, "tempo": speed, "verlauf": list(self.history), "frei": free, "ordner": folder,
                "rest": round(left / own_speed) if own_speed and left else None,
                "aktiv": sum(r["laeuft"] for r in rows),
                "wartend": sum(r["an"] and not r["fertig"] and not r["laeuft"] for r in rows),
                "fertig": sum(r["fertig"] for r in rows), "anzahl": len(rows), "pakete": rows[:SHOWN]}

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
