"""Instagram Graph API publishing (free). Two steps: create container, then publish."""
import time
import requests
from .config import GRAPH, IG_USER_ID, IG_TOKEN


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
