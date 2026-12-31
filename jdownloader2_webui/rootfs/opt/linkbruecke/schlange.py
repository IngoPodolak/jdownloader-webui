"""Wer ist vor mir dran? Zaehlt offene Downloads anderer Benutzer, die JDownloader vor den eigenen laedt, und schaetzt die Wartezeit."""
import heapq

from waechter import call

RANK = {p: i for i, p in enumerate(("HIGHEST", "HIGHER", "HIGH", "DEFAULT", "LOW", "LOWER", "LOWEST"))}
QUERY = {"jobUUID": True, "enabled": True, "finished": True, "running": True, "skipped": True, "priority": True,
         "bytesLoaded": True, "bytesTotal": True, "maxResults": -1, "startAt": 0}
LIMIT = 20000


def wait(sizes, slots, speed):
    """Sekunden, bis ein Platz fuer den naechsten Download frei ist. Alle Plaetze teilen sich das Tempo."""
    slots = max(1, slots)
    active = sizes[:slots]
    heapq.heapify(active)
    if not active or not speed:
        return None
    done = clock = 0.0  # done: so viel hat jeder laufende Download seit Beginn geladen
    for size in sizes[slots:]:
        end = heapq.heappop(active)
        clock += max(0, end - done) * (len(active) + 1) / speed
        done = max(done, end)
        heapq.heappush(active, done + size)
    return round(clock + max(0, active[0] - done) * len(active) / speed)


def ahead(owners, me, speed, running):
    """None, wenn nichts Eigenes wartet oder niemand anderes davor ist."""
    if not me.id:
        return None
    links = call("/downloadsV2/queryLinks", QUERY) or []
    mine = {me.id, ""} if me.admin else {me.id}
    todo = [(l, owners.owner(l)) for l in links if l.get("enabled") is True and not l.get("finished") and not l.get("skipped")]
    own = [l for l, who in todo if who in mine]
    if not own or len(own) == len(todo) or any(l.get("running") for l in own):
        return None
    prio = {p.get("uuid"): p.get("priority") for p in call("/downloadsV2/queryPackages", {"priority": True, "maxResults": -1, "startAt": 0}) or []}
    rank = lambda l: RANK.get(l.get("priority") if l.get("priority") not in (None, "DEFAULT") else prio.get(l.get("packageUUID")), 3)
    # erst was laeuft, dann nach Prioritaet, sonst Reihenfolge der Liste
    todo.sort(key=lambda x: (not x[0].get("running"), rank(x[0])))
    front = []
    for l, who in todo:
        if who in mine:
            break
        front.append((l, who))
    if not front:
        return None
    names, people = owners.users.names(), {}
    for l, who in front:
        people.setdefault(who, set()).add(l.get("packageUUID"))
    first = lambda uid: (names.get(uid) or "").split()[0] if (names.get(uid) or "").split() else ""
    short = [first(u) for u in people]
    who = [names.get(u) if short.count(first(u)) > 1 else first(u) for u in people]
    sizes = [max((l.get("bytesTotal") or 0) - (l.get("bytesLoaded") or 0), 0) for l, _ in front[:LIMIT]]
    slots = sum(bool(l.get("running")) for l, _ in front)
    return {"downloads": len({l.get("packageUUID") for l, _ in front}), "dateien": len(front), "von": [w for w in who if w],
            "laeuft": running, "warten": wait(sizes, slots, speed) if running else None}
