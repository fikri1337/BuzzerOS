from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SESSIONS_DIR = ROOT / "sessions"
PROXIES_DIR = ROOT / "proxies"
PROXY_POOL_FILE = PROXIES_DIR / "proxy-pool.json"
FREE_PROXY_LIST_URL = "https://www.free-proxy-list.net/"
IPINFO_CHECK_URL = "https://ipinfo.io/json"
INSTAGRAM_CHECK_URL = "https://www.instagram.com/"
IMAGE_SOURCE_DIR = ROOT / "image-source"
KOMENTAR_DIR = ROOT / "komentar"
COMMENTS_FILE = KOMENTAR_DIR / "comments.txt"
DEBUG_DIR = ROOT / "debug"

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
