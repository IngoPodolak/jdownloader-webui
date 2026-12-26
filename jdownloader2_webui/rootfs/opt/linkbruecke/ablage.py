"""Ordnernamen aus Paketnamen: „Filmtitel (Jahr)“ oder „Serientitel (Staffel 1)“, auf Wunsch automatisch fuer neue Links."""
import json, os, posixpath, re, threading
from pathlib import Path

from benutzer import write
from waechter import Unreachable, WatchError, call, clean_folder, default_folder

FILE = Path(os.environ.get("LB_FILING", "/config/linkbruecke_ablage.json"))
TECH = re.compile(r"(?i)(\d{3,4}[pi]|[48]k|uhd|fhd|hdtv(rip)?|sdr|hdr(10)?(\+|plus)?|dv|dovi|blu-?ray|bdrip|brrip|bdremux|remux|web(-?(dl|rip|hd))?"
                  r"|dvd(rip|\d)?|[xh]-?26[45]|hevc|avc|av1|xvid|divx|dts(-?(hd|x|ma))?|truehd|atmos|e?ac3d?|ddp?\d?|aac|flac|l?pcm|dl|ml"
                  r"|remastered|uncut|unrated|extended|repack|proper|internal|10bit)")
SPOKEN = re.compile(r"(?i)(german|deutsch|english|multi|dual|dubbed|subbed|synced|complete|komplett)")
SEASON = re.compile(r"(?i)(?:^|[^a-z0-9])(?:s(\d{1,2})(?:[ ._-]*e\d{1,4})*(?:[ ._]*-[ ._]*s?(\d{1,2})(?![\dp]))?"
                    r"|(?:staffel|season)[ ._-]*(\d{1,2})|(\d{1,2})x\d{2,3})(?![a-z0-9])")
YEAR = re.compile(r"(19|20)\d{2}")


def _season(name):
    m = SEASON.search(name)
    if not m:
        return None
    first = int(m[1] or m[3] or m[4])
    return m.start(), first, int(m[2] or first)


def title(name, files=()):
    """Leer, wenn der Name weder Jahr noch Staffel noch technische Angaben enthaelt."""
    own = _season(name)
    found = [own] if own else [s for s in map(_season, files) if s]
    words = [w for w in re.split(r"[\s._]+", re.sub(r"[()\[\]{}]", " ", name[:own[0]] if own else name)) if w and w != "-"]
    first = lambda rx, items: next((i for i, w in enumerate(items) if i and rx.fullmatch(w)), -1)
    tech = first(TECH, words)
    head = words if tech < 0 else words[:tech]
    # Das letzte Jahr vor den technischen Angaben zaehlt; das erste Wort kann selbst der Titel sein („2012“)
    years = [i for i, w in enumerate(head) if i and YEAR.fullmatch(w)]
    cut, when = (years[-1], head[years[-1]]) if years else (first(SPOKEN, head), "")
    if not when and tech >= 0:
        when = next((w for w in words[tech:] if YEAR.fullmatch(w)), "")
    text = re.sub(r"[\s-]+$", "", " ".join(head[:cut] if cut > 0 else head))
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", text).strip(" .")
    if not text:
        return ""
    if found:
        a, b = min(f[1] for f in found), max(f[2] for f in found)
        return f"{text} (Staffel {a}{f'-{b}' if b > a else ''})"
    return f"{text} ({when})" if when else text if tech > 0 else ""


_same = lambda a, b: re.sub(r"[\W_]+", "", a).lower() == re.sub(r"[\W_]+", "", b).lower() != ""


class Filing:
    """Gibt jedem neuen Paket im Linksammler genau einmal seinen Ordner. Danach gilt, was der Benutzer einstellt."""

    def __init__(self, users, owners, watcher):
        self.users, self.owners, self.watcher = users, owners, watcher
        self.lock, self.seen = threading.RLock(), None
        try:
            self.on = json.loads(FILE.read_text()).get("an") is True
        except (OSError, ValueError, AttributeError):
            self.on = False

    def switch(self, on):
        with self.lock:
            write(FILE, json.dumps({"an": on}))
            self.on, self.seen = on, None
            self.run()
        return "Neue Links bekommen ihren Ordner jetzt automatisch." if on else "Ordner werden nicht mehr automatisch benannt."

    def run(self):
        """Regelmaessig: neue Pakete, sobald JDownloader mit dem Einlesen fertig ist."""
        if not self.on or call("/linkgrabberv2/isCollecting", timeout=10):
            return
        self.apply()

    def apply(self, only=None):
        with self.lock:
            if not self.on or self.watcher.running:  # Pakete des Link-Waechters haben schon ihren festen Ordner
                return
            packages = call("/linkgrabberv2/queryPackages", {"saveTo": True, "maxResults": -1, "startAt": 0}) or []
            ids = {p.get("uuid") for p in packages}
            if self.seen is None:  # was beim Einschalten oder Start schon da ist, bleibt
                self.seen = ids
                return
            self.seen &= ids
            fresh = [p for p in packages if p.get("uuid") not in self.seen and (only is None or p.get("uuid") in only)]
            if not fresh:
                return
            files, who = {}, {}
            for l in call("/linkgrabberv2/queryLinks", {"jobUUID": True, "maxResults": -1, "startAt": 0}) or []:
                files.setdefault(l.get("packageUUID"), []).append(l.get("name") or "")
                who.setdefault(l.get("packageUUID"), self.owners.owner(l))
            for p in fresh:
                self.seen.add(p.get("uuid"))
                me = self.users.by_id(who.get(p.get("uuid"), ""))
                target = self.target(p, files.get(p.get("uuid"), ()), (me and me.base()) or default_folder())
                if target:
                    try:
                        call("/linkgrabberv2/setDownloadDirectory", target, [p["uuid"]])
                    except WatchError:
                        pass

    @staticmethod
    def target(package, files, base):
        """Neuer Ordner oder None. Nur der Standardordner und JDownloaders eigener Paketordner werden ersetzt."""
        name, folder = title(package.get("name") or "", files), (package.get("saveTo") or "").rstrip("/")
        if not name or not folder:
            return None
        parent, last = posixpath.split(folder)
        root = parent if _same(last, package.get("name") or "") else folder if folder == base.rstrip("/") else ""
        if not root or root + "/" + name == folder:
            return None
        try:
            return clean_folder(root + "/" + name, "")
        except WatchError:
            return None
