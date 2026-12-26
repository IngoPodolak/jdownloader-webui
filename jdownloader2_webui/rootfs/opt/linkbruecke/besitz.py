"""Wem gehoert ein Link? JDownloader kennt nur eine Liste; gemerkt wird je Auftrag, wer ihn geschickt hat.

Die Auftragsnummer bleibt in JDownloader am Link, auch nach dem Verschieben in die Downloads und nach
einem Neustart. Links ohne bekannten Auftrag (Oberflaeche, Click'n'Load ohne Code) gehoeren den Administratoren.
"""
import collections, json, os, threading, time
from pathlib import Path

from benutzer import write
from waechter import Unreachable, WatchError, call

FILE = Path(os.environ.get("LB_OWNERS", "/config/linkbruecke_besitz.json"))
AREAS = ("linkgrabberv2", "downloadsV2")


class Owners:
    def __init__(self, users):
        self.users, self.lock, self.jobs = users, threading.RLock(), {}
        self.sent = collections.deque(maxlen=300)  # zuletzt geschickte Adressen, fuer Rueckfragen beim Einlesen
        try:
            self.jobs = {k: v for k, v in json.loads(FILE.read_text()).items() if isinstance(v, list) and len(v) == 2}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError):
            print("Link-Bruecke: Zuordnung der Pakete zu Benutzern war nicht lesbar.", flush=True)

    def add(self, job, me, links=()):
        if not me.id:
            return
        with self.lock:
            self.sent.appendleft((me.id, frozenset(links or ())))
            self.jobs[str(job)] = [me.id, int(time.time())]
            old = [j for j, (_, t) in self.jobs.items() if t < time.time() - 86400]
            if len(old) > 200:
                try:
                    used = {str(l.get("jobUUID")) for a in AREAS for l in call(f"/{a}/queryLinks", QUERY) or []}
                    for j in old:
                        if j not in used:
                            del self.jobs[j]
                except (Unreachable, WatchError):
                    pass
            write(FILE, json.dumps(self.jobs))

    def owner(self, link):
        uid = (self.jobs.get(str(link.get("jobUUID"))) or [""])[0]
        return uid if uid in self.users.all else ""

    def scope(self, area, me, everything=False):
        """None = alles sichtbar, sonst {Paket: (eigene Links, gehoert ganz dazu)}."""
        if me.admin and (everything or not me.id):
            return None
        with self.lock:
            if me.admin and all(o[0] == me.id for o in self.jobs.values()):
                return None
        mine = (me.id, "") if me.admin else (me.id,)
        own, foreign = {}, set()
        for l in call(f"/{area}/queryLinks", QUERY) or []:
            if self.owner(l) in mine:
                own.setdefault(l.get("packageUUID"), []).append(l.get("uuid"))
            else:
                foreign.add(l.get("packageUUID"))
        return {p: (links, p not in foreign) for p, links in own.items()}

    def pick(self, area, me, everything, links, pkgs, whole=False):
        """Auswahl auf eigene Eintraege pruefen. Gemischte Pakete werden zu ihren eigenen Links."""
        view = self.scope(area, me, everything)
        if view is None:
            return links, pkgs
        own = {l for ids, _ in view.values() for l in ids}
        if any(l not in own for l in links) or any(p not in view for p in pkgs):
            raise WatchError("Diese Einträge gibt es nicht mehr oder sie gehören einem anderen Benutzer.")
        full = [p for p in pkgs if view[p][1]]
        if whole and len(full) != len(pkgs):
            raise WatchError("In diesem Paket sind auch Dateien eines anderen Benutzers. Das geht nur in der Ansicht „Alle“.")
        return links + [l for p in pkgs if not view[p][1] for l in view[p][0]], full

    def names(self, area):
        """{Paket: Namen der Besitzer} fuer die Ansicht „Alle“."""
        with self.lock:
            if not self.jobs:
                return {}
        known, out = self.users.names(), {}
        for l in call(f"/{area}/queryLinks", QUERY) or []:
            uid = self.owner(l)
            if uid:
                out.setdefault(l.get("packageUUID"), set()).add(known.get(uid, ""))
        return {p: ", ".join(sorted(n)) for p, n in out.items()}

    def of_link(self, link_id):
        for area in AREAS:
            for l in call(f"/{area}/queryLinks", QUERY) or []:
                if l.get("uuid") == link_id:
                    return self.owner(l)
        return ""

    def of_package(self, package):
        for area in AREAS:
            for l in call(f"/{area}/queryLinks", QUERY) or []:
                if l.get("packageUUID") == package:
                    return self.owner(l)
        return ""

    def of_address(self, url):
        with self.lock:
            hit = next((uid for uid, links in self.sent if url and url in links), "")
        return hit if hit in self.users.all else ""


QUERY = {"jobUUID": True, "maxResults": -1, "startAt": 0}
