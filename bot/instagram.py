"""Instagram Graph API publishing (free). Two steps: create container, then publish."""
import time
import requests
from .config import GRAPH, IG_USER_ID, IG_TOKEN


def _wait(container):
    for _ in range(20):  # wait until Instagram finished fetching the media
        s = requests.get(f"{GRAPH}/{container}",
                         params={"fields": "status_code", "access_token": IG_TOKEN}, timeout=30).json()
        if s.get("status_code") == "FINISHED":
            return
        if s.get("status_code") == "ERROR":
            raise RuntimeError(f"container error: {s}")
        time.sleep(3)


def _create(params):
    r = requests.post(f"{GRAPH}/{IG_USER_ID}/media", data={**params, "access_token": IG_TOKEN}, timeout=60)
    data = r.json()
    if "id" not in data:
        raise RuntimeError(f"container: {data}")
    _wait(data["id"])
    return data["id"]


def publish_carousel(image_urls, caption):
    """Carousel of 2-10 images: one child container per image, then a CAROUSEL container."""
    children = [_create({"image_url": u, "is_carousel_item": "true"}) for u in image_urls[:10]]
    container = _create({"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption})
    r = requests.post(f"{GRAPH}/{IG_USER_ID}/media_publish",
                      data={"creation_id": container, "access_token": IG_TOKEN}, timeout=60)
    data = r.json()
    if "id" not in data:
        raise RuntimeError(f"publish: {data}")
    return data["id"]


def publish(image_url, caption, ai_generated=False):
    params = {"image_url": image_url, "caption": caption, "access_token": IG_TOKEN}
    if ai_generated:
        params["is_ai_generated"] = "true"
    r = requests.post(f"{GRAPH}/{IG_USER_ID}/media", data=params, timeout=60)
    data = r.json()
    if "id" not in data:
        raise RuntimeError(f"container: {data}")
    container = data["id"]

    for _ in range(20):  # wait until Instagram finished fetching the image
        s = requests.get(f"{GRAPH}/{container}",
                         params={"fields": "status_code", "access_token": IG_TOKEN}, timeout=30).json()
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") == "ERROR":
            raise RuntimeError(f"container error: {s}")
        time.sleep(3)

    r = requests.post(f"{GRAPH}/{IG_USER_ID}/media_publish",
                      data={"creation_id": container, "access_token": IG_TOKEN}, timeout=60)
    data = r.json()
    if "id" not in data:
        raise RuntimeError(f"publish: {data}")
    return data["id"]


def check_token():
    """Returns (ok, message). Used to warn the editor before the token stops working."""
    # Ask about the Instagram account itself; "/me" means different things for different token types.
    r = requests.get(f"{GRAPH}/{IG_USER_ID}", params={"fields": "id,username", "access_token": IG_TOKEN}, timeout=30).json()
    if "error" in r:
        return False, r["error"].get("message", "unknown error")
    return True, r.get("username", "")


def refresh_instagram_login_token():
    """Instagram-login tokens last 60 days; refreshing extends them. Returns days left or None."""
    if not IG_TOKEN.startswith("IG"):
        return None
    r = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": IG_TOKEN}, timeout=30).json()
    if "expires_in" not in r:
        return None
    same = r.get("access_token") == IG_TOKEN
    return {"days_left": int(r["expires_in"]) // 86400, "same_token": same}
