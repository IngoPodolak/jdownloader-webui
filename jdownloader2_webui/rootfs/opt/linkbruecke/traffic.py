"""Traffic der Anbieter-Accounts: Rest, Verbrauch und wann voraussichtlich wieder mehr da ist.

JDownloader kennt nur Rest und Maximum, keinen Zeitpunkt fuers Auffuellen. Deshalb wird hier mitgeschrieben,
wann der Rest gestiegen ist, und daraus der naechste Zeitpunkt geschaetzt.
"""
import json, os, threading, time
from pathlib import Path

from benutzer import write
from waechter import WatchError, call

FILE = Path(os.environ.get("LB_TRAFFIC", "/config/linkbruecke_traffic.json"))
STEP = float(os.environ.get("LB_TRAFFIC_STEP", "60"))
GB, DAY = 10 ** 9, 86400
EMPTY = 2 * GB      # darunter gilt ein Account als leer
RECHECK = 1800      # leere Accounts so oft neu pruefen
KEEP = 12


def expected(rises, now):
    """Naechstes Auffuellen, geschaetzt aus den bisherigen, oder None."""
    gaps = [b - a for a, b in zip(rises, rises[1:])][-5:]
    if not gaps:
        return None
    days = [max(round(g / DAY), 1) for g in gaps]
    if all(abs(g - d * DAY) <= 2 * 3600 for g, d in zip(gaps, days)):
        period = min(days) * DAY          # feste Uhrzeit, taeglich oder alle paar Tage
    elif len(gaps) >= 2 and max(gaps) <= 1.3 * min(gaps):
        period = sum(gaps) / len(gaps)    # gleichmaessiger Abstand
    else:
        return None
    due = rises[-1] + period
    return int(due if due > now - 2 * 3600 else due + period * -(-(now - due) // period))


class Traffic:
    def __init__(self):
        self.lock, self.asked, self.pressed, self.saved = threading.RLock(), 0, 0, 0
        try:
            data = json.loads(FILE.read_text())
            self.seen = {k: v for k, v in data.items() if isinstance(v, dict) and isinstance(v.get("auf"), list)}
        except (OSError, ValueError, AttributeError):
            self.seen = {}

    def look(self):
        found = call("/accountsV2/listAccounts", {"userName": True, "trafficLeft": True, "trafficMax": True, "enabled": True, "valid": True,
                                                  "validUntil": True, "error": True, "startAt": 0, "maxResults": -1}) or []
        now, rows, changed, important = int(time.time()), [], False, False
        with self.lock:
            for a in found:
                key, left = str(a.get("uuid")), a.get("trafficLeft")
                if a.get("enabled") is not True or not isinstance(left, (int, float)) or left < 0:
                    continue          # ausgeschaltet oder ohne Begrenzung
                most = a.get("trafficMax")
                most = int(most) if isinstance(most, (int, float)) and most > 0 else None
                left, x = int(left), self.seen.get(key)
                if x is None:
                    x = self.seen[key] = {"rest": left, "spitze": None, "auf": []}
                    changed = True
                elif left != x["rest"]:
                    if left > x["rest"] + GB:
                        x["auf"], x["spitze"], important = (x["auf"] + [now])[-KEEP:], left, True
                    elif x["spitze"] is not None and left > x["spitze"]:
                        x["spitze"] = left
                    x["rest"], changed = left, True
                rows.append({"id": key, "anbieter": a.get("hostname") or "", "name": a.get("username") or "", "ok": a.get("valid") is True,
                             "fehler": a.get("errorString") or "", "rest": left, "max": most, "spitze": x["spitze"],
                             "zuletzt": x["auf"][-1] if x["auf"] else None, "naechste": expected(x["auf"], now)})
            here = {str(a.get("uuid")) for a in found}
            for key in [k for k in self.seen if k not in here] if found else []:
                del self.seen[key]
                changed = True
            if important or changed and now - self.saved > 300:
                try:
                    write(FILE, json.dumps(self.seen))
                    self.saved = now
                except OSError:
                    pass
        return rows

    def run(self):
        """Laeuft im Hintergrund. Leere Accounts prueft JDownloader dabei regelmaessig neu."""
        empty = [r for r in self.look() if r["rest"] < EMPTY]
        if empty and time.time() - self.asked > RECHECK:
            self.asked = time.time()
            call("/accountsV2/refreshAccounts", [int(r["id"]) for r in empty])

    def data(self, me):
        rows = self.look()
        if not me.admin:
            rows = [{k: v for k, v in r.items() if k not in ("id", "name")} for r in rows]
        return {"ok": True, "traffic": rows}

    def refresh(self, me):
        me.need_admin()
        rows = self.look()
        if not rows:
            raise WatchError("Es gibt keinen Account mit Traffic-Grenze.")
        with self.lock:
            if time.time() - self.pressed < 20:
                raise WatchError("Gerade erst geprüft. Bitte einen Moment warten.")
            self.asked = self.pressed = time.time()
        call("/accountsV2/refreshAccounts", [int(r["id"]) for r in rows])
        return "Traffic wird neu abgefragt."
