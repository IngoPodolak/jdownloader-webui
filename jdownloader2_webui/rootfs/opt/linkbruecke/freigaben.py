"""Ordnerfreigaben aus RAIDPool uebernehmen, falls vorhanden.

RAIDPool schreibt die Rechte in den Konfigurationsordner dieser App, sobald dort die leere Anfragedatei liegt.
Ohne RAIDPool, oder wenn es laenger nicht mehr geschrieben hat, gelten nur die Freigaben aus der Verwaltung.
"""
import json, os, time
from pathlib import Path

from waechter import WatchError, clean_folder

ANSWER = Path(os.environ.get("LB_SHARES", "/config/raidpool_shares.json"))
MAX_AGE = 600
_cache = (None, 0, {})


def ask():
    try:
        ANSWER.with_suffix(".request").touch()
    except OSError:
        pass


def _read():
    global _cache
    try:
        st = ANSWER.stat()
        key = (st.st_mtime_ns, st.st_ino, st.st_size)
        if _cache[0] != key:
            d = json.loads(ANSWER.read_text())
            _cache = (key, float(d["updated"]), d["users"] if d.get("version") == 1 and isinstance(d["users"], dict) else {})
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return _cache[2] if abs(time.time() - _cache[1]) < MAX_AGE else None


def active():
    """RAIDPool ist da und meldet seine Freigaben."""
    return _read() is not None


def of(uid):
    """Ordner, in die dieser Benutzer laut RAIDPool schreiben darf."""
    out, entries = [], (_read() or {}).get(uid or "-")
    for f in entries if isinstance(entries, list) else []:
        try:
            if f["write"] is True:
                path = clean_folder(f["path"], "") if f["path"] else ""
                if path and path not in out:
                    out.append(path)
        except (WatchError, KeyError, TypeError, AttributeError):
            pass
    return out
