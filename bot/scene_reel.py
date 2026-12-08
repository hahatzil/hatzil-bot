"""Reels made of the editor's photos, one per sentence (draft field "scenes").

The draft lists scenes [{text, prompt}]. The bot sends one Gemini prompt per scene, the editor replies with the
photos, and when all are in, this renders an animated page from tools/reelfx/formats (photo-news / photo-story)
frame by frame and adds sound effects. bot/reel.py then lays the song under it like any ready-made reel.
"""
import base64
import json
import subprocess
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from .config import ROOT
from . import sfx
from .reel import _ffmpeg
from .render import _chrome

FORMATS = ROOT / "tools" / "reelfx" / "formats"
STYLES = {"news": "photo-news.html", "story": "photo-story.html"}
FPS = 30


def scene_prompt(d, i):
    s = d["scenes"][i]
    cast = d.get("cast_en", "")
    return (f"Create a vertical 9:16 photo: {s['prompt']}. {cast} "
            "Style: looks like a cheap staged stock photo shot on an inexpensive point-and-shoot digital camera: "
            "flat direct flash, slightly washed-out colors, mild noise, everything in focus, no cinematic blur, "
            "ordinary unglamorous Israeli setting. Real-looking ordinary people, looking straight into the camera. "
            "Shot from very close: a tight medium close-up, faces and upper bodies fill most of the frame, never a wide shot. "
            "Keep the same people, faces and clothes as in the previous images of this chat. "
            "Leave the lower third of the frame calm (a caption goes there). No text, no logos, no famous people.")


def render(d, out_rel):
    """Render the reel for draft d to out_rel (repo-relative). Returns the path."""
    style = STYLES.get(d.get("reel_style", "story"), STYLES["story"])
    scenes = [{"text": s["text"], "img": "data:image/jpeg;base64," +
               base64.b64encode((ROOT / d["scene_images"][str(i)]).read_bytes()).decode()}
              for i, s in enumerate(d["scenes"])]
    data = {"scenes": scenes, "tag": d.get("reel_tag", ""), "ticker": d.get("reel_ticker", [])}
    out = ROOT / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    ff = _ffmpeg()
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        exe = _chrome()
        browser = p.chromium.launch(**({"executable_path": exe} if exe else {}))
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        page.add_init_script(f"window.REEL = {json.dumps(data, ensure_ascii=False)};")
        page.goto((FORMATS / style).as_uri())
        page.wait_for_function("window.seek && document.fonts.status === 'loaded'", timeout=30000)
        dur, events = page.evaluate("[window.DURATION, window.SFX || []]")
        silent = Path(tmp) / "v.mp4"
        enc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                                "-c:v", "libx264", "-preset", "medium", "-crf", "27", "-pix_fmt", "yuv420p",
                                "-r", str(FPS), str(silent)], stdin=subprocess.PIPE)
        for i in range(round(dur * FPS)):
            page.evaluate("t => window.seek(t)", i / FPS)
            enc.stdin.write(page.screenshot(type="jpeg", quality=85))
        enc.stdin.close()
        enc.wait()
        browser.close()
        sfx.add(silent, out, dur, events, ff)
    return out
