"""Engagement: answering comments on our posts, and an evening list of hot posts on big pages.

How it fits together:
1. Every run, the bot reads new comments on our recent posts (Instagram API) into state/engage.json,
   and every few hours it reads the latest posts of the big pages in posts/engage/pages.json
   (only works with a Facebook-login token: "business discovery").
2. A scheduled Claude task reads state/engage.json and writes
   - posts/engage/replies/<name>.json  {"replies": [{"comment_id": "...", "reply": "..."}]}
   - posts/engage/digest/<YYYY-MM-DD>.json  {"items": [{"page": "...", "url": "...", "about": "...", "comment": "..."}]}
3. The bot sends each reply to Telegram with ✅ / ✏️ / ❌; ✅ posts it under the comment.
   The digest goes out as one message per post: link + the comment, tap-to-copy, for the editor to paste by hand.
   Nothing is ever posted on other people's pages automatically.
"""
import datetime
import html
import json

import requests

from . import config, telegram
from .config import GRAPH, IG_USER_ID, IG_TOKEN

ENGAGE_DIR = config.ROOT / "posts" / "engage"
REPLIES_DIR = ENGAGE_DIR / "replies"
DIGEST_DIR = ENGAGE_DIR / "digest"
PAGES = ENGAGE_DIR / "pages.json"
STATE = config.ROOT / "state" / "engage.json"

COMMENTS_EVERY_MIN = 30
HOT_EVERY_MIN = 180
ACTIONS = ("crp", "cre", "crx")   # publish reply / edit reply / skip


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _due(st, key, minutes):
    last = st.get(key)
    if not last:
        return True
    try:
        t = datetime.datetime.strptime(last, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return True
    return (_now() - t).total_seconds() >= minutes * 60


def load_state():
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        st = {}
    for k, v in (("comments", {}), ("hot_posts", []), ("edit_prompts", {}), ("digests_sent", [])):
        st.setdefault(k, v)
    return st


def save_state(st):
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _get(path, **params):
    r = requests.get(f"{GRAPH}/{path}", params={**params, "access_token": IG_TOKEN}, timeout=30).json()
    if "error" in r:
        raise RuntimeError(r["error"].get("message", str(r["error"])))
    return r


# ---------- 1. comments on our posts ----------

def fetch_comments(st, me):
    media = _get(f"{IG_USER_ID}/media", fields="id,caption,permalink,timestamp", limit=15).get("data", [])
    added = 0
    for m in media:
        try:
            cs = _get(f"{m['id']}/comments", fields="id,text,username,timestamp,replies{username}",
                      limit=50).get("data", [])
        except Exception as e:
            print("comments error", m["id"], e)
            continue
        for c in cs:
            if c["id"] in st["comments"] or c.get("username", "").lower() == me:
                continue
            answered = any(r.get("username", "").lower() == me
                           for r in (c.get("replies") or {}).get("data", []))
            st["comments"][c["id"]] = {
                "media_id": m["id"], "permalink": m.get("permalink", ""),
                "post": (m.get("caption") or "").split("\n")[0][:120],
                "username": c.get("username", ""), "text": c.get("text", ""),
                "timestamp": c.get("timestamp", ""),
                "status": "answered_by_hand" if answered else "new",
            }
            added += 1
    return added


# ---------- 2. hot posts on big pages ----------

def fetch_hot_posts(st):
    if "graph.facebook.com" not in GRAPH:
        st["hot_error"] = ("reading other pages needs a Facebook-login token (business discovery); "
                           "the current token is Instagram-login")
        return
    try:
        pages = json.loads(PAGES.read_text(encoding="utf-8")).get("pages", [])
    except Exception:
        pages = []
    since = _now() - datetime.timedelta(hours=30)
    posts, errors = [], []
    for page in pages:
        try:
            r = _get(IG_USER_ID, fields=f"business_discovery.username({page})"
                     "{followers_count,media.limit(8){caption,permalink,like_count,comments_count,timestamp,media_type}}")
        except Exception as e:
            errors.append(f"{page}: {e}")
            continue
        bd = r.get("business_discovery", {})
        for m in bd.get("media", {}).get("data", []):
            try:
                t = datetime.datetime.strptime(m["timestamp"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc)
            except Exception:
                continue
            if t < since:
                continue
            posts.append({"page": page, "url": m.get("permalink", ""), "caption": (m.get("caption") or "")[:400],
                          "likes": m.get("like_count", 0), "comments": m.get("comments_count", 0),
                          "timestamp": m["timestamp"], "type": m.get("media_type", "")})
    posts.sort(key=lambda p: p["likes"] + 3 * p["comments"], reverse=True)
    st["hot_posts"] = posts[:25]
    st["hot_error"] = "; ".join(errors)


# ---------- 3. reply proposals → Telegram ----------

def _reply_text(c, reply):
    head = f"💬 תגובה חדשה על הפוסט: {c.get('post') or ''}"
    if c.get("permalink"):
        head += f"\n{c['permalink']}"
    return (f"{html.escape(head)}\n\n<b>@{html.escape(c.get('username', ''))}:</b> {html.escape(c.get('text', ''))}"
            f"\n\nהתשובה שלנו:\n<code>{html.escape(reply)}</code>")


def _reply_buttons(cid):
    return {"inline_keyboard": [[
        {"text": "✅ פרסם תשובה", "callback_data": f"crp:{cid}"},
        {"text": "✏️ תקן", "callback_data": f"cre:{cid}"},
        {"text": "❌ דלג", "callback_data": f"crx:{cid}"},
    ]]}


def send_reply_proposals(st):
    for p in sorted(REPLIES_DIR.glob("*.json")):
        try:
            items = json.loads(p.read_text(encoding="utf-8")).get("replies", [])
        except Exception as e:
            print("bad replies file", p, e)
            continue
        for it in items:
            c = st["comments"].get(str(it.get("comment_id", "")))
            reply = (it.get("reply") or "").strip()
            if not c or not reply or c.get("status") != "new":
                continue
            msg = telegram._post("sendMessage", data={
                "chat_id": config.TELEGRAM_CHAT_ID, "parse_mode": "HTML",
                "text": _reply_text(c, reply), "reply_markup": json.dumps(_reply_buttons(it["comment_id"]))})
            c.update(status="sent", reply=reply, msg_id=msg["message_id"])


def post_reply(cid, text):
    r = requests.post(f"{GRAPH}/{cid}/replies", data={"message": text, "access_token": IG_TOKEN}, timeout=30).json()
    if "id" not in r:
        raise RuntimeError((r.get("error") or {}).get("message", str(r)))
    return r["id"]


def _publish(st, cid, text, reply_to):
    c = st["comments"][cid]
    try:
        post_reply(cid, text)
        c.update(status="replied", reply=text)
        telegram.clear_buttons(c.get("msg_id"))
        telegram.send("התשובה פורסמה באינסטגרם ✅", reply_to=reply_to)
        return True
    except Exception as e:
        telegram.send(f"לא הצלחתי לפרסם את התשובה:\n{e}", reply_to=reply_to)
        return False


def on_callback(cb):
    """Returns True if this button belonged to the engagement flow."""
    action, _, cid = cb.get("data", "").partition(":")
    if action not in ACTIONS:
        return False
    st = load_state()
    c = st["comments"].get(cid)
    if not c or c.get("status") not in ("sent",):
        telegram.answer(cb["id"], "כבר טופל")
        return True
    if action == "crp":
        telegram.answer(cb["id"], "מפרסם…")
        _publish(st, cid, c["reply"], c.get("msg_id"))
    elif action == "crx":
        c["status"] = "skipped"
        telegram.clear_buttons(c.get("msg_id"))
        telegram.answer(cb["id"], "דילגתי")
    elif action == "cre":
        mid = telegram.ask_edit("✏️ שלח כאן את התשובה המתוקנת. היא תתפרסם מיד (נגיעה בטקסט מעתיקה אותו):",
                                c["reply"], reply_to=c.get("msg_id"))
        st["edit_prompts"][str(mid)] = cid
        telegram.answer(cb["id"], "שלח את התשובה החדשה כתשובה להודעה")
    save_state(st)
    return True


def on_message(msg):
    """A text reply to one of our reply prompts (or to the proposal itself) = publish that text."""
    reply = msg.get("reply_to_message") or {}
    text = (msg.get("text") or "").strip()
    if not reply or not text:
        return False
    st = load_state()
    mid = reply.get("message_id")
    cid = st["edit_prompts"].get(str(mid))
    if not cid:
        cid = next((k for k, c in st["comments"].items() if c.get("msg_id") == mid), None)
    if not cid:
        return False
    if st["comments"][cid].get("status") == "sent":
        _publish(st, cid, text, msg.get("message_id"))
    save_state(st)
    return True


# ---------- 4. evening digest → Telegram ----------

def send_digests(st):
    for p in sorted(DIGEST_DIR.glob("*.json")):
        if p.name in st["digests_sent"]:
            continue
        try:
            items = json.loads(p.read_text(encoding="utf-8")).get("items", [])
        except Exception as e:
            print("bad digest file", p, e)
            continue
        if items:
            telegram.send(f"🍆 {len(items)} פוסטים חמים להגיב עליהם הערב. נגיעה בתגובה מעתיקה אותה, "
                          "ואז מדביקים באינסטגרם. כדאי להגיב בשעה הראשונה אחרי שפוסט עולה.")
        for i, it in enumerate(items, 1):
            title = f"{i}. {it.get('page', '')}: {it.get('about', '')}\n{it.get('url', '')}"
            try:
                telegram.send_code(title, it.get("comment", ""))
            except Exception as e:
                print("digest item failed", e)
        st["digests_sent"].append(p.name)


def run():
    if not config.TELEGRAM_CHAT_ID:
        return
    st = load_state()
    if config.ig_enabled():
        try:
            if _due(st, "comments_checked", COMMENTS_EVERY_MIN):
                me = (json.loads((config.ROOT / "state" / "ig.json").read_text()).get("account") or "hahatzil").lower()
                n = fetch_comments(st, me)
                st["comments_checked"] = _iso(_now())
                st["comments_error"] = ""
                print("new comments:", n)
        except Exception as e:
            st["comments_error"] = str(e)
            st["comments_checked"] = _iso(_now())
        try:
            if _due(st, "hot_checked", HOT_EVERY_MIN):
                fetch_hot_posts(st)
                st["hot_checked"] = _iso(_now())
        except Exception as e:
            st["hot_error"] = str(e)
            st["hot_checked"] = _iso(_now())
    send_reply_proposals(st)
    send_digests(st)
    save_state(st)
