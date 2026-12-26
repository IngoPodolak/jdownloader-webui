"""Zielordner: Favoriten, zuletzt benutzte und vorhandene Unterordner."""
import json, os, posixpath, threading
from pathlib import Path

from benutzer import inside
from waechter import ROOTS, Unreachable, WatchError, call, clean_folder, default_folder

FILE = Path(os.environ.get("LB_FOLDERS", "/config/linkbruecke_ordner.json"))
LOCK = threading.Lock()
RECENT, FAVORITES = 12, 40


def _read():
    try:
        d = json.loads(FILE.read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _load(me):
    """Der Hauptbenutzer nutzt die obersten Listen, alle anderen haben eigene."""
    try:
        d = _read()
        if not me.main:
            d = d.get("benutzer", {}).get(me.id, {})
        return {k: [p for p in d.get(k, []) if isinstance(p, str)] for k in ("favoriten", "zuletzt")}
    except (OSError, ValueError, AttributeError, TypeError):
        return {"favoriten": [], "zuletzt": []}


def _save(me, mine):
    d = _read()
    if me.main:
        d.update(mine)
    else:
        d.setdefault("benutzer", {})[me.id] = mine
    tmp = FILE.with_suffix(".neu")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    tmp.replace(FILE)


def used(me, path):
    """Merkt sich einen gerade gewaehlten Ordner."""
    with LOCK:
        d = _load(me)
        d["zuletzt"] = ([path] + [p for p in d["zuletzt"] if p != path])[:RECENT]
        try:
            _save(me, d)
        except OSError:
            pass  # die Aenderung in JDownloader selbst hat geklappt


def _may(me, path):
    try:
        return bool(me.allow_folder(path))
    except WatchError:
        return False


def listing(me):
    d = _load(me)
    try:
        history = call("/linkgrabberv2/getDownloadFolderHistorySelectionBase", timeout=10) or [] if me.main else []
    except (WatchError, Unreachable):
        history = []
    recent = []
    for p in d["zuletzt"] + [h for h in history if isinstance(h, str)]:
        if "<" in p:  # Platzhalter wie <jd:packagename>: Ordner davor nehmen
            p = p.split("<", 1)[0]
        try:
            p = me.allow_folder(p) if p.strip().startswith("/") else ""
        except WatchError:
            continue  # ausserhalb von /media und /share oder versehentlich eingetragene Adresse
        if p and p not in recent:
            recent.append(p)
    return {"ok": True, "favoriten": [p for p in d["favoriten"] if _may(me, p)], "zuletzt": recent[:RECENT], "standard": me.base() or default_folder(),
            "basis": "" if me.admin else me.base()}


def favorite(me, data):
    path = me.allow_folder(str(data.get("pfad") or "").strip())
    with LOCK:
        d = _load(me)
        rest = [p for p in d["favoriten"] if p != path]
        if data.get("an") is True:
            if len(rest) >= FAVORITES:
                raise WatchError(f"Mehr als {FAVORITES} Favoriten gehen nicht.")
            rest.append(path)
        d["favoriten"] = rest
        _save(me, d)
    return "Als Favorit gemerkt." if data.get("an") is True else "Favorit entfernt."


def children(me, path):
    """Vorhandene Unterordner, nur innerhalb der freigegebenen Bereiche (auch ueber Verknuepfungen)."""
    real = os.path.realpath(me.allow_folder(path.strip())) if path.strip() else ""
    if not any(inside(real, os.path.realpath(r)) for r in tops(me)):
        return {"ok": True, "ordner": []}
    return {"ok": True, "ordner": _names(real)[:500]}


def _names(folder):
    try:
        with os.scandir(folder) as it:
            return sorted((e.name for e in it if not e.name.startswith((".", "$")) and e.is_dir()), key=str.lower)
    except OSError:
        return []


def tops(me):
    """Oberste Ordner beim Durchsuchen: alles fuer Administratoren, sonst nur die freigegebenen."""
    if not me.admin:
        return me.areas()
    roots = [r.rstrip("/") for r in ROOTS if r.strip("/")]
    extra = posixpath.dirname(default_folder())
    return roots + ([extra] if extra.strip("/") and not any(inside(extra, r) for r in roots) else [])


def browse(me, path):
    """Eine Ebene fuer das Durchsuchen-Fenster. Ohne Pfad die obersten Ordner."""
    top = tops(me)
    path = posixpath.normpath(path.strip()) if path.strip() else ""
    if path and not (path in top or _may(me, path)):
        path = ""
    while path and path not in top and not os.path.isdir(path):  # noch nicht angelegt: naechster vorhandener darueber
        path = posixpath.dirname(path)
    if not path or not any(inside(path, t) for t in top) or not any(inside(os.path.realpath(path), os.path.realpath(t)) for t in top):
        own = "" if me.admin else me.base()
        return {"ok": True, "pfad": "", "zurueck": None, "waehlbar": False, "mehr": False,
                "ordner": [{"name": posixpath.basename(t) or t, "pfad": t, "info": "dein Ordner" if t == own else t} for t in top
                           if t == own or os.path.isdir(t)]}
    names = _names(path)
    if not me.admin:  # Verknuepfungen aus dem freigegebenen Bereich hinaus gar nicht erst zeigen
        names = [n for n in names if not os.path.islink(path + "/" + n) or _may(me, path + "/" + n)]
    return {"ok": True, "pfad": path, "zurueck": "" if path in top else posixpath.dirname(path), "waehlbar": _may(me, path),
            "neu": not os.path.isdir(path), "mehr": len(names) > 3000,
            "ordner": [{"name": n, "pfad": path.rstrip("/") + "/" + n} for n in names[:3000]]}
