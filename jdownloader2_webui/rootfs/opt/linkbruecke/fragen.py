"""Rueckfragen von JDownloader (Passwort, Datei vorhanden, Ja/Nein) anzeigen und die Antwort zurueckgeben.

Sie laufen in derselben Liste wie die Captchas, ihre Kennung beginnt mit "d". JDownloader nimmt immer nur
die Antwort auf die neueste Frage an, deshalb steht die neueste vorn.

Passwoerter fuer Links: Zuerst werden die neuesten TRIES aus der gemeinsamen Liste probiert. Mehr nicht, weil
viele Anbieter nach wenigen Fehlversuchen abbrechen und dann niemand mehr gefragt wuerde. Bei Archiven probiert
JDownloader die Liste selbst durch, bevor er fragt.
"""
import html, re, threading, time

from waechter import Unreachable, WatchError, call

EXISTS = [("OVERWRITE_FILE", "Überschreiben"), ("AUTO_RENAME", "Umbenennen"), ("SKIP_FILE", "Überspringen")]
LINK_PASSWORDS = ("AskCrawlerPasswordDialogInterface", "AskDownloadPasswordDialogInterface", "AskContainerPasswordDialogInterface")
TRIES, FORGET = 2, 1800
_known, _types, _tried, _lock = {}, {}, {}, threading.RLock()
passwords = lambda: []  # setzt der Server auf die gemeinsame Passwortliste


def _plain(text):
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", str(text or ""))
    return html.unescape(re.sub(r"</?[a-zA-Z][^>]*>", "", text)).strip()[:3000]


def _fetch(did):
    if did in _known:
        return _known[did]
    d = call("/dialogs/get", did, False, True, timeout=10) or {}
    kind, p = str(d.get("type") or ""), d.get("properties") or {}
    if kind not in _types:
        try:
            _types[kind] = set((call("/dialogs/getTypeInfo", kind, timeout=10) or {}).get("in") or {})
        except WatchError:
            return _shape(did, kind, p, set())
    _known[did] = _shape(did, kind, p, _types[kind])
    return _known[did]


HINT = "Links wurden übersprungen"  # reiner Hinweis, haelt aber den Download auf, bis ihn jemand wegklickt
UNSOLVABLE = "External solver required"


def _waiting_link():
    """Download, der gerade am Captcha haengt. Der Hinweis von JDownloader nennt ihn nicht."""
    found = call("/downloadsV2/queryLinks", {"status": True, "running": True, "url": True, "maxResults": -1, "startAt": 0}, timeout=10) or []
    hits = [l for l in found if "captcha" in str(l.get("status") or "").lower()]
    return next((l for l in hits if l.get("running")), hits[0] if len(hits) == 1 else {})


def _unsolvable(job):
    link = _waiting_link()
    kind = (re.search(r"'([^'\n]{3,40})'", job["text"]) or ["", "Diese Art Captcha"])[1]
    url = str(link.get("url") or "")
    job.update(titel="Captcha nur im Browser lösbar", fuer=link.get("uuid"), knoepfe=[["ok", "Verstanden"]],
               text=f"Der Anbieter verlangt ein Captcha, das JDownloader nicht anzeigen kann ({kind}). Der Download wird übersprungen. "
                    "Du kannst die Datei direkt auf der Seite des Anbieters laden.")
    if re.match(r"https?://", url):
        job.update(seite=url, hoster=url.split("/")[2].removeprefix("www."))
    return job


def _shape(did, kind, p, wanted):
    name = kind.rsplit(".", 1)[-1]
    get = lambda *keys: next((str(p[k]) for k in keys if p.get(k) not in (None, "")), "")
    job = {"id": f"d{did}", "art": "frage", "titel": _plain(get("title")) or "JDownloader fragt", "text": _plain(get("message")),
           "hoster": get("pluginhost", "linkhost", "host", "domain") or "JDownloader", "hinweis": "", "rest": -1, "felder": [], "knoepfe": [],
           "typ": name, "daten": p}
    job["angaben"] = [[label, value] for label, value in (
        ("Adresse", get("url")), ("Archiv", get("archivename")), ("Datei", get("linkname") or get("filepath") or get("file")),
        ("Paket", get("packagename"))) if value]
    if job["titel"].startswith(UNSOLVABLE):
        return _unsolvable(job)
    ok, cancel = _plain(get("okbuttontext")) or "Weiter", _plain(get("cancelbuttontext")) or "Abbrechen"
    if {"username", "password"} <= wanted:
        job["felder"] = [{"id": "username", "name": "Benutzername", "art": "text"}, {"id": "password", "name": "Passwort", "art": "password"},
                         {"id": "rememberselected", "name": "Merken", "art": "checkbox"}]
        job["knoepfe"] = [["ok", ok], ["nein", cancel]]
    elif "text" in wanted:
        secret = "Password" in name
        job["felder"] = [{"id": "text", "name": "Passwort" if secret else "Antwort", "art": "text", "wert": get("defaultmessage")}]
        if secret and name in LINK_PASSWORDS:
            job["felder"].append({"id": "liste", "name": "In die gemeinsame Passwortliste aufnehmen", "art": "checkbox"})
        job["knoepfe"] = [["ok", ok], ["nein", cancel]]
    elif name == "IfFileExistsDialogInterface":
        job["knoepfe"] = [list(x) for x in EXISTS]
        job["felder"] = [{"id": "dontshowagainselected", "name": "Für dieses Paket merken", "art": "checkbox"}]
        job["text"] = job["text"] or "Diese Datei gibt es schon. Was soll passieren?"
    elif name.startswith("Confirm") or name == "AskToUsePremiumDialogInterface":
        job["knoepfe"] = [["ok", _plain(get("okbuttontext")) or "Ja"], ["nein", _plain(get("cancelbuttontext")) or "Nein"]]
    elif name == "MessageDialogInterface":
        job["knoepfe"] = [["ok", "OK"]]
    return job


def _untried(job):
    """Passwoerter aus der Liste, die fuer diesen Link noch nicht dran waren."""
    if job["typ"] not in LINK_PASSWORDS:
        return [], []
    p, now = job["daten"], time.time()
    key = (job["typ"], str(p.get("url") or p.get("linkid") or p.get("file") or job["id"]))
    for k in [k for k, (_, t) in _tried.items() if now - t > FORGET]:
        del _tried[k]
    done = _tried.setdefault(key, ([], now))[0]
    try:
        return [w for w in passwords() if w not in done], done
    except (WatchError, Unreachable):
        return [], done


def try_list():
    """Neueste Frage mit dem naechsten Passwort aus der Liste beantworten."""
    with _lock:
        found = _open()
        if not found:
            return
        if found[0]["titel"] == HINT:
            call("/dialogs/answer", int(found[0]["id"][1:]), {"closereason": "OK", "dontshowagainselected": True})
            return
        left, done = _untried(found[0])
        if left and len(done) < TRIES:
            done.append(left[0])  # vorher merken: kein Passwort zweimal
            call("/dialogs/answer", int(found[0]["id"][1:]), {"closereason": "OK", "text": left[0], "dontshowagainselected": False})


def jobs():
    """Offene Fragen fuer Menschen, ohne die, fuer die gerade noch die Liste probiert wird."""
    with _lock:
        out = []
        for job in _open():
            if job["titel"] == HINT:
                continue
            left, done = _untried(job)
            if not (left and len(done) < TRIES):
                out.append(job)
        return out


def _open():
    try:
        ids = [i for i in call("/dialogs/list", timeout=10) or [] if isinstance(i, int)]
    except (WatchError, Unreachable):
        return []
    for old in set(_known) - set(ids):
        _known.pop(old, None)
    out = []
    for i in sorted(ids, reverse=True):
        try:
            out.append(_fetch(i))
        except (WatchError, Unreachable):
            continue  # gerade beantwortet
    return out


def owner(job, owners):
    """Wessen Link hat die Frage ausgeloest? "" = unbekannt, dann sehen sie die Administratoren."""
    p = job["daten"]
    if job.get("fuer"):
        return owners.of_link(job["fuer"])
    if str(p.get("linkid") or "").lstrip("-").isdigit():
        return owners.of_link(int(p["linkid"]))
    if p.get("archivelinkids"):
        for i in re.findall(r"\d{5,}", str(p["archivelinkids"])):
            who = owners.of_link(int(i))
            if who:
                return who
        return ""
    if str(p.get("packageid") or "").isdigit():
        return owners.of_package(int(p["packageid"]))
    return owners.of_address(str(p.get("url") or ""))


def public(job, me):
    out = {k: v for k, v in job.items() if k not in ("daten", "typ", "fuer")}
    if job["typ"] in LINK_PASSWORDS:
        left, done = _untried(job)
        if done:
            out["hinweis"] = "Ein Passwort hat schon nicht gepasst." if len(done) == 1 else f"{len(done)} Passwörter haben schon nicht gepasst."
        out["vorschlaege"] = left[:30]
    elif job["typ"] == "ExtractPasswordDialogInterface":
        out["hinweis"] = "Aus der Passwortliste hat keins gepasst. Passt deine Eingabe, nimmt JDownloader sie dort auf."
    return out


def answer(job, data):
    did, button = int(job["id"][1:]), str(data.get("antwort") or "")
    given = data.get("felder") if isinstance(data.get("felder"), dict) else {}
    if data.get("aktion") == "ueberspringen":
        button = "nein"
    if button != "nein" and button not in [b[0] for b in job["knoepfe"]]:
        raise WatchError("Diese Frage lässt sich nur in der JDownloader-Oberfläche beantworten.")
    reply = {"closereason": "CANCEL" if button == "nein" else "OK", "dontshowagainselected": False}
    if button != "nein":
        for f in job["felder"]:
            value = given.get(f["id"])
            reply[f["id"]] = value is True if f["art"] == "checkbox" else str(value or "")[:1000]
        if any(f["art"] == "text" and f["name"] == "Passwort" and not reply[f["id"]].strip() for f in job["felder"]):
            raise WatchError("Bitte das Passwort eingeben.")
        if button in dict(EXISTS):
            reply["action"] = button
    keep = reply.pop("liste", False)
    try:
        call("/dialogs/answer", did, reply)
    except WatchError:
        now = call("/dialogs/list", timeout=10) or []
        if did in now:
            raise WatchError("JDownloader hat inzwischen eine neuere Frage. Bitte zuerst die beantworten.")
        raise WatchError("Diese Frage ist schon beantwortet oder abgelaufen.")
    _known.pop(did, None)
    if button != "nein" and reply.get("text") and "Password" in job["typ"]:
        if job["typ"] in LINK_PASSWORDS:
            _untried(job)[1].append(reply["text"])
        if keep:
            call("/extraction/addArchivePassword", reply["text"].strip())
    return "Abgebrochen." if button == "nein" else "Antwort gesendet."
