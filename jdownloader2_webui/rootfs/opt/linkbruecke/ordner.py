"""Zielordner: Favoriten, zuletzt benutzte und vorhandene Unterordner."""
import json, os, posixpath, threading
from pathlib import Path

from waechter import ROOTS, Unreachable, WatchError, call, clean_folder, default_folder

FILE = Path(os.environ.get("LB_FOLDERS", "/config/linkbruecke_ordner.json"))
LOCK = threading.Lock()
RECENT, FAVORITES = 12, 40


def _load():
    try:
        d = json.loads(FILE.read_text())
        return {k: [p for p in d.get(k, []) if isinstance(p, str)] for k in ("favoriten", "zuletzt")}
    except (OSError, ValueError, AttributeError, TypeError):
        return {"favoriten": [], "zuletzt": []}


def _save(d):
    tmp = FILE.with_suffix(".neu")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    tmp.replace(FILE)


def used(path):
    """Merkt sich einen gerade gewaehlten Ordner."""
    with LOCK:
        d = _load()
        d["zuletzt"] = ([path] + [p for p in d["zuletzt"] if p != path])[:RECENT]
        try:
            _save(d)
        except OSError:
            pass  # die Aenderung in JDownloader selbst hat geklappt


def listing():
    d = _load()
    try:
        history = call("/linkgrabberv2/getDownloadFolderHistorySelectionBase", timeout=10) or []
    except (WatchError, Unreachable):
        history = []
    recent = []
    for p in d["zuletzt"] + [h for h in history if isinstance(h, str)]:
        if "<" in p:  # Platzhalter wie <jd:packagename>: Ordner davor nehmen
            p = p.split("<", 1)[0]
        try:
            p = clean_folder(p, "") if p.strip().startswith("/") else ""
        except WatchError:
            continue  # ausserhalb von /media und /share oder versehentlich eingetragene Adresse
        if p and p not in recent:
            recent.append(p)
    return {"ok": True, "favoriten": d["favoriten"], "zuletzt": recent[:RECENT], "standard": default_folder()}


def favorite(data):
    path = clean_folder(str(data.get("pfad") or "").strip(), "")
    with LOCK:
        d = _load()
        rest = [p for p in d["favoriten"] if p != path]
        if data.get("an") is True:
            if len(rest) >= FAVORITES:
                raise WatchError(f"Mehr als {FAVORITES} Favoriten gehen nicht.")
            rest.append(path)
        d["favoriten"] = rest
        _save(d)
    return "Als Favorit gemerkt." if data.get("an") is True else "Favorit entfernt."


def children(path):
    """Vorhandene Unterordner, nur innerhalb der freigegebenen Bereiche (auch ueber Verknuepfungen)."""
    real = os.path.realpath(clean_folder(path.strip(), "")) if path.strip() else ""
    roots = [os.path.realpath(r) for r in ROOTS + (posixpath.dirname(default_folder()),) if r.strip("/")]
    if not any(real == r or real.startswith(r + "/") for r in roots):
        return {"ok": True, "ordner": []}
    try:
        with os.scandir(real) as it:
            names = [e.name for e in it if not e.name.startswith((".", "$")) and e.is_dir()]
    except OSError:
        names = []
    return {"ok": True, "ordner": sorted(names, key=str.lower)[:500]}
