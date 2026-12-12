"""Free image sources: Pexels (stock photos) and Pollinations (AI, no key needed)."""
import time
import urllib.parse
import requests
from .config import PIXABAY_KEY, PEXELS_KEY, POLLINATIONS_KEY, MAX_IMAGE_CANDIDATES


def pexels_candidates(query):
    """Return a list of {url, credit} for one search query."""
    if not PEXELS_KEY or not query:
        return []
    r = requests.get(
        "https://api.pexels.com/v1/search",
        headers={"Authorization": PEXELS_KEY},
        params={"query": query, "orientation": "portrait", "per_page": MAX_IMAGE_CANDIDATES},
        timeout=30,
    )
    r.raise_for_status()
    return [
        {"url": p["src"]["large2x"], "credit": f"Pexels / {p.get('photographer', '')}"}
        for p in r.json().get("photos", [])
    ]


def pixabay_candidates(query):
    if not PIXABAY_KEY or not query:
        return []
    r = requests.get("https://pixabay.com/api/", params={
        "key": PIXABAY_KEY, "q": query[:100], "image_type": "photo",
        "safesearch": "true", "per_page": MAX_IMAGE_CANDIDATES}, timeout=30)
    r.raise_for_status()
    return [{"url": h["largeImageURL"], "credit": f"Pixabay / {h.get('user', '')}"}
            for h in r.json().get("hits", [])]


def pollinations_url(prompt, seed):
    params = {"width": 1080, "height": 900, "nologo": "true", "model": "flux", "seed": seed}
    if POLLINATIONS_KEY:
        params["token"] = POLLINATIONS_KEY
    return ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
            + "?" + urllib.parse.urlencode(params))


def build_candidates(draft):
    """Stock first; AI images appended when the draft asks for one (or stock is empty)."""
    cands = []
    if not draft.get("needs_ai_image"):
        queries = draft.get("image_queries") or [" ".join(draft.get("stock_keywords", [])[:4])]
        per_query = []
        for q in queries[:4]:
            found = []
            for source in (pixabay_candidates, pexels_candidates):
                try:
                    found += source(q)[:4]
                except Exception as e:  # keep going with the next source / AI fallback
                    print(source.__name__, "error:", e)
            per_query.append(found)
        # interleave: best result of each query first, so "next image" changes the idea, not just the photo
        seen = set()
        for i in range(max((len(f) for f in per_query), default=0)):
            for f in per_query:
                if i < len(f) and f[i]["url"] not in seen:
                    seen.add(f[i]["url"])
                    cands.append(f[i])
    prompt = draft.get("ai_prompt") or ", ".join(draft.get("stock_keywords", []))
    if prompt:
        style = ", candid gritty snapshot from a 2001 2-megapixel compact digital camera, harsh direct flash, blown highlights, greenish-yellow tint, color noise, JPEG artifacts, person glancing at camera mid-motion, medium close-up, Israel, no text"
        for seed in range(1, 4):
            cands.append({"url": pollinations_url(prompt + style, seed), "credit": "AI", "ai": True})
    return cands


def download(url, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, timeout=120)
            if r.ok and r.headers.get("content-type", "").startswith("image"):
                return r.content
            print("image fetch status", r.status_code)
        except Exception as e:
            print("image fetch error:", e)
        time.sleep(16)  # Pollinations anonymous tier: 1 request / 15s
    return None


def make_cutout(prompt, seed=1):
    """AI image of a single object on white, with the background removed. Returns PNG bytes or None."""
    import io
    url = pollinations_url(prompt + ", single object isolated on a plain white background, "
                           "full object in frame, realistic studio photo, no text", seed)
    raw = download(url)
    if raw is None:
        return None
    from rembg import remove, new_session  # heavy import, only for collage posts
    from PIL import Image
    out = remove(Image.open(io.BytesIO(raw)), session=new_session("isnet-general-use"))
    box = out.getbbox()
    if box:
        out = out.crop(box)
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()
