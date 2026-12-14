"""Entry point, run by GitHub Actions every ~10 minutes and on every new draft.

1. New drafts  -> find image -> render -> send to Telegram with buttons.
2. Telegram updates -> publish / next image / reject / edit headline / edit caption / own photo.
"""
import requests
from . import config, store, images, render, telegram, instagram, reel, scene_reel

WARNINGS = []

HELP = ("עריכה: השב (Reply) להודעה של הפוסט עם\n"
        "• טקסט חדש — מחליף את הכותרת\n"
        "• קפשן: ... — מחליף את הקפשן\n"
        "• תמונה — מחליף את התמונה (או הכפתור 📷 שלח תמונה משלך)\n"
        "• פרסם — מפרסם (עובד גם בתשובה לתמונה מתוך קרוסלה)\n"
        "• 🎬 רילז: הכפתור הופך את הפוסט לסרטון עם מוזיקה. "
        "שיר משלך: שלח קובץ אודיו כתשובה לפוסט או לרילז")


def source_path(d):
    return config.MEDIA / "src" / f"{d['id']}.jpg"


def post_theme(d):
    """'light' (white band) or 'dark' (purple band). Drafts can set "theme"; otherwise alternate."""
    if d.get("theme") in ("light", "dark"):
        return d["theme"]
    import zlib
    return "dark" if zlib.crc32(d["id"].encode()) % 2 else "light"


def make_version(d, new_image=None, reuse_source=False):
    """Render the next version of the post. Returns True on success."""
    src = source_path(d)
    src.parent.mkdir(parents=True, exist_ok=True)
    img = None
    if new_image is not None:
        img = new_image
        d["image_credit"] = "user"
    elif reuse_source and src.exists():
        img = src.read_bytes()
    else:
        cands = d.get("candidates", [])
        i = d.get("image_index", 0)
        while i < len(cands) and img is None:
            img = images.download(cands[i]["url"])
            if img is None:
                i += 1
        d["image_index"] = i
        if img is not None:
            d["image_credit"] = cands[i]["credit"]
            d["ai_image"] = bool(cands[i].get("ai"))
    if img is None:
        return False
    src.write_bytes(img)
    v = d.get("version", 0) + 1
    rel = f"media/{d['id']}-v{v}.jpg"
    if d.get("layout") == "news":
        render.render_news(d, img, config.ROOT / rel)
    elif d.get("layout") in ("collage", "social", "tv", "clip", "listing", "fridge"):
        cut = None
        if d["layout"] == "collage" and d.get("cutout_prompt"):
            cpath = config.MEDIA / "src" / f"{d['id']}-cutout.png"
            if not cpath.exists():
                png = images.make_cutout(d["cutout_prompt"])
                if png:
                    cpath.write_bytes(png)
            cut = cpath.read_bytes() if cpath.exists() else None
        render.render_layout(d, img, config.ROOT / rel, cutout_png=cut, people_pngs=people_files(d))
    else:
        render.render(d["headline"], img, d.get("section", ""), config.ROOT / rel, theme=post_theme(d))
    d["version"], d["media"] = v, rel
    return True


def tg_caption(d):
    parts = [d.get("caption", "")]
    if d.get("story_url"):
        parts.append(f"מקור: {d['story_url']}")
    parts.append(f"תמונה: {d.get('image_credit', '?')}")
    if d.get("editor_note"):  # shown only in Telegram, never published
        parts.append(f"🗒 {d['editor_note']}")
    return "\n\n".join(p for p in parts if p)


def send(d):
    mid = telegram.send_post(config.ROOT / d["media"], tg_caption(d), d["id"], simple=bool(d.get("slides")))
    d.setdefault("tg_message_ids", []).append(mid)
    d["active_message_id"] = mid


def send_slides(d):
    """Pre-designed post (one image or a carousel): no image search or template render.
    A carousel goes out as an album first, then the cover with the approval buttons."""
    slides = d["slides"]
    d["media"] = slides[0]
    d.setdefault("image_credit", "עיצוב")
    if len(slides) > 1:
        imgs = [(config.ROOT / s).read_bytes() for s in slides[:10]]
        ids = telegram.send_album(imgs, [f"{i + 1}/{len(slides)}" for i in range(len(imgs))])
        d.setdefault("tg_message_ids", []).extend(ids or [])
    send(d)


def build_carousel(d):
    """Carousel written as text: each slide gets its own photo and the regular card design.
    Fills d["slides"] so it goes out like a pre-designed carousel."""
    out = []
    for i, sl in enumerate(d["carousel"][:10], 1):
        rel = f"media/formats/{d['id']}-{i}.jpg"
        if not (config.ROOT / rel).exists():
            q = sl.get("query")
            cands = images.build_candidates({"image_queries": [q] if q else [], "ai_prompt": sl.get("ai_prompt", ""),
                                             "needs_ai_image": not q})
            img = None
            for c in cands:
                img = images.download(c["url"])
                if img:
                    break
            if img is None:
                raise RuntimeError(f"no image for slide {i}")
            (config.ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
            render.render(sl["text"], img, d.get("section", "") if i == 1 else f"{i}/{len(d['carousel'])}",
                          config.ROOT / rel, theme=post_theme(d))
        out.append(rel)
    d["slides"] = out


def people_path(d):
    return config.MEDIA / "src" / f"{d['id']}-people.png"


def set_people(d, raw):
    """The editor's image of the characters: cut the figures out (unless already transparent),
    drop leftover smudges, and save each figure separately so the layout can place them apart."""
    import io
    import numpy as np
    from PIL import Image
    from scipy import ndimage
    im = Image.open(io.BytesIO(raw))
    has_alpha = im.mode in ("RGBA", "LA") and im.getextrema()[-1][0] < 250
    if not has_alpha:
        from rembg import remove, new_session
        im = remove(im.convert("RGB"), session=new_session("isnet-general-use"))
    im = im.convert("RGBA")
    a = np.array(im)
    alpha = a[:, :, 3]
    alpha[alpha < 120] = 0                      # soft halo / blurry leftovers out
    lab, n = ndimage.label(alpha > 200)
    h, w = alpha.shape
    parts = []
    for k in range(1, n + 1):
        ys, xs = np.nonzero(lab == k)
        if len(ys) < 0.02 * h * w or ys.min() > 0.7 * h:   # tiny bits, or a smear along the bottom
            continue
        parts.append((len(ys), k))
    parts = [k for _, k in sorted(parts, reverse=True)[:2]]
    keep = np.isin(lab, parts)
    keep = ndimage.binary_dilation(keep, iterations=3)
    a[:, :, 3] = np.where(keep, alpha, 0)
    figures = []
    if len(parts) == 2:
        for k in parts:
            m = ndimage.binary_dilation(lab == k, iterations=3)
            f = a.copy(); f[:, :, 3] = np.where(m, alpha, 0)
            figures.append(Image.fromarray(f))
    else:  # touching figures: split at the emptiest column in the middle
        cols = (a[:, :, 3] > 0).sum(axis=0)
        lo, hi = int(w * 0.3), int(w * 0.7)
        cut = lo + int(np.argmin(cols[lo:hi]))
        left, right = a.copy(), a.copy()
        left[:, cut:, 3] = 0; right[:, :cut, 3] = 0
        figures = [Image.fromarray(left), Image.fromarray(right)]
    figures = [_trim_bottom_smear(f) for f in figures]
    figures = sorted((f.getbbox()[0], f.crop(f.getbbox())) for f in figures if f.getbbox())
    figures = [f for _, f in figures]   # left to right, as in the editor's image
    src = people_path(d).parent
    src.mkdir(parents=True, exist_ok=True)
    for old in src.glob(f"{d['id']}-people*.png"):
        old.unlink()
    for i, f in enumerate(figures[:2], 1):
        f.save(src / f"{d['id']}-people-{i}.png", "PNG")


def _trim_bottom_smear(img):
    """Background removal often leaves a pale band under waist-up figures; cut rows of it from the bottom."""
    import numpy as np
    from PIL import Image
    box = img.getbbox()
    if not box:
        return img
    a = np.array(img)
    top, bottom = box[1], box[3]
    y = bottom - 1
    while y > top + 0.6 * (bottom - top):
        op = a[y, :, 3] > 200
        if op.sum() and a[y][op][:, :3].mean() > 200:
            a[y, :, 3] = 0
            y -= 1
        else:
            break
    return Image.fromarray(a)


def people_files(d):
    src = people_path(d).parent
    files = sorted(src.glob(f"{d['id']}-people-*.png")) or ([people_path(d)] if people_path(d).exists() else [])
    return [f.read_bytes() for f in files]


def people_prompt(d):
    """Image prompt for the characters: separate people, visibly cut from different photos."""
    chars = d.get("characters_en") or d["characters"]
    chars = chars if isinstance(chars, list) else [chars]
    who = "; ".join(f"person {i + 1}: {c}" for i, c in enumerate(chars))
    return (f"A collage of {len(chars)} separate photorealistic people standing side by side, each one clearly cut out "
            f"from a different photo, with slightly different lighting, color and sharpness, like a cheap tabloid news "
            f"collage. {who}. Waist-up, caught mid-moment (talking, thinking, moving), not posing, each photo looks like a "
            "candid gritty snapshot from a 2001 2-megapixel compact digital camera: harsh direct on-camera flash, blown highlights, "
            "heavy color noise, JPEG artifacts, Israeli setting and clothing. "
            "Plain solid white background behind them, no shadows on the background, no text, no logos, "
            "not famous people. Portrait orientation.")


def ask_people(d):
    """Last message for a post with characters: ask the editor for an image of them, pasted together."""
    who = " ו".join(d["characters"]) if isinstance(d["characters"], list) else str(d["characters"])
    mid = telegram.send(f"👥 לפוסט הזה חסרות הדמויות: {who}.\n"
                        "שלח כאן כתשובה תמונה שבה הן כבר מודבקות יחד (כאילו נלקחו מתמונות שונות). "
                        "אשים אותה בתחתית, בלי להסתיר את הפוסט מהרשת ואת הכותרת.",
                        reply_to=d.get("active_message_id"))["message_id"]
    d.setdefault("tg_message_ids", []).append(mid)
    pmid = telegram.send_code("🎨 פרומפט לתמונת הדמויות (נגיעה מעתיקה, להדביק ב-Gemini):",
                              people_prompt(d), reply_to=mid)
    d["tg_message_ids"].append(pmid)
    d["people_asked"] = True


def process_rerenders():
    """Drafts flagged "rerender": true (e.g. after a layout fix) get a fresh version in Telegram."""
    for d in store.load_all():
        if d.pop("rerender", False) and d.get("status") == "sent":
            try:
                old_mid = d.get("active_message_id")
                if make_version(d, reuse_source=True):
                    telegram.clear_buttons(old_mid)
                    send(d)
            except Exception as e:
                WARNINGS.append(f"rerender {d['id']}: {str(e)[:200]}")
            store.save(d)


def ask_missing_people():
    for d in store.load_all():
        if d.get("characters") and d.get("status") == "sent" and not d.get("people_asked") \
                and not people_files(d):
            try:
                ask_people(d)
                store.save(d)
            except Exception as e:
                WARNINGS.append(f"ask people {d['id']}: {str(e)[:200]}")


def gemini_prompt(d):
    """Prompt the editor pastes into Gemini. Composition depends on where text will sit, so the image is easy to use."""
    if d.get("layout") == "news":
        return news_gemini_prompt(d)
    if d.get("layout") == "social":
        frame = ("Composition: this is only a BACKGROUND photo. A phone screen / social post will cover the upper "
                 "two thirds and red headline strips the lower third, so keep the scene simple and readable around "
                 "the edges, no main subject in the center, background a bit plain. Portrait 4:5.")
    elif d.get("layout") == "tv":
        frame = ("Composition: this is a frame of a TV news broadcast: wide 4:3 shot, the lower quarter will be covered "
                 "by a news banner and ticker, so keep faces in the upper two thirds. Landscape 4:3.")
    elif d.get("layout") == "clip":
        frame = ("Composition: a newspaper photo that will be printed small in black and white: one clear subject, "
                 "simple background, high contrast. Landscape 16:9.")
    elif d.get("layout") == "listing":
        frame = ("Composition: an amateur photo for a second-hand classified ad, taken at home by the seller, the item "
                 "in the center, a bit of the seller's room around it. Landscape 16:9.")
    elif d.get("layout") == "fridge":
        frame = ("Composition: a family snapshot that will be printed as a polaroid: square, people centered, "
                 "caught mid-moment. Square 1:1.")
    elif d.get("layout") == "collage":
        frame = ("Composition: dramatic wide background scene, empty middle area where an object will be pasted, "
                 "darker bottom third for a headline. Portrait 4:5.")
    else:
        frame = ("Composition: medium close-up, the person's face and upper body fill the frame, with clean breathing room "
                 "at the top and bottom so it sits well above a headline. Landscape 4:3.")
    return (f"Create a photorealistic image: {d['ai_prompt']}. "
            "Style: candid, gritty snapshot taken on a 2001 2-megapixel CCD compact digital camera. A realistic ordinary person who looks like someone from the scene, caught mid-motion and glancing toward the camera, not posing. Harsh direct on-camera flash mixed with the existing light of the place, blowing out highlights on skin and leaving the background slightly underexposed with a faint greenish-yellow tint. Deep depth of field, soft lens, slight purple chromatic aberration around bright edges, heavy digital color noise in the shadows, visible JPEG compression artifacts, low resolution, no stock-photo look. Everyday unbeautified Israeli setting. Medium close-up: face and upper body fill the frame. "
            f"{frame} No text, no logos, no watermark, no real famous people.")


STYLE_2001 = ("Candid, gritty snapshot taken on a 2001 2-megapixel CCD compact digital camera. Harsh direct on-camera "
              "flash mixed with the existing light of the place, blown highlights on skin, slightly underexposed "
              "background with a faint greenish-yellow tint. Deep depth of field, soft lens, slight purple chromatic "
              "aberration around bright edges, heavy digital color noise in the shadows, visible JPEG compression "
              "artifacts, low resolution, no stock-photo look. Everyday unbeautified Israeli setting.")


def news_gemini_prompt(d):
    """One prompt for the IG-news card (Yair 14.12: everything in a single prompt): the main photo and,
    when the draft has "inset_prompt", a circle pasted on it."""
    p = ("Create one vertical 4:5 image" + (": an Instagram-news style photo with a circular inset pasted on it."
                                             if d.get("inset_prompt") else ".") +
         f"\n\nMAIN PHOTO (fills the whole frame): {STYLE_2001} {d['ai_prompt']} The person glances toward the camera "
         "mid-motion, not posing. Medium close-up, face and upper body fill the middle of the frame. The bottom third "
         "of the image is simple and dark, with nothing important in it (it fades into black under the headline).")
    if d.get("inset_prompt"):
        p += ("\n\nCIRCULAR INSET (pasted on top, in the upper area on the side away from the main face, about 35% of "
              "the image width, thick clean white circular border, soft drop shadow, like a news page graphic): a tight "
              f"close-up in the same flash-snapshot look of {d['inset_prompt']} The inset must not cover any face.")
    return p + "\n\nNo text, no letters, no logos, no watermarks, no real famous people."


def send_alternatives(d, max_stock=5, max_ai=0):
    """Album of other candidate images + number buttons, so the editor picks visually."""
    cands, used = d.get("candidates", []), d.get("image_index", 0)
    stock = [i for i, c in enumerate(cands) if not c.get("ai") and i != used][:max_stock]
    ai = [i for i, c in enumerate(cands) if c.get("ai") and i != used][:max_ai]
    picked, imgs = [], []
    for i in stock + ai:
        b = images.download(cands[i]["url"], tries=2)
        if b:
            picked.append(i)
            imgs.append(b)
    WARNINGS.append(f"alternatives {d['id']}: {len(imgs)}/{len(stock + ai)} images downloaded")
    if not imgs:
        return
    labels = [f"{n + 1}{' · AI' if cands[i].get('ai') else ''}" for n, i in enumerate(picked)]
    telegram.send_album(imgs, labels)
    mid = telegram.send_picker("תמונות נוספות לפוסט הזה — בחר מספר:", d["id"],
                               [(str(n + 1), i) for n, i in enumerate(picked)])
    d.setdefault("tg_message_ids", []).append(mid)


KEYBOARD_VERSION = 5  # 4: reel button, 5: own-photo button


def refresh_keyboards():
    """Give already-sent posts the current set of buttons (once per keyboard version)."""
    for d in store.load_all():
        if d.get("status") in ("sent", "needs_image") and d.get("active_message_id") \
                and d.get("kb") != KEYBOARD_VERSION and not d.get("reel_file"):
            telegram.set_buttons(d["active_message_id"], d["id"], simple=bool(d.get("slides")))
            d["kb"] = KEYBOARD_VERSION
            store.save(d)


def process_new():
    sent = 0
    for d in store.load_all():
        if d.get("status", "new") != "new":
            continue
        try:
            if d.get("reel_file"):   # a ready-made reel: the video itself is the post
                d.setdefault("image_credit", "עיצוב")
                make_reel(d)
                d["active_message_id"] = d["reel_video"]["msg"]
                d["status"], d["kb"] = "sent", KEYBOARD_VERSION
                store.save(d)
                sent += 1
                continue
            if d.get("scenes") and not d.get("reel_file"):   # reel from the editor's photos, one per sentence
                ask_scenes(d)
                d["status"] = "needs_scenes"
                store.save(d)
                sent += 1
                continue
            if d.get("carousel") and not d.get("slides"):
                build_carousel(d)
            if d.get("slides"):
                send_slides(d)
                d["status"] = "sent"
                d["kb"] = KEYBOARD_VERSION
                store.save(d)
                auto_reel(d)
                sent += 1
                continue
            d["candidates"] = images.build_candidates(d)
            d["image_index"] = 0
            if not make_version(d):
                telegram.send(f"לא מצאתי תמונה לטיוטה:\n{d['headline']}\nשלח תמונה כתשובה להודעה הזו.")
                d["status"] = "needs_image"
                store.save(d)
                continue
            send(d)
            d["status"] = "sent"
            d["kb"] = KEYBOARD_VERSION
            store.save(d)
            try:
                if d.get("ai_prompt"):
                    pmid = telegram.send_code(
                        "🎨 לתמונה ריאליסטית: העתק את הפרומפט לאפליקציית Gemini, "
                        "ושלח את התמונה שיצאה כ-Reply לפוסט.", gemini_prompt(d), reply_to=d.get("active_message_id"))
                    d.setdefault("tg_message_ids", []).append(pmid)
                # no album of alternative images: Yair 1.12 asked for only the post's own image (🔄 still swaps)
                store.save(d)
            except Exception as e:
                print("alternatives failed", d.get("id"), e)
                WARNINGS.append(f"alternatives {d.get('id')}: {str(e)[:300]}")
            auto_reel(d)
            sent += 1
        except Exception as e:
            print("draft failed", d.get("id"), e)
            WARNINGS.append(f"draft {d.get('id')}: {str(e)[:300]}")
    if sent:
        telegram.send(f"{sent} טיוטות חדשות מחכות לך.\n\n{HELP}")


def ask_scenes(d):
    """Scene reel: one Gemini prompt per sentence; the editor replies to each with the photo."""
    n = len(d["scenes"])
    mid = telegram.send(f"🎬 רילז בהכנה:\n{d['headline']}\n\n"
                        f"צריך {n} תמונות, אחת לכל משפט. העתק כל פרומפט ל-Gemini (הכול באותו צ'אט, כדי שהדמויות "
                        "יישארו אותן דמויות) ושלח את התמונה כ-Reply לפרומפט שלה. כשכל התמונות יגיעו, אשלח את הרילז. "
                        "אפשר גם להחליף תמונה אחר כך: Reply לפרומפט עם תמונה אחרת.")["message_id"]
    d["active_message_id"] = mid
    d.setdefault("tg_message_ids", []).append(mid)
    d["scene_prompts"], d["scene_images"] = {}, d.get("scene_images", {})
    for i, sc in enumerate(d["scenes"]):
        pm = telegram.send_code(f"📸 תמונה {i + 1}/{n}: {sc['text']}", scene_reel.scene_prompt(d, i), reply_to=mid)
        d["scene_prompts"][str(pm)] = i
        d["tg_message_ids"].append(pm)


def add_scene_image(d, reply_mid, raw):
    from PIL import Image
    import io
    i = d.get("scene_prompts", {}).get(str(reply_mid))
    imgs = d.setdefault("scene_images", {})
    missing = [k for k in range(len(d["scenes"])) if str(k) not in imgs]
    if i is None:   # a reply to the intro message (e.g. an album): fill the next empty slot
        if not missing:
            telegram.send("כבר יש את כל התמונות. כדי להחליף אחת, שלח Reply לפרומפט שלה.", reply_to=reply_mid)
            return
        i = missing[0]
    rel = f"media/src/{d['id']}-s{i}.jpg"
    (config.ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.open(io.BytesIO(raw)).convert("RGB").save(config.ROOT / rel, "JPEG", quality=90)
    imgs[str(i)] = rel
    missing = [k for k in range(len(d["scenes"])) if str(k) not in imgs]
    if missing:
        telegram.send(f"✔ תמונה {i + 1} התקבלה. חסרות עוד {len(missing)}: "
                      + ", ".join(str(k + 1) for k in missing), reply_to=reply_mid)
        return
    telegram.send("✔ כל התמונות כאן. מרכיב את הרילז, זה לוקח דקה-שתיים…", reply_to=reply_mid)
    try:
        rel = f"media/formats/{d['id']}-reel.mp4"
        scene_reel.render(d, rel)
        d["reel_file"] = rel
        d.setdefault("image_credit", "Gemini")
        make_reel(d)
        d["active_message_id"] = d["reel_video"]["msg"]
        d["status"], d["kb"] = "sent", KEYBOARD_VERSION
    except Exception as e:
        WARNINGS.append(f"scene reel {d['id']}: {str(e)[:300]}")
        telegram.send(f"שגיאה בהרכבת הרילז:\n{str(e)[:300]}", reply_to=reply_mid)


def reel_sources(d):
    return d.get("slides") or [d["media"]]


def make_reel(d, silent=False, send_preview=True):
    """Render the post as a Reel (with music unless silent) and send it to Telegram with its own buttons."""
    track = None if silent else reel.pick_track(d)
    rv = d.get("reel_video") or {}
    n = rv.get("n", 0) + 1
    rel = f"media/reels/{d['id']}-r{n}.mp4"
    (config.ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
    if d.get("reel_file"):   # made in advance (tools/reelfx): only the song is added here
        reel.mix_premade(config.ROOT / d["reel_file"], config.ROOT / rel, track, d.get("music_start", 0))
    else:
        reel.make([config.ROOT / s for s in reel_sources(d)], config.ROOT / rel, track, d.get("music_start", 0))
    old = config.ROOT / rv["media"] if rv.get("media") else None
    if old and old.exists() and old != config.ROOT / rel:
        old.unlink()   # keep only the latest render in the repo
    if not send_preview:
        d["reel_video"] = {**rv, "n": n, "media": rel, "track": track.name if track else ""}
        return
    if rv.get("msg"):
        telegram.clear_buttons(rv["msg"])
    name = track.stem if track else "בלי מוזיקה"
    mid = telegram.send_video(config.ROOT / rel, f"🎬 רילז · 🎵 {name}\n\n{tg_caption(d)}", d["id"],
                              reply_to=d.get("active_message_id"))
    d.setdefault("tg_message_ids", []).append(mid)
    d["reel_video"] = {"n": n, "media": rel, "track": track.name if track else "", "msg": mid}


def auto_reel(d):
    """Drafts marked "reel": true get a reel preview right after the image post."""
    if not d.get("reel"):
        return
    try:
        make_reel(d)
        store.save(d)
        if d.get("publish_now"):   # the editor asked to skip the approval buttons for this one draft
            publish_reel(d, None)
            store.save(d)
    except Exception as e:
        print("reel failed", d.get("id"), e)
        WARNINGS.append(f"reel {d.get('id')}: {str(e)[:300]}")


def publish_reel(d, callback_id, silent=False):
    if silent:
        make_reel(d, silent=True, send_preview=False)
    rv = d["reel_video"]
    path = config.ROOT / rv["media"]
    if not path.exists():   # e.g. lost between runs: render again with the same track
        make_reel(d, send_preview=False)
        rv = d["reel_video"]; path = config.ROOT / rv["media"]
    caption = d.get("caption", "") + config.HASHTAGS
    if not config.ig_enabled():
        telegram.send_document(path, caption)
        d["status"] = "approved_manual"
        telegram.answer(callback_id, "מוכן לפרסום ידני")
        return
    url = config.raw_url(rv["media"])
    try:
        url = url if requests.head(url, timeout=20).status_code == 200 else None
    except Exception:
        url = None
    telegram.answer(callback_id, "מעלה רילז, זה לוקח כמה דקות…")
    try:
        post_id = instagram.publish_reel(path, caption, video_url=url)
        d["status"], d["ig_post_id"], d["published_as"] = "published", post_id, "reel"
        telegram.send("הרילז פורסם באינסטגרם ✅", reply_to=rv.get("msg"))
    except Exception as e:
        telegram.send(f"שגיאה בפרסום הרילז:\n{e}", reply_to=rv.get("msg"))


def manual_reel(d, callback_id):
    """Silent video file, so the editor can post it from the app with a trending sound."""
    telegram.answer(callback_id, "מכין קובץ בלי מוזיקה…")
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        out = reel.make([config.ROOT / s for s in reel_sources(d)], f"{tmp}/{d['id']}.mp4", None)
        telegram.send_document(out, "📲 הרילז בלי מוזיקה. באינסטגרם: + ← Reel ← בחר את הסרטון ← 🎵 שיר טרנדי. "
                                    "הקפשן להעתקה:\n\n" + d.get("caption", "") + config.HASHTAGS)
    d["status"] = "approved_manual"


FOLLOW_SLIDE = "media/formats/follow-slide.jpg"


def publish(d, callback_id):
    caption = d.get("caption", "") + config.HASHTAGS
    if not config.ig_enabled():
        telegram.send_document(config.ROOT / d["media"], caption)
        d["status"] = "approved_manual"
        telegram.answer(callback_id, "מוכן לפרסום ידני")
        return
    slides = list(d.get("slides") or [d["media"]])
    # every image post (not reels) ends with the "follow us" slide, so a single image becomes a 2-slide carousel
    if (config.ROOT / FOLLOW_SLIDE).exists() and len(slides) < 10 and not d.get("no_follow_slide"):
        slides.append(FOLLOW_SLIDE)
    urls = [config.raw_url(s) for s in slides]
    if any(requests.head(u, timeout=20).status_code != 200 for u in urls):
        telegram.answer(callback_id, "התמונה עדיין עולה לגיטהאב. נסה שוב בעוד כמה דקות.")
        return
    try:
        if len(urls) > 1:
            post_id = instagram.publish_carousel(urls, caption)
        else:
            post_id = instagram.publish(urls[0], caption, ai_generated=d.get("ai_image", False))
        d["status"], d["ig_post_id"] = "published", post_id
        telegram.answer(callback_id, "פורסם")
        telegram.send("פורסם באינסטגרם ✅", reply_to=d.get("active_message_id"))
    except Exception as e:
        telegram.answer(callback_id, "שגיאה בפרסום")
        telegram.send(f"שגיאה בפרסום:\n{e}", reply_to=d.get("active_message_id"))


def on_callback(cb):
    action, _, rest = cb.get("data", "").partition(":")
    draft_id, _, arg = rest.partition(":")
    d = store.load(draft_id)
    if not d or d.get("status") in ("published", "rejected"):
        telegram.answer(cb["id"], "הטיוטה כבר טופלה")
        return
    old_mid = d.get("active_message_id")
    if d.get("slides") and action in ("thm", "edh", "pick", "img", "ai", "own"):
        telegram.answer(cb["id"], "בפוסט מעוצב אפשר רק לפרסם, לגנוז או לתקן את הטקסט")
        return
    if action in ("rel", "rmus"):
        if action == "rmus":
            d["music_index"] = d.get("music_index", 0) + 1
        telegram.answer(cb["id"], "מכין רילז…" if action == "rel" else "מחליף שיר…")
        make_reel(d)
    elif action in ("rpub", "rsil") and d.get("reel_video"):
        publish_reel(d, cb["id"], silent=action == "rsil")
        if d["status"] in ("published", "approved_manual"):
            telegram.clear_buttons(d["reel_video"].get("msg"))
            telegram.clear_buttons(old_mid)
    elif action == "rman":
        manual_reel(d, cb["id"])
        telegram.clear_buttons((d.get("reel_video") or {}).get("msg"))
        telegram.clear_buttons(old_mid)
    elif action == "pub" and d.get("publish_as_reel"):   # the editor asked for this post to go out as a reel
        if not d.get("reel_video"):
            make_reel(d, send_preview=False)
        publish_reel(d, cb["id"])
        if d["status"] in ("published", "approved_manual"):
            telegram.clear_buttons(old_mid)
    elif action == "pub":
        publish(d, cb["id"])
        if d["status"] in ("published", "approved_manual"):
            telegram.clear_buttons(old_mid)
    elif action == "rej":
        d["status"] = "rejected"
        telegram.clear_buttons(old_mid)
        if d.get("reel_video", {}).get("msg"):
            telegram.clear_buttons(d["reel_video"]["msg"])
        telegram.answer(cb["id"], "נגנז")
    elif action == "thm":
        d["theme"] = "light" if post_theme(d) == "dark" else "dark"
        telegram.answer(cb["id"], "מחליף צבע…")
        if make_version(d, reuse_source=True):
            telegram.clear_buttons(old_mid)
            send(d)
    elif action in ("edh", "edc"):
        field = "headline" if action == "edh" else "caption"
        title = ("✏️ שלח כאן את הכותרת החדשה (נגיעה בטקסט מעתיקה אותו):" if field == "headline"
                 else "📝 שלח כאן את הטקסט החדש שמתחת לפוסט (נגיעה בטקסט מעתיקה אותו):")
        mid = telegram.ask_edit(title, d.get(field, ""), reply_to=old_mid)
        d.setdefault("tg_message_ids", []).append(mid)
        d.setdefault("edit_prompts", {})[str(mid)] = field
        telegram.answer(cb["id"], "שלח את הטקסט החדש כתשובה")
    elif action == "own":
        mid = telegram.ask_photo("📷 שלח כאן את התמונה שלך כתשובה להודעה הזו (📎 ← תמונה). "
                                 "אשים אותה בפוסט ואשלח לך את הגרסה החדשה עם כפתור ✅ פרסם.", reply_to=old_mid)
        d.setdefault("tg_message_ids", []).append(mid)
        d.setdefault("edit_prompts", {})[str(mid)] = "image"
        telegram.answer(cb["id"], "מחכה לתמונה")
    elif action == "pick":
        d["image_index"] = int(arg)
        telegram.answer(cb["id"], "מרנדר עם התמונה שבחרת…")
        if make_version(d):
            telegram.clear_buttons(old_mid)
            send(d)
        else:
            telegram.send("לא הצלחתי להוריד את התמונה הזו. נסה מספר אחר.")
    elif action in ("img", "ai"):
        cands = d.get("candidates", [])
        i = d.get("image_index", 0) + 1
        if action == "ai":
            later_ai = [j for j, c in enumerate(cands) if c.get("ai") and j >= i]
            i = later_ai[0] if later_ai else len(cands)
        d["image_index"] = i
        telegram.answer(cb["id"], "מכין תמונה אחרת…")
        if make_version(d):
            telegram.clear_buttons(old_mid)
            send(d)
        else:
            telegram.send("נגמרו התמונות. שלח תמונה משלך כתשובה להודעה.", reply_to=old_mid)
    store.save(d)


def on_message(msg):
    reply = msg.get("reply_to_message")
    if not reply:
        if msg.get("text", "").startswith(("/help", "/start")):
            telegram.send(HELP)
        return
    d = store.by_message_id(reply["message_id"])
    if not d or d.get("status") in ("published", "rejected"):
        return
    old_mid = d.get("active_message_id")
    text = (msg.get("text") or "").strip()
    if d.get("scenes") and (not d.get("reel_file") or str(reply["message_id"]) in d.get("scene_prompts", {})):
        sdoc = msg.get("document") or {}
        sfile = (msg["photo"][-1]["file_id"] if msg.get("photo")
                 else sdoc.get("file_id") if sdoc.get("mime_type", "").startswith("image/") else None)
        if sfile:
            add_scene_image(d, reply["message_id"], telegram.download_photo(sfile))
            store.save(d)
            return
        if not d.get("reel_file"):
            telegram.send("לרילז הזה צריך רק תמונות: שלח תמונה כ-Reply לפרומפט שלה.", reply_to=reply["message_id"])
            return
    field = d.get("edit_prompts", {}).get(str(reply["message_id"]))
    if field == "caption" and text:
        d["caption"] = text
        store.save(d)
        telegram.send("הטקסט עודכן ✔ זה מה שיעלה לאינסטגרם מתחת לפוסט.", reply_to=old_mid)
        return
    if field == "image":   # answer to the 📷 button: this photo becomes the post's image
        idoc = msg.get("document") or {}
        ifile = (msg["photo"][-1]["file_id"] if msg.get("photo")
                 else idoc.get("file_id") if idoc.get("mime_type", "").startswith("image/") else None)
        if not ifile:
            telegram.send("כאן צריך תמונה: צרף אותה (📎 ← תמונה) כתשובה להודעה.", reply_to=reply["message_id"])
            return
        if make_version(d, new_image=telegram.download_photo(ifile)):
            if old_mid:
                telegram.clear_buttons(old_mid)
            send(d)
            if d.get("status") == "needs_image":
                d["status"] = "sent"
            done = telegram.send("✔ התמונה שלך בפוסט. אם זה נראה טוב, לחץ ✅ פרסם בהודעה שמעל.",
                                 reply_to=d["active_message_id"])["message_id"]
            d["tg_message_ids"].append(done)
        else:
            telegram.send("לא הצלחתי לפתוח את התמונה. נסה לשלוח אותה שוב.", reply_to=reply["message_id"])
        store.save(d)
        return
    if text.strip(" .!") in ("פרסם", "לפרסם", "תפרסם", "✅"):
        publish(d, None)
        if d["status"] in ("published", "approved_manual") and old_mid:
            telegram.clear_buttons(old_mid)
        store.save(d)
        return
    doc = msg.get("document") or {}
    audio = msg.get("audio") or msg.get("voice") or (doc if doc.get("mime_type", "").startswith("audio/") else None)
    if audio:   # editor's own song for the reel: save it to the library and re-render
        name = audio.get("file_name") or audio.get("title") or "track.ogg"
        path = reel.save_track(telegram.download_file(audio["file_id"]), name)
        d["music"], d["music_index"], d["music_start"] = path.name, 0, 0
        make_reel(d)
        store.save(d)
        return
    if d.get("slides") and not text.startswith("קפשן:"):
        telegram.send("בפוסט מעוצב אפשר לתקן רק את הטקסט שמתחת לפוסט (כתוב \"קפשן: ...\").", reply_to=old_mid)
        return
    doc = msg.get("document") or {}
    file_id = (msg["photo"][-1]["file_id"] if msg.get("photo")
               else doc.get("file_id") if doc.get("mime_type", "").startswith("image/") else None)
    if file_id and d.get("characters"):
        set_people(d, telegram.download_photo(file_id))
        ok = make_version(d, reuse_source=True)
    elif file_id:
        ok = make_version(d, new_image=telegram.download_photo(file_id))
    elif text.startswith("קפשן:"):
        d["caption"] = text[len("קפשן:"):].strip()
        store.save(d)
        telegram.send("הקפשן עודכן ✔", reply_to=old_mid)
        return
    elif text:
        d["headline"] = text
        ok = make_version(d, reuse_source=True)
    else:
        return
    if ok:
        if old_mid:
            telegram.clear_buttons(old_mid)
        send(d)
        if d.get("status") == "needs_image":
            d["status"] = "sent"
    store.save(d)


def poll():
    offset = store.get_offset()
    ups = telegram.updates(offset)
    WARNINGS.append("telegram updates: " + (", ".join(
        ("callback:" + (u.get("callback_query") or {}).get("data", "")) if u.get("callback_query")
        else ("reply" if (u.get("message") or {}).get("reply_to_message") else "message" if u.get("message") else "other")
        for u in ups) or "none"))
    for u in ups:
        offset = u["update_id"] + 1
        msg = u.get("message") or {}
        cb = u.get("callback_query") or {}
        sender = str((msg.get("chat") or cb.get("message", {}).get("chat") or {}).get("id", ""))
        if not config.TELEGRAM_CHAT_ID:
            # Setup helper: tell the user their chat id
            if msg:
                requests.post(f"{telegram.API}/sendMessage", data={
                    "chat_id": sender, "text": f"ה-chat id שלך: {sender}\nהוסף אותו ל-GitHub Secrets בשם TELEGRAM_CHAT_ID"})
            continue
        if sender != str(config.TELEGRAM_CHAT_ID):
            continue  # ignore strangers
        try:
            if cb:
                on_callback(cb)
            elif msg:
                on_message(msg)
        except Exception as e:
            print("update failed", e)
    store.set_offset(offset)


def ig_health(status):
    """Once a day: check the Instagram token and warn on Telegram if it is about to stop working."""
    import json, datetime
    path = config.ROOT / "state" / "ig.json"
    try:
        st = json.loads(path.read_text())
    except Exception:
        st = {}
    today = datetime.date.today().isoformat()
    if st.get("checked") == today:
        status["instagram"] = st
        return
    ok, info = instagram.check_token()
    st = {"checked": today, "ok": ok, "account": info if ok else "", "error": "" if ok else info}
    if ok:
        r = instagram.refresh_instagram_login_token()
        if r:
            st.update(r)
            if not r["same_token"] and r["days_left"] < 10:
                telegram.send(f"⚠️ הטוקן של אינסטגרם יפוג בעוד {r['days_left']} ימים. "
                              "צור טוקן חדש בלוח הבקרה של Meta ועדכן את IG_ACCESS_TOKEN בגיטהאב.")
    else:
        telegram.send(f"⚠️ החיבור לאינסטגרם לא עובד: {info}\nצור טוקן חדש ועדכן את IG_ACCESS_TOKEN בגיטהאב.")
    path.write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n")
    status["instagram"] = st


def write_status(**kw):
    """Non-secret diagnostics, committed to the repo so problems are visible without logs."""
    import json, datetime
    kw["time"] = datetime.datetime.utcnow().isoformat() + "Z"
    (config.ROOT / "state" / "last_run.json").write_text(json.dumps(kw, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    status = {"token_set": bool(config.TELEGRAM_TOKEN), "chat_id_set": bool(config.TELEGRAM_CHAT_ID),
              "pexels_set": bool(config.PEXELS_KEY), "pixabay_set": bool(config.PIXABAY_KEY), "instagram_set": config.ig_enabled()}
    if not config.TELEGRAM_TOKEN:
        print("TELEGRAM_BOT_TOKEN not set yet — see SETUP.md. Skipping.")
        write_status(**status, result="skipped: no token")
        raise SystemExit(0)
    try:
        status["bot"] = telegram.whoami()
        poll()
        if config.TELEGRAM_CHAT_ID:
            process_new()
            refresh_keyboards()
            process_rerenders()
            ask_missing_people()
            if config.ig_enabled():
                ig_health(status)
        write_status(**status, result="ok", offset=store.get_offset(), warnings=WARNINGS)
    except Exception as e:
        write_status(**status, result="error", error=str(e).replace(config.TELEGRAM_TOKEN, "***"))
        raise
