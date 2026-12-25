"""Live-Daten und Schalter fuer die Startseite (Tempo, Verlauf, Pakete)."""
import collections, os, shutil, threading, time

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

    def data(self):
        state = str(call("/downloadcontroller/getCurrentState") or "")
        speed = int(call("/downloadcontroller/getSpeedInBps") or 0)
        packages = call("/downloadsV2/queryPackages", {
            "bytesLoaded": True, "bytesTotal": True, "childCount": True, "enabled": True, "eta": True,
            "finished": True, "running": True, "speed": True, "status": True, "maxResults": -1, "startAt": 0}) or []
        rows, left = [], 0
        for p in packages:
            total, loaded = max(p.get("bytesTotal") or 0, 0), max(p.get("bytesLoaded") or 0, 0)
            done, on = bool(p.get("finished")), p.get("enabled") is not False
            if on and not done:
                left += max(total - loaded, 0)
            rows.append({"id": str(p.get("uuid")), "name": p.get("name") or "Ohne Namen", "geladen": loaded, "gesamt": total,
                         "dateien": p.get("childCount") or 0, "fertig": done, "an": on, "laeuft": bool(p.get("running")),
                         "tempo": max(p.get("speed") or 0, 0), "status": p.get("status") or ""})
        rows.sort(key=lambda r: (not r["laeuft"], r["fertig"], not r["an"]))  # behaelt sonst die Reihenfolge
        folder = waechter.default_folder()
        try:
            free = shutil.disk_usage(folder).free
        except OSError:
            free = None
        return {"ok": True, "zustand": state, "tempo": speed, "verlauf": list(self.history), "frei": free, "ordner": folder,
                "rest": round(left / speed) if speed and left else None,
                "aktiv": sum(r["laeuft"] for r in rows),
                "wartend": sum(r["an"] and not r["fertig"] and not r["laeuft"] for r in rows),
                "fertig": sum(r["fertig"] for r in rows), "anzahl": len(rows), "pakete": rows[:SHOWN]}

    def act(self, data):
        action = data.get("aktion")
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
            call("/downloadsV2/setEnabled", on, [], [int(pid)])
            return "Paket wird geladen." if on else "Paket wird übersprungen."
        raise WatchError("Ungültige Anfrage.")
