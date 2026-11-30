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


def publish_reel(video_path, caption, video_url=None):
    """Reel with the music baked into the MP4. Uploads the file directly (resumable upload);
    falls back to a public URL if given. Video processing can take a few minutes."""
    import os
    container, last_err = None, None
    try:
        r = requests.post(f"{GRAPH}/{IG_USER_ID}/media", data={
            "media_type": "REELS", "upload_type": "resumable", "caption": caption,
            "share_to_feed": "true", "access_token": IG_TOKEN}, timeout=60).json()
        if "id" not in r:
            raise RuntimeError(f"reel container: {r}")
        uri = r.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{r['id']}"
        with open(video_path, "rb") as f:
            up = requests.post(uri, data=f, timeout=300, headers={
                "Authorization": f"OAuth {IG_TOKEN}", "offset": "0",
                "file_size": str(os.path.getsize(video_path))}).json()
        if not up.get("success", True) or "error" in up:
            raise RuntimeError(f"reel upload: {up}")
        container = r["id"]
    except Exception as e:
        last_err = e
        if not video_url:
            raise
        r = requests.post(f"{GRAPH}/{IG_USER_ID}/media", data={
            "media_type": "REELS", "video_url": video_url, "caption": caption,
            "share_to_feed": "true", "access_token": IG_TOKEN}, timeout=60).json()
        if "id" not in r:
            raise RuntimeError(f"reel container: {r} (upload error before: {last_err})")
        container = r["id"]
    for _ in range(60):  # up to ~5 minutes
        s = requests.get(f"{GRAPH}/{container}", params={"fields": "status_code,status", "access_token": IG_TOKEN},
                         timeout=30).json()
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"reel processing: {s}")
        time.sleep(5)
    else:
        raise RuntimeError("reel processing took too long")
    r = requests.post(f"{GRAPH}/{IG_USER_ID}/media_publish",
                      data={"creation_id": container, "access_token": IG_TOKEN}, timeout=60).json()
    if "id" not in r:
        raise RuntimeError(f"publish: {r}")
    return r["id"]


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


def media_insights(media_id):
    """Reach / views / interactions for one post. Tries the newest metric set first, then older ones,
    because which metrics exist depends on the API version and the media type."""
    last = None
    for metrics in ("reach,views,likes,comments,shares,saved", "reach,likes,comments,shares,saved", "reach"):
        r = requests.get(f"{GRAPH}/{media_id}/insights",
                         params={"metric": metrics, "access_token": IG_TOKEN}, timeout=30).json()
        if "data" in r:
            out = {}
            for m in r["data"]:
                if m.get("values"):
                    out[m["name"]] = m["values"][0].get("value")
                elif m.get("total_value"):
                    out[m["name"]] = m["total_value"].get("value")
            return out
        last = r.get("error", {}).get("message", str(r))
    raise RuntimeError(last)


def account_info():
    r = requests.get(f"{GRAPH}/{IG_USER_ID}", params={"fields": "username,followers_count,media_count",
                                                     "access_token": IG_TOKEN}, timeout=30).json()
    if "error" in r:
        raise RuntimeError(r["error"].get("message", "unknown error"))
    return r
