"""Free image sources: Pexels (stock photos) and Pollinations (AI, no key needed)."""
import time
import urllib.parse
import requests
from .config import PIXABAY_KEY, PEXELS_KEY, POLLINATIONS_KEY, MAX_IMAGE_CANDIDATES


def pexels_candidates(keywords):
    """Return a list of {url, credit} for the draft's stock keywords."""
    if not PEXELS_KEY or not keywords:
        return []
    query = " ".join(keywords[:4])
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


def pixabay_candidates(keywords):
    if not PIXABAY_KEY or not keywords:
        return []
    r = requests.get("https://pixabay.com/api/", params={
        "key": PIXABAY_KEY, "q": " ".join(keywords[:4]), "image_type": "photo",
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
        for source in (pixabay_candidates, pexels_candidates):
            try:
                cands += source(draft.get("stock_keywords", []))
            except Exception as e:  # keep going with the next source / AI fallback
                print(source.__name__, "error:", e)
    prompt = draft.get("ai_prompt") or ", ".join(draft.get("stock_keywords", []))
    if prompt:
        style = ", realistic press photo, natural light, Israel, editorial news photography"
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
