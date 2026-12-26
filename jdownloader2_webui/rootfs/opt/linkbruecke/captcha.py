"""Captchas aus JDownloader anzeigen und die Antwort des Nutzers zurueckgeben. Geloest wird immer von Hand."""
import json, re

from waechter import Unreachable, WatchError, call

IMAGE = re.compile(r"^(?:data:)?(image/(?:png|gif|jpe?g|webp|bmp));base64,([A-Za-z0-9+/=\s]+)$")


def kind(name):
    n = (name or "").lower()
    if "recaptcha" in n:
        return "recaptcha"
    if "hcaptcha" in n:
        return "hcaptcha"
    if "oauth" in n or "keycaptcha" in n or "turnstile" in n or "cutcaptcha" in n:
        return "andere"
    if "multiclick" in n:
        return "mehrklick"
    if "click" in n:
        return "klick"
    return "bild" if "captcha" in n else "andere"


def _jobs():
    out = []
    for j in call("/captcha/list", timeout=10) or []:
        cid = j.get("id", j.get("ID"))
        if cid is not None:
            out.append({"id": str(cid), "hoster": j.get("hoster") or "", "art": kind(j.get("challengeType") or j.get("type")),
                        "hinweis": j.get("explain") or "", "link": j.get("link"), "rest": j.get("remaining") if isinstance(j.get("remaining"), int) else -1})
    return out


def _visible(owners, me, everything):
    """Captchas zu eigenen Links; Administratoren sehen auch die ohne bekannten Besitzer."""
    jobs = _jobs()
    if not (me.admin and (everything or not me.id)):
        jobs = [j for j in jobs if (who := owners.of_link(j["link"])) == me.id or me.admin and not who]
    return [{k: v for k, v in j.items() if k != "link"} for j in jobs]


def listing(owners, me, everything):
    return {"ok": True, "captchas": _visible(owners, me, everything)}


def _find(cid, owners, me):
    for j in _visible(owners, me, me.admin):
        if j["id"] == cid:
            return j
    raise WatchError("Dieses Captcha ist schon erledigt oder abgelaufen.")


def detail(cid, owners, me):
    job = _find(cid, owners, me)
    try:
        call("/captcha/keepAlive", int(cid), timeout=10)
    except (WatchError, Unreachable):
        pass
    if job["art"] in ("recaptcha", "hcaptcha"):
        d = call("/captcha/get", int(cid), "rawtoken")
        if not isinstance(d, dict) or not d.get("siteKey"):
            raise WatchError("JDownloader liefert zu diesem Captcha keine Angaben.")
        action = d.get("v3Action")
        try:
            action = json.loads(action) if isinstance(action, str) and action else None
        except ValueError:
            action = None
        job["widget"] = {"schluessel": str(d["siteKey"]), "seite": str(d.get("siteUrl") or d.get("contextUrl") or ""),
                         "unsichtbar": d.get("type") == "INVISIBLE", "enterprise": d.get("enterprise") is True,
                         "aktion": action if isinstance(action, dict) else None}
    elif job["art"] != "andere":
        d = call("/captcha/get", int(cid))
        m = IMAGE.match(d) if isinstance(d, str) else None
        if m:
            job["bild"] = f"data:{m[1]};base64," + re.sub(r"\s+", "", m[2])
        else:
            job["art"] = "andere"
    return {"ok": True, "captcha": job}


def act(data, owners, me):
    cid = str(data.get("id") or "")
    if not cid.isdigit():
        raise WatchError("Ungültige Anfrage.")
    art = _find(cid, owners, me)["art"]
    if data.get("aktion") == "ueberspringen":
        call("/captcha/skip", int(cid), "SINGLE")
        return "Captcha übersprungen."
    if data.get("aktion") != "loesen":
        raise WatchError("Ungültige Anfrage.")
    answer = data.get("antwort")
    if art in ("klick", "mehrklick"):
        try:
            points = [(int(p[0]), int(p[1])) for p in answer]
        except (TypeError, ValueError, IndexError):
            points = []
        if not 0 < len(points) <= 50:
            raise WatchError("Bitte die Stelle im Bild antippen.")
        x, y = zip(*points)
        text = json.dumps({"x": x[0], "y": y[0]} if art == "klick" else {"x": x, "y": y})
        ok = call("/captcha/solve", int(cid), text)
    else:
        text = answer.strip() if isinstance(answer, str) else ""
        if not text or len(text) > 20000:
            raise WatchError("Bitte die Lösung eingeben.")
        ok = call("/captcha/solve", int(cid), text, *(["rawtoken"] if art in ("recaptcha", "hcaptcha") else []))
    if ok is False:
        raise WatchError("JDownloader hat die Lösung nicht angenommen.")
    return "Lösung gesendet."
