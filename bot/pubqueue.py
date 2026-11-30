"""Publishing queue: approved posts wait here and go out one at a time, at fixed times of day.

Brand-new accounts that post many times in a row get very little reach, so instead of publishing the
moment the editor taps ✅, the bot keeps a queue and publishes at most one post per slot
(config.QUEUE_SLOTS, Israel time), with a minimum gap between posts and a daily cap.
State lives in state/queue.json: timestamps of recent publishes and the slots already used.
"""
import datetime
import json
from zoneinfo import ZoneInfo
from . import config

TZ = ZoneInfo("Asia/Jerusalem")
PATH = config.ROOT / "state" / "queue.json"


def now():
    return datetime.datetime.now(TZ)


def _load():
    try:
        return json.loads(PATH.read_text())
    except Exception:
        return {"published": [], "used": {}}


def _save(st):
    today = now().date()
    st["used"] = {k: v for k, v in st.get("used", {}).items()
                  if (today - datetime.date.fromisoformat(k)).days < 3}
    st["published"] = st.get("published", [])[-30:]
    PATH.write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n")


def _slot_dt(day, hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime.datetime.combine(day, datetime.time(h, m), TZ)


def record_publish(when=None):
    """Call after every publish (queued or 'publish now'), so the gap and daily cap count it."""
    st = _load()
    st.setdefault("published", []).append((when or now()).isoformat())
    _save(st)


def _published_times(st):
    return [datetime.datetime.fromisoformat(t) for t in st.get("published", [])]


def due_slot(t=None):
    """The slot to publish in right now, or None. Only the most recent passed slot counts
    (missed slots are skipped, not caught up), and only if the gap and daily cap allow it."""
    t = t or now()
    st = _load()
    passed = [s for s in config.QUEUE_SLOTS if _slot_dt(t.date(), s) <= t]
    if not passed:
        return None
    slot = passed[-1]
    if slot in st.get("used", {}).get(t.date().isoformat(), []):
        return None
    times = _published_times(st)
    if sum(1 for p in times if p.astimezone(TZ).date() == t.date()) >= config.QUEUE_MAX_PER_DAY:
        return None
    if times and t - max(times) < datetime.timedelta(minutes=config.QUEUE_MIN_GAP_MINUTES):
        return None
    return slot


def mark_used(slot, t=None):
    t = t or now()
    st = _load()
    st.setdefault("used", {}).setdefault(t.date().isoformat(), []).append(slot)
    _save(st)


def upcoming(n, t=None):
    """Rough publish times for the next n queued posts (ignores the gap rule)."""
    t = t or now()
    st = _load()
    out, day = [], t.date()
    while len(out) < n:
        used = st.get("used", {}).get(day.isoformat(), [])
        slots = config.QUEUE_SLOTS
        if day == t.date():
            passed = [s for s in slots if _slot_dt(day, s) <= t]
            # the most recent passed slot can still be used if it wasn't
            future = [s for s in slots if _slot_dt(day, s) > t]
            slots = ([passed[-1]] if passed and passed[-1] not in used else []) + future
            already = sum(1 for p in _published_times(st) if p.astimezone(TZ).date() == day)
            slots = slots[:max(config.QUEUE_MAX_PER_DAY - already, 0)]
        for s in slots:
            out.append(max(_slot_dt(day, s), t))
        day += datetime.timedelta(days=1)
    return out[:n]


def fmt(dt):
    t = now()
    if dt.date() == t.date():
        return f"היום ב-{dt:%H:%M}"
    if dt.date() == t.date() + datetime.timedelta(days=1):
        return f"מחר ב-{dt:%H:%M}"
    return f"{dt:%d.%m} ב-{dt:%H:%M}"
