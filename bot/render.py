"""Render a post (headline + image bytes) to a 1080x1350 JPEG using the HTML template."""
import base64
import json
import os
import shutil
from playwright.sync_api import sync_playwright
from .config import TEMPLATE, ROOT

LAYOUTS = ROOT / "template" / "hatzil_layouts.html"


def _chrome():
    for p in [os.environ.get("CHROME_PATH"), shutil.which("google-chrome"), shutil.which("chromium")]:
        if p:
            return p
    return None  # fall back to Playwright's bundled browser


def render(headline, image_bytes, section, out_path, date="", theme="light"):
    src = ""
    if image_bytes:
        src = "data:image/jpeg;base64," + base64.b64encode(image_bytes).decode()
    post = {"headline": headline, "image": src, "section": section or "", "date": date, "theme": theme}
    with sync_playwright() as p:
        exe = _chrome()
        browser = p.chromium.launch(**({"executable_path": exe} if exe else {}))
        page = browser.new_page(viewport={"width": 1080, "height": 1350})
        page.add_init_script(f"window.POST = {json.dumps(post, ensure_ascii=False)};")
        page.goto(TEMPLATE.as_uri())
        page.wait_for_selector("body[data-ready='1']", timeout=30000)
        page.wait_for_timeout(300)
        page.screenshot(path=str(out_path), type="jpeg", quality=90,
                        clip={"x": 0, "y": 0, "width": 1080, "height": 1350})
        browser.close()
    return out_path


def render_layout(d, image_bytes, out_path, cutout_png=None, people_pngs=None):
    """Collage / social-post layouts (template/hatzil_layouts.html)."""
    post = {"layout": d["layout"], "headline": d.get("headline", ""),
            "social": d.get("social"), "banners": d.get("banners"), "caption": d.get("caption", ""),
            "section": d.get("section", ""), "tv": d.get("tv"), "clip": d.get("clip"),
            "listing": d.get("listing"), "fridge": d.get("fridge")}
    if image_bytes:
        post["image"] = "data:image/jpeg;base64," + base64.b64encode(image_bytes).decode()
    if cutout_png:
        post["cutout"] = "data:image/png;base64," + base64.b64encode(cutout_png).decode()
    if people_pngs:
        post["people"] = ["data:image/png;base64," + base64.b64encode(b).decode() for b in people_pngs]
    with sync_playwright() as p:
        exe = _chrome()
        browser = p.chromium.launch(**({"executable_path": exe} if exe else {}))
        page = browser.new_page(viewport={"width": 1080, "height": 1350})
        page.add_init_script(f"window.POST = {json.dumps(post, ensure_ascii=False)};")
        page.goto(LAYOUTS.as_uri())
        page.wait_for_selector("body[data-ready='1']", timeout=30000)
        page.wait_for_timeout(300)
        page.screenshot(path=str(out_path), type="jpeg", quality=90,
                        clip={"x": 0, "y": 0, "width": 1080, "height": 1350})
        browser.close()
    return out_path


NEWS = ROOT / "template" / "hatzil_news.html"


def render_news(d, image_bytes, out_path):
    """IG-news card (template/hatzil_news.html): photo fading into black, headline with *marker* words,
    small sub line, white logo between two rules. Any pasted circle comes baked into the photo (Gemini)."""
    post = {"headline": d.get("headline", ""), "sub": d.get("sub", ""), "inset_style": "none"}
    if d.get("marker"):
        post["marker"] = d["marker"]
    if image_bytes:
        post["image"] = "data:image/jpeg;base64," + base64.b64encode(image_bytes).decode()
    with sync_playwright() as p:
        exe = _chrome()
        browser = p.chromium.launch(**({"executable_path": exe} if exe else {}))
        page = browser.new_page(viewport={"width": 1080, "height": 1350})
        page.add_init_script(f"window.POST = {json.dumps(post, ensure_ascii=False)};")
        page.goto(NEWS.as_uri())
        page.wait_for_selector("body[data-ready='1']", timeout=30000)
        page.wait_for_timeout(300)
        page.screenshot(path=str(out_path), type="jpeg", quality=90,
                        clip={"x": 0, "y": 0, "width": 1080, "height": 1350})
        browser.close()
    return out_path
