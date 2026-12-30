"""Verwaltung: Entpacken, Archivpasswoerter, Accounts, Benutzer, Einstellungen und JDownloader selbst.

Alles hier ist Administratoren vorbehalten. Einzige Ausnahme ist die gemeinsame Liste der Archivpasswoerter:
ansehen und ergaenzen darf sie jeder Benutzer, loeschen nur ein Administrator.
"""
import re, time

import fragen
import hintergrund
from waechter import WatchError, call, clean_folder

GENERAL = ("org.jdownloader.settings.GeneralSettings", None)
GRABBER = ("org.jdownloader.gui.views.linkgrabber.addlinksdialog.LinkgrabberSettings", None)
EXTRACT = "org.jdownloader.extensions.extraction.ExtractionConfig"
EXTRACT_STORE = "cfg/org.jdownloader.extensions.extraction.ExtractionExtension"
_store = {}
# Regeln fuer JDownloaders eigene Liste "nicht entpacken". Verglichen wird immer der ganze Pfad im Archiv mit "/" davor.
VIDEO = "mkv|mp4|m4v|avi|wmv|mov|mpe?g|ts|m2ts|vob|webm"
SKIP = [rf"(?i).*/sample(?:/|/.*\.(?:{VIDEO}|jpe?g|png|nfo|sfv))?",   # Ordner "Sample"
        rf"(?i).*/(?:sample|sample-[^/]*|[^/]*[._-]sample)\.(?:{VIDEO})",  # einzelne Probedateien
        r"(?i).*\.(?:url|website|webloc|lnk)"]                          # Internet-Links und Verknuepfungen


def _extract():
    """Name und Ablage der Entpack-Einstellungen, wie JDownloader sie selbst nennt."""
    if not _store:
        found = call("/config/query", {"pattern": ".*ExtractionConfig\\.PasswordList", "includeExtensions": True}) or []
        hit = next((e for e in found if isinstance(e, dict) and e.get("interfaceName")), {})
        _store["wo"] = (hit.get("interfaceName") or EXTRACT, hit.get("storage") or EXTRACT_STORE)
    return _store["wo"]


def _get(where, key):
    return call("/config/get", *where, key)


def _set(where, key, value):
    if call("/config/set", *where, key, value) is False:
        raise WatchError("JDownloader hat eine Einstellung nicht angenommen.")


def _password_list():
    found = _get(_extract(), "PasswordList")
    if found is None:
        raise WatchError("Die Passwortliste ist gerade nicht verfügbar. Ist das Entpacken in JDownloader eingeschaltet?")
    return [p for p in found if isinstance(p, str)]


fragen.passwords = _password_list


def settings():
    get = lambda key: _get(GENERAL, key)
    return {"gleichzeitig": get("MaxSimultaneDownloads"), "je_hoster": get("MaxSimultaneDownloadsPerHost"),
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
        _set(GENERAL, key, value)
    return "Einstellungen gespeichert."


def _extraction():
    w = _extract()
    queue = [{"auftrag": str(a.get("controllerId", -1)), "name": a.get("archiveName") or "", "laeuft": a.get("controllerStatus") == "RUNNING"}
             for a in call("/extraction/getQueue") or []]
    delete = _get(w, "DeleteArchiveFilesAfterExtractionAction")
    return {"auto": bool(_get(GRABBER, "AutoExtractionEnabled")), "loeschen": delete not in (None, "NO_DELETE"),
            "links": bool(_get(w, "DeleteArchiveDownloadlinksAfterExtraction")), "tief": bool(_get(w, "DeepExtractionEnabled")),
            "beifang": set(SKIP) <= set(_get(w, "BlacklistPatterns") or []),
            "eigener": bool(_get(w, "CustomExtractionPathEnabled")), "ordner": _get(w, "CustomExtractionPath") or "", "schlange": queue}


def _save_extraction(data):
    w, own = _extract(), data.get("eigener") is True
    folder = clean_folder(str(data.get("ordner") or ""), "") if own and str(data.get("ordner") or "").strip() else ""
    if own and not folder:
        raise WatchError("Bitte einen Ordner zum Entpacken eintragen.")
    _set(GRABBER, "AutoExtractionEnabled", data.get("auto") is True)
    # nur bei einer Aenderung setzen, damit eine feinere Wahl aus JDownloader (Papierkorb) erhalten bleibt
    if data.get("loeschen") is not (_get(w, "DeleteArchiveFilesAfterExtractionAction") not in (None, "NO_DELETE")):
        _set(w, "DeleteArchiveFilesAfterExtractionAction", "NULL" if data.get("loeschen") is True else "NO_DELETE")
    _set(w, "DeleteArchiveDownloadlinksAfterExtraction", data.get("links") is True)
    _set(w, "DeepExtractionEnabled", data.get("tief") is True)
    if isinstance(data.get("beifang"), bool):   # eigene Regeln aus JDownloader bleiben stehen
        now = _get(w, "BlacklistPatterns") or []
        new = [r for r in now if r not in SKIP] + (SKIP if data["beifang"] else [])
        if new != now:
            _set(w, "BlacklistPatterns", new)
    if folder:
        _set(w, "CustomExtractionPath", folder)
    _set(w, "CustomExtractionPathEnabled", own)
    return "Einstellungen gespeichert."


def _accounts():
    found = call("/accountsV2/listAccounts", {"userName": True, "validUntil": True, "trafficLeft": True, "trafficMax": True,
                                              "enabled": True, "valid": True, "error": True, "startAt": 0, "maxResults": -1}) or []
    num = lambda v: v if isinstance(v, (int, float)) and v >= 0 else None
    return [{"id": str(a.get("uuid")), "anbieter": a.get("hostname") or "", "name": a.get("username") or "", "an": bool(a.get("enabled")),
             "ok": bool(a.get("valid")), "fehler": a.get("errorString") or a.get("errorType") or "",
             "bis": num(a.get("validUntil")), "rest": num(a.get("trafficLeft")), "max": num(a.get("trafficMax"))} for a in found]


def _account_action(action, data):
    if action == "neu":
        host, user, pw = (str(data.get(k) or "").strip() for k in ("anbieter", "name", "passwort"))
        if not host or not (user or pw):
            raise WatchError("Bitte Anbieter, Benutzername und Passwort eintragen.")
        if host not in (call("/accountsV2/listPremiumHosterUrls") or {}):
            raise WatchError("Diesen Anbieter kennt JDownloader nicht. Bitte aus der Liste wählen.")
        call("/accountsV2/addAccount", host, user, pw)
        return "Account hinzugefügt, er wird jetzt geprüft."
    aid = str(data.get("id") or "")
    if not aid.isdigit():
        raise WatchError("Unbekannter Account.")
    if action == "aendern":
        if not call("/accountsV2/setUserNameAndPassword", int(aid), str(data.get("name") or "").strip(), str(data.get("passwort") or "").strip()):
            raise WatchError("Diesen Account gibt es nicht mehr.")
        call("/accountsV2/refreshAccounts", [int(aid)])
        return "Zugangsdaten geändert."
    paths = {"an": ("enableAccounts", "Account eingeschaltet."), "aus": ("disableAccounts", "Account ausgeschaltet."),
             "pruefen": ("refreshAccounts", "Account wird geprüft."), "loeschen": ("removeAccounts", "Account entfernt.")}
    if action not in paths:
        raise WatchError("Ungültige Anfrage.")
    call("/accountsV2/" + paths[action][0], [int(aid)])
    return paths[action][1]


def read(part, server, me):
    if part == "passwoerter":
        return {"ok": True, "passwoerter": _password_list()}
    me.need_admin()
    if part == "entpacken":
        return {"ok": True, **_extraction()}
    if part == "ablage":
        return {"ok": True, "an": server.filing.on}
    if part == "accounts":
        return {"ok": True, "accounts": _accounts()}
    if part == "anbieter":
        return {"ok": True, "anbieter": sorted(call("/accountsV2/listPremiumHosterUrls") or {})}
    if part == "benutzer":
        try:
            targets, problem = hintergrund.services(), ""
        except WatchError as e:
            targets, problem = [], str(e)
        return {"ok": True, "benutzer": server.users.listing(), "ziele": targets, "problem": problem, "ich": me.id}
    if part == "tempo":
        plan = server.background.plan
        return {"ok": True, **settings(), "plan": {k: plan[k] for k in ("an", "von", "bis", "tempo")}, "uhr": time.strftime("%H:%M")}
    if part == "jdownloader":
        return {"ok": True, "update": bool(call("/update/isUpdateAvailable")), "version": call("/jd/getCoreRevision")}
    raise WatchError("Unbekannter Bereich.")


def act(data, server, me):
    part, action = data.get("teil"), data.get("aktion")
    if part == "passwoerter" and action == "neu":
        new = [p.strip() for p in str(data.get("passwort") or "").splitlines() if p.strip()][:200]
        if not new or any(len(p) > 500 for p in new):
            raise WatchError("Bitte ein Passwort eintragen.")
        for p in reversed(new):
            call("/extraction/addArchivePassword", p)
        return "Passwort gespeichert." if len(new) == 1 else f"{len(new)} Passwörter gespeichert."
    me.need_admin()
    if part == "passwoerter" and action == "loeschen":
        now, gone = _password_list(), str(data.get("passwort") or "")
        if gone not in now:
            raise WatchError("Dieses Passwort steht nicht mehr in der Liste.")
        _set(_extract(), "PasswordList", [p for p in now if p != gone])
        return "Passwort entfernt."
    if part == "entpacken" and action == "speichern":
        return _save_extraction(data)
    if part == "entpacken" and action == "abbrechen":
        job = str(data.get("auftrag") or "")
        if not job.isdigit() or not call("/extraction/cancelExtraction", int(job)):
            raise WatchError("Das wird nicht mehr entpackt.")
        return "Entpacken abgebrochen."
    if part == "ablage" and action == "speichern":
        return server.filing.switch(data.get("an") is True)
    if part == "accounts":
        return _account_action(action, data)
    if part == "tempo" and action == "speichern":
        return save_settings(data)
    if part == "tempo" and action == "plan":
        return server.background.set_plan(data)
    if part == "benutzer":
        uid = str(data.get("id") or "")
        if action == "speichern":
            server.users.change(uid, str(data.get("ordner") or ""), str(data.get("melden") or ""), data.get("freigaben"), data.get("oberflaeche"))
            return "Benutzer gespeichert."
        if action == "code":
            server.users.new_code(uid)
            return "Neuer Code erstellt. Der alte gilt nicht mehr."
        if action == "loeschen":
            server.users.remove(uid)
            return "Benutzer entfernt. Bei der nächsten Anmeldung wird er neu angelegt."
        if action == "test":
            target = str(data.get("melden") or "")
            if not re.fullmatch(r"(notify|persistent_notification)\.[a-z0-9_]+", target):
                raise WatchError("Bitte zuerst ein Ziel wählen.")
            hintergrund.notify(target, "JDownloader", "Testmeldung, alles in Ordnung.")
            return "Testmeldung gesendet."
    if part == "jdownloader":
        if action == "suchen":
            call("/update/runUpdateCheck")
            return "Suche läuft. Das Ergebnis erscheint gleich."
        if action == "aktualisieren":
            call("/update/restartAndUpdate")
            return "JDownloader wird aktualisiert und startet neu."
        if action == "neustart":
            call("/system/restartJD")
            return "JDownloader startet neu."
    raise WatchError("Ungültige Anfrage.")
