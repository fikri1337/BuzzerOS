from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SESSIONS_DIR = ROOT / "sessions"
PROXIES_DIR = ROOT / "proxies"
IMAGE_SOURCE_DIR = ROOT / "image-source"
KOMENTAR_DIR = ROOT / "komentar"
COMMENTS_FILE = KOMENTAR_DIR / "comments.txt"

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
