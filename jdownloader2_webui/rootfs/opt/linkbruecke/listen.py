"""Downloadliste, Linksammler und wichtigste Einstellungen fuer die Weboberflaeche."""
import ordner
from waechter import Unreachable, WatchError, call, clean_folder

AREAS = {"downloads": "downloadsV2", "sammler": "linkgrabberv2"}
PRIORITIES = ("HIGHEST", "HIGHER", "HIGH", "DEFAULT", "LOW", "LOWER", "LOWEST")
SETTINGS = "org.jdownloader.settings.GeneralSettings"
MAX = 1000


def _area(name):
    if name not in AREAS:
        raise WatchError("Unbekannte Liste.")
    return AREAS[name]


def _ids(value):
    out = [int(v) for v in value if isinstance(v, str) and v.isdigit()] if isinstance(value, list) else []
    if len(out) != len(value or []) or len(out) > 5000:
        raise WatchError("Ungültige Auswahl.")
    return out


def _optional(path, default):
    """Nebenangaben: fehlt die Funktion in JDownloader, geht die Liste trotzdem."""
    try:
        return call(path, timeout=10)
    except (WatchError, Unreachable):
        return default


def packages(art):
    area = _area(art)
    q = {"bytesTotal": True, "childCount": True, "enabled": True, "saveTo": True, "priority": True, "hosts": True,
         "status": True, "maxResults": -1, "startAt": 0}
    extra = ("bytesLoaded", "eta", "finished", "running", "speed") if art == "downloads" else (
        "availableOnlineCount", "availableOfflineCount")
    q.update(dict.fromkeys(extra, True))
    found = call(f"/{area}/queryPackages", q) or []
    rows = [{"id": str(p.get("uuid")), "name": p.get("name") or "Ohne Namen", "ordner": p.get("saveTo") or "",
             "gesamt": max(p.get("bytesTotal") or 0, 0), "geladen": max(p.get("bytesLoaded") or 0, 0),
             "dateien": p.get("childCount") or 0, "an": p.get("enabled") is not False, "fertig": bool(p.get("finished")),
             "laeuft": bool(p.get("running")), "tempo": max(p.get("speed") or 0, 0), "status": p.get("status") or "",
             "prio": p.get("priority") or "DEFAULT", "hoster": (p.get("hosts") or [])[:3],
             "offline": p.get("offlineCount") or 0} for p in found[:MAX]]
    answer = {"ok": True, "pakete": rows, "anzahl": len(found)}
    if art == "sammler":
        answer["sammelt"] = bool(_optional("/linkgrabberv2/isCollecting", False))
    else:
        answer["captcha"] = len(_optional("/captcha/list", []) or [])
    return answer


def files(art, package):
    area = _area(art)
    q = {"bytesTotal": True, "enabled": True, "host": True, "priority": True, "status": True,
         "packageUUIDs": _ids([package]), "maxResults": -1, "startAt": 0}
    q.update(dict.fromkeys(("bytesLoaded", "finished", "running", "speed", "eta") if art == "downloads" else ("availability",), True))
    found = call(f"/{area}/queryLinks", q) or []
    return {"ok": True, "dateien": [
        {"id": str(f.get("uuid")), "name": f.get("name") or "", "gesamt": max(f.get("bytesTotal") or 0, 0),
         "geladen": max(f.get("bytesLoaded") or 0, 0), "an": f.get("enabled") is not False,
         "fertig": bool(f.get("finished")), "laeuft": bool(f.get("running")), "tempo": max(f.get("speed") or 0, 0),
         "status": f.get("status") or "", "hoster": f.get("host") or "", "online": f.get("availability") or ""}
        for f in found[:5000]]}


def act(data):
    art, action, value = data.get("art"), data.get("aktion"), data.get("wert")
    area = _area(art)
    if action == "aufraeumen" and art == "downloads":
        call(f"/{area}/cleanup", [], [], "DELETE_FINISHED", "REMOVE_LINKS_ONLY", "ALL")
        return "Fertige Einträge entfernt, die Dateien bleiben."
    if action == "leeren" and art == "sammler":
        call(f"/{area}/clearList")
        return "Linksammler geleert."
    links, pkgs = _ids(data.get("dateien") or []), _ids(data.get("pakete") or [])
    if not links and not pkgs:
        raise WatchError("Nichts ausgewählt.")
    if action in ("an", "aus"):
        call(f"/{area}/setEnabled", action == "an", links, pkgs)
        return "Wird geladen." if action == "an" else "Wird übersprungen."
    if action == "entfernen":
        call(f"/{area}/removeLinks", links, pkgs)
        return "Aus der Liste entfernt."
    if action == "prio":
        if value not in PRIORITIES:
            raise WatchError("Unbekannte Priorität.")
        call(f"/{area}/setPriority", value, links, pkgs)
        return "Priorität geändert."
    if action == "starten":
        if art == "sammler":
            call(f"/{area}/moveToDownloadlist", links, pkgs)
            call("/downloadcontroller/start")
            return "In die Downloads übernommen."
        call(f"/{area}/forceDownload", links, pkgs)
        return "Wird sofort geladen."
    if action == "uebernehmen" and art == "sammler":
        call(f"/{area}/moveToDownloadlist", links, pkgs)
        return "In die Downloads übernommen."
    if action == "pruefen":
        call(f"/{area}/startOnlineStatusCheck", links, pkgs)
        return "Verfügbarkeit wird geprüft."
    if action == "neu" and art == "downloads":
        call(f"/{area}/resetLinks", links, pkgs)
        return "Zurückgesetzt."
    if action == "name" and len(pkgs) == 1 and not links:
        name = " ".join(str(value or "").split())[:200]
        if not name:
            raise WatchError("Bitte einen Namen eintragen.")
        call(f"/{area}/renamePackage", pkgs[0], name)
        return "Umbenannt."
    if action == "ordner" and pkgs and not links:
        if not isinstance(value, str) or not value.strip():
            raise WatchError("Bitte einen Ordner eintragen.")
        folder = clean_folder(value, "")
        call(f"/{area}/setDownloadDirectory", folder, pkgs)
        ordner.used(folder)
        return "Zielordner geändert."
    raise WatchError("Ungültige Anfrage.")


def settings():
    get = lambda key: call("/config/get", SETTINGS, None, key)
    return {"ok": True, "gleichzeitig": get("MaxSimultaneDownloads"), "je_hoster": get("MaxSimultaneDownloadsPerHost"),
            "bremse": bool(get("DownloadSpeedLimitEnabled")), "tempo": round((get("DownloadSpeedLimit") or 0) / 1e6, 1)}


def save_settings(data):
    try:
        many, per_host, limit = int(data.get("gleichzeitig")), int(data.get("je_hoster")), float(data.get("tempo"))
    except (TypeError, ValueError):
        raise WatchError("Bitte nur Zahlen eintragen.")
    if not (1 <= many <= 20 and 1 <= per_host <= 20 and 0.1 <= limit <= 2000):
        raise WatchError("Erlaubt sind 1 bis 20 Downloads und 0,1 bis 2000 MB/s.")
    for key, value in (("MaxSimultaneDownloads", many), ("MaxSimultaneDownloadsPerHost", per_host),
                       ("DownloadSpeedLimit", int(limit * 1e6)), ("DownloadSpeedLimitEnabled", data.get("bremse") is True)):
        if call("/config/set", SETTINGS, None, key, value) is False:
            raise WatchError("JDownloader hat eine Einstellung nicht angenommen.")
    return "Einstellungen gespeichert."
