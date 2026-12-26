"""Downloadliste und Linksammler: Anzeigen und alle Aktionen darauf."""
import base64, json, re

import ablage
import ordner
from waechter import Unreachable, WatchError, call

AREAS = {"downloads": "downloadsV2", "sammler": "linkgrabberv2"}
PRIORITIES = ("HIGHEST", "HIGHER", "HIGH", "DEFAULT", "LOW", "LOWER", "LOWEST")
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


def _optional(path, default, *params):
    """Nebenangaben: fehlt die Funktion in JDownloader, geht die Liste trotzdem."""
    try:
        answer = call(path, *params, timeout=10)
        return default if answer is None else answer
    except (WatchError, Unreachable):
        return default


def _name(value, what):
    """Datei- oder Paketname ohne Zeichen, die einen anderen Ordner ergeben koennten."""
    name = " ".join(re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(value or "")).split())[:200].strip()
    if not name.strip(". "):
        raise WatchError(f"Bitte einen {what} eintragen.")
    return name


def packages(art, owners, me, everything):
    area = _area(art)
    q = {"bytesTotal": True, "childCount": True, "enabled": True, "saveTo": True, "priority": True, "hosts": True,
         "status": True, "maxResults": -1, "startAt": 0}
    extra = ("bytesLoaded", "eta", "finished", "running", "speed") if art == "downloads" else (
        "availableOnlineCount", "availableOfflineCount")
    q.update(dict.fromkeys(extra, True))
    found = call(f"/{area}/queryPackages", q) or []
    view = owners.scope(area, me, everything)
    if view is not None:
        found = [p for p in found if p.get("uuid") in view]
    who = owners.names(area) if view is None and me.admin else {}
    rows = [{"id": str(p.get("uuid")), "name": p.get("name") or "Ohne Namen", "ordner": p.get("saveTo") or "",
             "gesamt": max(p.get("bytesTotal") or 0, 0), "geladen": max(p.get("bytesLoaded") or 0, 0),
             "dateien": p.get("childCount") or 0, "an": p.get("enabled") is True, "fertig": bool(p.get("finished")),
             "laeuft": bool(p.get("running")), "tempo": max(p.get("speed") or 0, 0), "status": p.get("status") or "",
             "prio": p.get("priority") or "DEFAULT", "hoster": (p.get("hosts") or [])[:3],
             "offline": p.get("offlineCount") or 0, "online": p.get("onlineCount") or 0, "von": who.get(p.get("uuid"), "")}
            for p in found[:MAX]]
    answer = {"ok": True, "pakete": rows, "anzahl": len(found)}
    if art == "sammler":
        answer["sammelt"] = bool(_optional("/linkgrabberv2/isCollecting", False))
    elif me.admin:
        mark = _optional("/downloadsV2/getStopMark", -1)
        answer["stopp"] = mark if isinstance(mark, int) and mark > 0 else 0
    return answer


def files(art, package, owners, me, everything, suggest=False):
    area = _area(art)
    links, pkgs = owners.pick(area, me, everything, [], _ids([package]))
    q = {"bytesTotal": True, "enabled": True, "host": True, "priority": True, "status": True, "jobUUID": True,
         "packageUUIDs": _ids([package]), "maxResults": -1, "startAt": 0}
    q.update(dict.fromkeys(("bytesLoaded", "finished", "running", "speed", "eta", "extractionStatus") if art == "downloads"
                           else ("availability", "variants", "variantID", "variantName"), True))
    found = call(f"/{area}/queryLinks", q) or []
    if not pkgs:
        found = [f for f in found if f.get("uuid") in links]
    extra = {}
    if suggest:
        name = (call(f"/{area}/queryPackages", {"packageUUIDs": _ids([package]), "maxResults": -1, "startAt": 0}) or [{}])[0].get("name") or ""
        extra["vorschlag"] = ablage.title(name, [f.get("name") or "" for f in found])
    return {"ok": True, **extra, "dateien": [
        {"id": str(f.get("uuid")), "name": f.get("name") or "", "gesamt": max(f.get("bytesTotal") or 0, 0),
         "geladen": max(f.get("bytesLoaded") or 0, 0), "an": f.get("enabled") is True,
         "fertig": bool(f.get("finished")), "laeuft": bool(f.get("running")), "tempo": max(f.get("speed") or 0, 0),
         "status": f.get("status") or "", "hoster": f.get("host") or "", "online": f.get("availability") or "",
         "entpackt": f.get("extractionStatus") or "", "wahl": bool(f.get("variants")),
         "zugeordnet": (f.get("jobUUID") or -1) > 0,
         "variante": (f.get("variant") or {}).get("name") or ""}
        for f in found[:5000]]}


def variants(link, owners, me, everything):
    links, _ = owners.pick("linkgrabberv2", me, everything, _ids([link]), [])
    return {"ok": True, "varianten": [{"id": v.get("id"), "name": v.get("name") or v.get("id")}
                                      for v in call("/linkgrabberv2/getVariants", links[0]) or []]}


def _archives(links, pkgs):
    return call("/extraction/getArchiveInfo", links, pkgs) or []


def archives(art, package, owners, me, everything):
    """Archive eines Pakets samt Stand des Entpackens und den dafuer eingetragenen Passwoertern."""
    found = _archives(*owners.pick(_area(art), me, everything, [], _ids([package])))[:200]
    ids = [a.get("archiveId") for a in found]
    sets = {s.get("archiveId"): s for s in _optional("/extraction/getArchiveSettings", [], ids) if isinstance(s, dict)} if ids else {}
    out = []
    for a in found:
        s, states = sets.get(a.get("archiveId"), {}), (a.get("states") or {}).values()
        out.append({"id": a.get("archiveId"), "name": a.get("archiveName") or "", "stand": a.get("controllerStatus") or "NA",
                    "auftrag": str(a.get("controllerId", -1)), "fehlt": sum(v == "MISSING" for v in states),
                    "offen": sum(v == "INCOMPLETE" for v in states), "passwoerter": s.get("passwords") or [],
                    "auto": s.get("autoExtract")})
    return {"ok": True, "archive": out}


def add(data, links, owners, me):
    """Links, Click'n'Load oder .dlc als eigenen Auftrag uebergeben, damit der Besitzer bekannt bleibt."""
    q = {"assignJobID": True, "overwritePackagizerRules": False}
    text = lambda k: data[k].strip() if isinstance(data.get(k), str) else ""
    if links is not None:
        q["links"], done = "\r\n".join(links), f"{len(links)} Link(s) an JDownloader gesendet."
    elif text("jk") or text("k"):
        cnl = {k: data[k] for k in ("crypted", "jk", "k") if text(k)}
        cnl["crypted"] = text("crypted").replace(" ", "+")  # manche Seiten schicken das Plus unverschluesselt
        q["links"] = "http://dummycnl.jdownloader.org/" + json.dumps(cnl).encode().hex().upper()
        done = "Click'n'Load an JDownloader gesendet."
    else:
        dlc = text("crypted").replace(" ", "+")
        q["dataURLs"] = ["data:application/dlc;base64," + base64.b64encode(dlc.encode()).decode()]
        done = "Click'n'Load an JDownloader gesendet."
    if re.match(r"(?i)https?://", text("source")):
        q["sourceUrl"] = text("source")
    if text("package"):
        q["packageName"] = _name(text("package"), "Paketnamen")
    if text("passwords"):
        q["extractPassword"] = text("passwords")[:500]
    folder = me.allow_folder(text("ordner")) if text("ordner") else me.base()
    if folder:
        q["destinationFolder"] = folder
        q["overwritePackagizerRules"] = bool(text("ordner")) or not me.admin
    answer = call("/linkgrabberv2/addLinks", q)
    job = answer.get("id") if isinstance(answer, dict) else None
    if not job:
        raise WatchError("JDownloader hat die Links nicht angenommen.")
    owners.add(job, me, links)
    if text("ordner"):
        ordner.used(me, folder)
    return done


def run_if_stopped():
    if str(call("/downloadcontroller/getCurrentState") or "") in ("IDLE", "STOPPED_STATE"):
        call("/downloadcontroller/start")


def _move(area, me, owners, everything, pkgs, where):
    """Pakete in der sichtbaren Reihenfolge verschieben."""
    order = [p.get("uuid") for p in call(f"/{area}/queryPackages", {"maxResults": -1, "startAt": 0}) or []]
    view = owners.scope(area, me, everything)
    seen = [p for p in order if view is None or p in view]
    chosen = [p for p in seen if p in pkgs]
    rest = [p for p in seen if p not in pkgs]
    if not chosen or not rest:
        return
    first = sum(p in rest for p in seen[:seen.index(chosen[0])])  # so viele andere stehen davor
    last = sum(p in rest for p in seen[:seen.index(chosen[-1])])
    pos = {"anfang": 0, "ende": len(rest), "hoch": max(first - 1, 0), "runter": min(last + 1, len(rest))}[where]
    if pos:
        after = rest[pos - 1]
    else:  # vor das erste sichtbare Paket, bei gemeinsamer Liste also hinter dessen Vorgaenger
        before = [p for p in order[:order.index(rest[0])] if p not in pkgs]
        after = before[-1] if before else 0
    call(f"/{area}/movePackages", chosen, after)


def act(data, owners, me, everything, filing=None):
    art, action, value = data.get("art"), data.get("aktion"), data.get("wert")
    area = _area(art)
    pick = lambda whole=False: owners.pick(area, me, everything, links, pkgs, whole)
    if action in ("aufraeumen", "leeren", "offline"):  # wirkt nur auf das, was gerade sichtbar ist
        view, links, pkgs = owners.scope(area, me, everything), [], []
        if view is None:
            pkgs = [p.get("uuid") for p in call(f"/{area}/queryPackages", {"maxResults": -1, "startAt": 0}) or []]
        else:
            links = [l for ids, _ in view.values() for l in ids]
        if not links and not pkgs:
            return "Die Liste ist schon leer."
        if action == "leeren" and art == "sammler":
            call(f"/{area}/clearList") if view is None else call(f"/{area}/removeLinks", links, [])
            return "Linksammler geleert."
        if action == "aufraeumen" and art == "downloads":
            call(f"/{area}/cleanup", links, pkgs, "DELETE_FINISHED", "REMOVE_LINKS_ONLY", "SELECTED")
            return "Fertige Einträge entfernt, die Dateien bleiben."
        if action == "offline":
            call(f"/{area}/cleanup", links, pkgs, "DELETE_OFFLINE", "REMOVE_LINKS_ONLY", "SELECTED")
            return "Offline-Links entfernt."
        raise WatchError("Ungültige Anfrage.")
    if action == "stopp" and art == "downloads" and value is False:
        me.need_admin()
        call(f"/{area}/removeStopMark")
        return "Es wird wieder alles geladen."
    links, pkgs = _ids(data.get("dateien") or []), _ids(data.get("pakete") or [])
    if not links and not pkgs:
        raise WatchError("Nichts ausgewählt.")
    if action in ("hoch", "runter", "anfang", "ende") and pkgs and not links:
        pick(True)
        _move(area, me, owners, everything, pkgs, action)
        return "Reihenfolge geändert."
    if action == "name" and len(pkgs) == 1 and not links:
        name = _name(value, "Namen")
        pick(True)
        call(f"/{area}/renamePackage", pkgs[0], name)
        return "Umbenannt."
    if action == "ordner" and pkgs and not links:
        if not isinstance(value, str) or not value.strip():
            raise WatchError("Bitte einen Ordner eintragen.")
        folder = me.allow_folder(value)
        pick(True)
        call(f"/{area}/setDownloadDirectory", folder, pkgs)
        ordner.used(me, folder)
        return "Zielordner geändert."
    if action == "dateiname" and len(links) == 1 and not pkgs:
        name = _name(value, "Namen")
        pick()
        call(f"/{area}/renameLink", links[0], name)
        return "Umbenannt."
    if action == "variante" and len(links) == 1 and not pkgs and art == "sammler":
        pick()
        call(f"/{area}/setVariant", links[0], str(value or ""))
        return "Format geändert."
    if action == "zusammen":
        name = _name(value, "Paketnamen")
        if pkgs:
            pick(True)
            info = {p.get("uuid"): p for p in call(f"/{area}/queryPackages", {"saveTo": True, "maxResults": -1, "startAt": 0}) or []}
            folder = info.get(pkgs[0], {}).get("saveTo") or ""
        else:
            found = call(f"/{area}/queryLinks", {"maxResults": -1, "startAt": 0}) or []
            parent = next((l.get("packageUUID") for l in found if l.get("uuid") == links[0]), None)
            info = call(f"/{area}/queryPackages", {"saveTo": True, "packageUUIDs": [parent], "maxResults": -1, "startAt": 0}) or [{}]
            folder = info[0].get("saveTo") or ""
        links, pkgs = pick()
        call(f"/{area}/movetoNewPackage", links, pkgs, name, folder or None)
        return "Neues Paket erstellt."
    links, pkgs = pick()
    if filing and art == "sammler" and pkgs and action in ("starten", "uebernehmen"):
        filing.apply(set(pkgs))  # wer sofort auf Laden tippt, soll trotzdem den richtigen Ordner bekommen
    if action in ("an", "aus"):
        call(f"/{area}/setEnabled", action == "an", links, pkgs)
        if action == "an" and art == "downloads":
            run_if_stopped()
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
        # JDownloader startet beim Uebernehmen je nach Einstellung von selbst; ausgeschaltete Links laedt er nicht
        call(f"/{area}/setEnabled", False, links, pkgs)
        call(f"/{area}/moveToDownloadlist", links, pkgs)
        return "Übernommen. Geladen wird erst, wenn du dort auf Play tippst."
    if action == "pruefen":
        call(f"/{area}/startOnlineStatusCheck", links, pkgs)
        return "Verfügbarkeit wird geprüft."
    if action == "teilen":
        call(f"/{area}/splitPackageByHoster", links, pkgs)
        return "Nach Anbieter aufgeteilt."
    if action == "kopieren":
        found = call(f"/{area}/getDownloadUrls", links, pkgs, ["CUSTOM", "CONTENT", "CONTAINER", "ORIGIN"]) or {}
        if not found:
            raise WatchError("JDownloader gibt für diese Auswahl keine Links heraus.")
        return {"meldung": f"{len(found)} Link(s) kopiert.", "links": list(found)}
    if action == "neu" and art == "downloads":
        call(f"/{area}/resetLinks", links, pkgs)
        return "Zurückgesetzt."
    if action == "fortsetzen" and art == "downloads":
        call(f"/{area}/resumeLinks", links, pkgs)
        _optional(f"/{area}/unskip", None, links, pkgs, None)
        return "Wird fortgesetzt."
    if action == "stopp" and art == "downloads":
        me.need_admin()
        if pkgs:
            found = call(f"/{area}/queryLinks", {"packageUUIDs": pkgs[-1:], "maxResults": -1, "startAt": 0}) or []
            links = [l.get("uuid") for l in found]
        if not links:
            raise WatchError("In diesem Paket sind keine Dateien.")
        call(f"/{area}/setStopMark", links[-1], -1)
        return "Danach werden keine weiteren Downloads gestartet."
    if action == "linkpasswort":
        call(f"/{area}/setDownloadPassword", links, pkgs, str(value or "")[:500])
        return "Download-Passwort gespeichert."
    if action == "entpacken":
        if not call("/extraction/startExtractionNow", links, pkgs):
            raise WatchError("Kein vollständiges Archiv gefunden.")
        return "Wird entpackt."
    if action in ("abbrechen", "archivpasswort", "auto"):
        return _archive_action(action, value, _archives(links, pkgs), me)
    raise WatchError("Ungültige Anfrage.")


def _archive_action(action, value, found, me):
    if not found:
        raise WatchError("In dieser Auswahl ist kein Archiv.")
    if action == "abbrechen":
        jobs = [a["controllerId"] for a in found if a.get("controllerStatus") in ("RUNNING", "QUEUED")]
        done = [j for j in jobs if call("/extraction/cancelExtraction", j)]
        if not done:
            raise WatchError("Hier wird gerade nichts entpackt.")
        return "Entpacken abgebrochen."
    ids = [a.get("archiveId") for a in found]
    if action == "auto":
        for i in ids:
            call("/extraction/setArchiveSettings", i, {"autoExtract": value is True})
        return "Wird nach dem Laden entpackt." if value is True else "Wird nicht automatisch entpackt."
    password = str(value or "")
    if not password or len(password) > 500:
        raise WatchError("Bitte ein Passwort eintragen.")
    now = {s.get("archiveId"): s.get("passwords") or [] for s in call("/extraction/getArchiveSettings", ids) or []}
    for i in ids:
        call("/extraction/setArchiveSettings", i, {"passwords": [password] + [p for p in now.get(i, []) if p != password]})
    return "Passwort für das Paket gespeichert."
