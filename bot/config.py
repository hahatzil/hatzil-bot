import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRAFTS = ROOT / "posts" / "drafts"
MEDIA = ROOT / "media"
STATE = ROOT / "state" / "telegram.json"
TEMPLATE = ROOT / "template" / "hatzil_template.html"

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
PEXELS_KEY = os.environ.get("PEXELS_API_KEY", "")
PIXABAY_KEY = os.environ.get("PIXABAY_API_KEY", "")
POLLINATIONS_KEY = os.environ.get("POLLINATIONS_KEY", "")  # optional, removes watermark
IG_USER_ID = os.environ.get("IG_USER_ID", "")
IG_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "")
# Tokens from "API setup with Instagram login" start with "IG" and use graph.instagram.com;
# Page tokens from Facebook login use graph.facebook.com. Unversioned = app default version.
GRAPH = "https://graph.instagram.com" if IG_TOKEN.startswith("IG") else "https://graph.facebook.com"

# "owner/repo" — set automatically inside GitHub Actions
REPO = os.environ.get("GITHUB_REPOSITORY", "")
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")

HASHTAGS = "\n\n#החציל #סאטירה"
MAX_IMAGE_CANDIDATES = 8

# Publishing queue (Israel time). Approved posts wait and go out one per slot.
QUEUE_SLOTS = ["08:30", "12:30", "17:00", "21:00"]
QUEUE_MAX_PER_DAY = 4
QUEUE_MIN_GAP_MINUTES = 150


def ig_enabled() -> bool:
    return bool(IG_USER_ID and IG_TOKEN)


def raw_url(rel_path: str) -> str:
    return f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{rel_path}"
