"""Drafts live as JSON files in posts/drafts/. Status flow:
new -> sent -> published | approved_manual | rejected
"""
import json
from .config import DRAFTS, STATE


def load_all():
    out = []
    for p in sorted(DRAFTS.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        d.setdefault("id", p.stem)
        out.append(d)
    return out


def load(draft_id):
    p = DRAFTS / f"{draft_id}.json"
    if not p.exists():
        return None
    d = json.loads(p.read_text(encoding="utf-8"))
    d.setdefault("id", draft_id)
    return d


def save(d):
    (DRAFTS / f"{d['id']}.json").write_text(
        json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def by_message_id(message_id):
    for d in load_all():
        if message_id in d.get("tg_message_ids", []):
            return d
    return None


def get_offset():
    try:
        return json.loads(STATE.read_text())["offset"]
    except Exception:
        return 0


def set_offset(offset):
    STATE.write_text(json.dumps({"offset": offset}) + "\n")
