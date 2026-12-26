"""Benutzer aus Home Assistant: eigener Kopplungscode, eigener Ordner, Benachrichtigung und Rechte."""
import hmac, json, os, re, secrets, threading, time
from pathlib import Path

import anmeldung, freigaben
from waechter import WatchError, clean_folder, default_folder

FILE = Path(os.environ.get("LB_USERS", "/config/linkbruecke_benutzer.json"))
CODE_FILE = Path(os.environ.get("LB_CODE_FILE", "/config/linkbruecke_code"))
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"


class Forbidden(WatchError):
    """Nur fuer Administratoren."""


def write(path, text):
    """Datei nur fuer die App lesbar und ohne halbe Zwischenstaende schreiben."""
    tmp = path.with_suffix(path.suffix + ".neu")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def fresh_code():
    raw = "".join(secrets.choice(LETTERS) for _ in range(16))
    return "-".join(raw[i:i + 4] for i in range(0, 16, 4))


def load_code():
    try:
        code = CODE_FILE.read_text().strip()
        if len(code) >= 12:
            return code
    except OSError:
        pass
    code = fresh_code()
    write(CODE_FILE, code + "\n")
    return code


def inside(path, folder):
    return path == folder or path.startswith(folder.rstrip("/") + "/")


class Me:
    """Wer fragt. id "" ist der Hauptcode, solange ihn noch kein Administrator uebernommen hat."""

    def __init__(self, uid="", data=None):
        data = data or {"admin": True, "haupt": True}
        self.id, self.name = uid, data.get("name") or ""
        self.admin, self.main = data.get("admin") is True, data.get("haupt") is True
        self.folder, self.notify = data.get("ordner") or "", data.get("melden") or ""
        self.shares = [p for p in data.get("freigaben") or [] if isinstance(p, str)]
        self.surface = data["oberflaeche"] is True if "oberflaeche" in data else self.admin  # JDownloader selbst unter /jd/

    def base(self):
        """Eigener Ordner, in den ohne andere Wahl geladen wird. Bei Administratoren leer, wenn der Standard gilt."""
        if self.folder or self.admin:
            return self.folder
        name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", self.name).strip(" .") or "Benutzer-" + self.id[:6]
        return default_folder().rstrip("/") + "/" + name

    def allow_folder(self, path):
        """Administratoren jeden Ordner, alle anderen nur freigegebene, auch nicht ueber Verknuepfungen darin."""
        path = clean_folder(path, "")
        if not self.admin:
            areas = self.areas()
            if not any(inside(path, a) for a in areas) or not any(inside(os.path.realpath(path), os.path.realpath(a)) for a in areas):
                raise Forbidden("Dieser Ordner ist für dich nicht freigegeben.")
        return path

    def areas(self):
        """Eigener Ordner, Freigaben aus der Verwaltung und aus RAIDPool."""
        return list(dict.fromkeys([self.base(), *self.shares, *freigaben.of(self.id)]))

    def need_admin(self):
        if not self.admin:
            raise Forbidden("Das darf nur ein Administrator.")


class Users:
    def __init__(self):
        self.lock, self.code, self.all = threading.RLock(), load_code(), {}
        try:
            data = json.loads(FILE.read_text())
            self.all = {k: v for k, v in data.items() if isinstance(v, dict)}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError):
            print("Link-Bruecke: Benutzerliste war nicht lesbar, bitte neu anmelden.", flush=True)

    def _save(self):
        write(FILE, json.dumps(self.all, ensure_ascii=False, indent=1))

    def signed_in(self, uid, name, admin):
        """Nach jeder Anmeldung: Name und Rechte aus Home Assistant uebernehmen."""
        with self.lock:
            u = self.all.setdefault(uid, {"seit": int(time.time())})
            u.update(name=str(name or "")[:80], admin=bool(admin), zuletzt=int(time.time()))
            if admin and not any(x.get("haupt") for x in self.all.values()):
                u["haupt"] = True  # bekommt den bisherigen Code, Favoriten und Ordner
            if not u.get("haupt") and not u.get("code"):
                u["code"] = fresh_code()
            self._save()

    @staticmethod
    def _allowed(u):
        return u.get("admin") is True or not anmeldung.only_admins()

    def by_id(self, uid):
        with self.lock:
            u = self.all.get(uid or "-")
            return Me(uid, u) if u and self._allowed(u) else None

    def by_code(self, code):
        got, found = code.strip().lower().encode(), None
        with self.lock:
            for uid, u in self.all.items():
                own = self.code if u.get("haupt") else u.get("code") or ""
                if own and hmac.compare_digest(got, own.encode()) and self._allowed(u):
                    found = Me(uid, u)
            if not found and hmac.compare_digest(got, self.code.encode()) and not any(u.get("haupt") for u in self.all.values()):
                found = Me()
        return found

    def codes(self):
        with self.lock:
            return [self.code] + [u["code"] for u in self.all.values() if u.get("code") and self._allowed(u)]

    def code_of(self, me):
        with self.lock:
            return self.code if me.main else self.all.get(me.id, {}).get("code", "")

    def names(self):
        with self.lock:
            return {uid: u.get("name") or "Benutzer" for uid, u in self.all.items()}

    def everyone(self):
        with self.lock:
            return [Me(uid, u) for uid, u in self.all.items() if self._allowed(u)]

    def listing(self):
        with self.lock:
            return [{"id": uid, "name": u.get("name") or "Benutzer", "admin": u.get("admin") is True, "haupt": u.get("haupt") is True,
                     "ordner": u.get("ordner") or "", "basis": Me(uid, u).base() or default_folder(), "melden": u.get("melden") or "",
                     "freigaben": u.get("freigaben") or [], "raidpool": freigaben.of(uid), "oberflaeche": Me(uid, u).surface,
                     "zuletzt": u.get("zuletzt") or 0, "gesperrt": not self._allowed(u)} for uid, u in self.all.items()]

    def new_code(self, uid):
        with self.lock:
            u = self._get(uid)
            if u.get("haupt"):
                self.code = fresh_code()
                write(CODE_FILE, self.code + "\n")
            else:
                u["code"] = fresh_code()
                self._save()

    def _get(self, uid):
        if uid not in self.all:
            raise WatchError("Diesen Benutzer gibt es nicht mehr.")
        return self.all[uid]

    def change(self, uid, folder, notify, shares=None, surface=None):
        with self.lock:
            u = self._get(uid)
            folder = clean_folder(folder, "") if folder.strip() else ""
            if notify and not re.fullmatch(r"(notify|persistent_notification)\.[a-z0-9_]+", notify):
                raise WatchError("Unbekannter Benachrichtigungsdienst.")
            if shares is not None:
                if not isinstance(shares, list) or len(shares) > 50 or not all(isinstance(s, str) and s.strip() for s in shares):
                    raise WatchError("Die Freigaben sind ungültig (höchstens 50 Ordner).")
                u["freigaben"] = list(dict.fromkeys(clean_folder(s, "") for s in shares))
            if isinstance(surface, bool):
                u["oberflaeche"] = surface
            u.update(ordner=folder, melden=notify)
            self._save()

    def remove(self, uid):
        with self.lock:
            if self._get(uid).get("haupt"):
                raise WatchError("Der Hauptbenutzer kann nicht entfernt werden.")
            del self.all[uid]
            self._save()
