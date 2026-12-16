import json
import requests
from .config import TELEGRAM_TOKEN, TELEGRAM_CHAT_ID

API = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"


def _post(method, **kw):
    r = requests.post(f"{API}/{method}", timeout=60, **kw)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"telegram {method}: {data}")
    return data["result"]


REEL_ROW = lambda draft_id: [{"text": "🎬 הפוך לרילז עם מוזיקה", "callback_data": f"rel:{draft_id}"}]


def buttons(draft_id, simple=False):
    if simple:  # pre-designed posts: no image swap / headline / colour
        return {"inline_keyboard": [[
            {"text": "✅ פרסם", "callback_data": f"pub:{draft_id}"},
            {"text": "❌ גנוז", "callback_data": f"rej:{draft_id}"},
            {"text": "📝 תקן טקסט", "callback_data": f"edc:{draft_id}"},
        ], REEL_ROW(draft_id)]}
    return {"inline_keyboard": [[
        {"text": "✅ פרסם", "callback_data": f"pub:{draft_id}"},
        {"text": "🔄 תמונה אחרת", "callback_data": f"img:{draft_id}"},
        {"text": "❌ גנוז", "callback_data": f"rej:{draft_id}"},
    ], [
        {"text": "✏️ תקן כותרת", "callback_data": f"edh:{draft_id}"},
        {"text": "📝 תקן טקסט", "callback_data": f"edc:{draft_id}"},
        {"text": "🎨 החלף צבע", "callback_data": f"thm:{draft_id}"},
    ], [
        {"text": "📷 שלח תמונה משלך", "callback_data": f"own:{draft_id}"},
    ], REEL_ROW(draft_id)]}


def reel_buttons(draft_id):
    return {"inline_keyboard": [[
        {"text": "✅ פרסם כרילז", "callback_data": f"rpub:{draft_id}"},
        {"text": "🎵 שיר אחר", "callback_data": f"rmus:{draft_id}"},
    ], [
        {"text": "🔇 פרסם בלי מוזיקה", "callback_data": f"rsil:{draft_id}"},
        {"text": "📲 אעלה לבד עם שיר מאינסטגרם", "callback_data": f"rman:{draft_id}"},
    ], [
        {"text": "❌ גנוז", "callback_data": f"rej:{draft_id}"},
    ]]}


def send_video(path, caption_text, draft_id=None, reply_to=None):
    data = {"chat_id": TELEGRAM_CHAT_ID, "caption": caption_text[:1024], "supports_streaming": "true",
            "width": "1080", "height": "1920"}
    if draft_id:
        data["reply_markup"] = json.dumps(reel_buttons(draft_id))
    if reply_to:
        data["reply_to_message_id"] = reply_to
    with open(path, "rb") as f:
        return _post("sendVideo", data=data, files={"video": f})["message_id"]


def download_file(file_id):
    info = _post("getFile", data={"file_id": file_id})
    url = f"https://api.telegram.org/file/bot{TELEGRAM_TOKEN}/{info['file_path']}"
    return requests.get(url, timeout=120).content


def send_post(path, caption_text, draft_id, simple=False):
    with open(path, "rb") as f:
        res = _post("sendPhoto",
                    data={"chat_id": TELEGRAM_CHAT_ID,
                          "caption": caption_text[:1024],
                          "reply_markup": json.dumps(buttons(draft_id, simple))},
                    files={"photo": f})
    return res["message_id"]


def send_document(path, caption_text):
    with open(path, "rb") as f:
        _post("sendDocument", data={"chat_id": TELEGRAM_CHAT_ID, "caption": caption_text[:1024]},
              files={"document": f})


def send(text, reply_to=None):
    data = {"chat_id": TELEGRAM_CHAT_ID, "text": text}
    if reply_to:
        data["reply_to_message_id"] = reply_to
    return _post("sendMessage", data=data)


def answer(callback_id, text=""):
    try:
        _post("answerCallbackQuery", data={"callback_query_id": callback_id, "text": text})
    except Exception as e:
        print("answer error:", e)


def clear_buttons(message_id):
    try:
        _post("editMessageReplyMarkup", data={"chat_id": TELEGRAM_CHAT_ID, "message_id": message_id,
                                              "reply_markup": json.dumps({"inline_keyboard": []})})
    except Exception as e:
        print("clear buttons error:", e)


def updates(offset):
    r = requests.get(f"{API}/getUpdates", params={"offset": offset, "timeout": 0}, timeout=60)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram rejected the bot token or request: {data.get('description')}")
    print(f"telegram: {len(data['result'])} new updates")
    return data["result"]


def download_photo(file_id):
    info = _post("getFile", data={"file_id": file_id})
    url = f"https://api.telegram.org/file/bot{TELEGRAM_TOKEN}/{info['file_path']}"
    return requests.get(url, timeout=60).content


def whoami():
    r = requests.get(f"{API}/getMe", timeout=30).json()
    if not r.get("ok"):
        raise RuntimeError(f"Telegram rejected the bot token: {r.get('description')}")
    return r["result"].get("username")


def send_album(images_bytes, labels):
    """Send up to 10 photos as one album; returns their message ids (albums can't carry buttons)."""
    media, files = [], {}
    for i, (b, label) in enumerate(zip(images_bytes, labels)):
        files[f"p{i}"] = (f"p{i}.jpg", b, "image/jpeg")
        media.append({"type": "photo", "media": f"attach://p{i}", "caption": label})
    res = _post("sendMediaGroup", data={"chat_id": TELEGRAM_CHAT_ID, "media": json.dumps(media)}, files=files)
    return [m["message_id"] for m in res]


def send_picker(text, draft_id, options):
    """options: list of (label, candidate_index). One row of number buttons."""
    rows, row = [], []
    for label, idx in options:
        row.append({"text": label, "callback_data": f"pick:{draft_id}:{idx}"})
        if len(row) == 6:
            rows.append(row); row = []
    if row:
        rows.append(row)
    return _post("sendMessage", data={"chat_id": TELEGRAM_CHAT_ID, "text": text,
                                      "reply_markup": json.dumps({"inline_keyboard": rows})})["message_id"]


def send_text(text, reply_to=None):
    """A plain message holding only this text, so the editor can copy it as is."""
    data = {"chat_id": TELEGRAM_CHAT_ID, "text": text}
    if reply_to:
        data["reply_to_message_id"] = reply_to
    return _post("sendMessage", data=data)["message_id"]


def send_code(title, code, reply_to=None):
    """A message whose body is tap-to-copy in Telegram."""
    import html
    data = {"chat_id": TELEGRAM_CHAT_ID, "parse_mode": "HTML",
            "text": f"{html.escape(title)}\n\n<code>{html.escape(code)}</code>"}
    if reply_to:
        data["reply_to_message_id"] = reply_to
    return _post("sendMessage", data=data)["message_id"]


def ask_edit(title, current, reply_to=None):
    """Prompt with the current text (tap to copy) and a forced reply box. Returns message id."""
    import html
    data = {"chat_id": TELEGRAM_CHAT_ID, "parse_mode": "HTML",
            "text": f"{html.escape(title)}\n\n<code>{html.escape(current)}</code>",
            "reply_markup": json.dumps({"force_reply": True, "input_field_placeholder": "הטקסט החדש"})}
    if reply_to:
        data["reply_to_message_id"] = reply_to
    return _post("sendMessage", data=data)["message_id"]


def ask_photo(title, reply_to=None):
    """Prompt with a forced reply box, waiting for the editor's own photo. Returns message id."""
    data = {"chat_id": TELEGRAM_CHAT_ID, "text": title,
            "reply_markup": json.dumps({"force_reply": True, "input_field_placeholder": "צרף תמונה 📎"})}
    if reply_to:
        data["reply_to_message_id"] = reply_to
    return _post("sendMessage", data=data)["message_id"]


def set_buttons(message_id, draft_id, simple=False):
    try:
        _post("editMessageReplyMarkup", data={"chat_id": TELEGRAM_CHAT_ID, "message_id": message_id,
                                              "reply_markup": json.dumps(buttons(draft_id, simple))})
        return True
    except Exception as e:
        print("set buttons error:", e)
        return False
