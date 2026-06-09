import re
from urllib.parse import urlparse

from src.targets import RESERVED_PATHS

MEDIA_PATH_PREFIXES = ("p", "reel", "reels", "tv")
SHORTCODE_RE = re.compile(
    r"instagram\.com/(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)",
    re.IGNORECASE,
)


def extract_media_shortcode(url: str) -> str | None:
    match = SHORTCODE_RE.search(url)
    return match.group(1) if match else None


def canonical_post_url(shortcode: str) -> str:
    code = shortcode.strip().strip("/")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", code):
        raise ValueError(f"Shortcode Instagram tidak valid: {shortcode}")
    return f"https://www.instagram.com/p/{code}/"


def normalize_post_url(url: str) -> str:
    """
    Samakan semua link media IG ke tampilan klasik /p/{shortcode}/.
    reel, reels, tv → /p/ agar UI komentar konsisten antar akun.
    """
    raw = url.strip()
    if not raw:
        raise ValueError("URL postingan tidak boleh kosong.")

    if not raw.startswith("http"):
        raw = f"https://{raw.lstrip('/')}"

    parsed = urlparse(raw)
    host = (parsed.netloc or "").lower()
    if "instagram.com" not in host:
        raise ValueError("URL harus link Instagram (instagram.com).")

    shortcode = extract_media_shortcode(raw)
    if shortcode:
        return canonical_post_url(shortcode)

    path_parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(path_parts) >= 2 and path_parts[0].lower() in MEDIA_PATH_PREFIXES:
        return canonical_post_url(path_parts[1])

    if len(path_parts) == 1 and path_parts[0].lower() not in RESERVED_PATHS:
        return canonical_post_url(path_parts[0])

    raise ValueError(
        "URL bukan link postingan/reel. "
        "Contoh: https://www.instagram.com/p/ABC123/ "
        "atau https://www.instagram.com/reel/ABC123/"
    )


def is_reels_style_url(url: str) -> bool:
    lowered = url.lower()
    return "/reel/" in lowered or "/reels/" in lowered
