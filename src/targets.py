import re

RESERVED_PATHS = {
    "p",
    "reel",
    "reels",
    "stories",
    "explore",
    "accounts",
    "direct",
    "create",
    "tv",
    "legal",
    "about",
}


def parse_target_username(text: str) -> str:
    """Terima username (@user), user, atau URL profil Instagram."""
    value = text.strip().rstrip("/")
    if not value:
        raise ValueError("Username atau URL tidak boleh kosong.")

    if "instagram.com" in value:
        match = re.search(r"instagram\.com/([A-Za-z0-9._]+)", value, re.IGNORECASE)
        if not match:
            raise ValueError("Format URL Instagram tidak valid.")
        username = match.group(1)
        if username.lower() in RESERVED_PATHS:
            raise ValueError("URL bukan halaman profil akun.")
        return username

    username = value.lstrip("@")
    if not re.fullmatch(r"[A-Za-z0-9._]+", username):
        raise ValueError("Username tidak valid. Hanya huruf, angka, titik, underscore.")
    return username


def profile_url(username: str) -> str:
    return f"https://www.instagram.com/{username}/"


def normalize_instagram_post_url(url: str) -> str:
    url = url.strip()
    if not url:
        raise ValueError("URL postingan tidak boleh kosong.")
    if "instagram.com" not in url:
        raise ValueError("URL harus link Instagram.")
    return url


def extract_post_shortcode(url: str) -> str | None:
    match = re.search(
        r"instagram\.com/(?:p|reels?)/([A-Za-z0-9_-]+)",
        url,
        re.IGNORECASE,
    )
    return match.group(1) if match else None


def build_post_url_variants(url: str) -> list[str]:
    """
    Urutan URL untuk membuka postingan yang sama.
    /p/ diprioritaskan karena layout Reels (/reels/) sering tanpa kolom komentar.
    """
    normalized = normalize_instagram_post_url(url)
    shortcode = extract_post_shortcode(normalized)
    if not shortcode:
        return [normalized]

    candidates = [
        f"https://www.instagram.com/p/{shortcode}/",
        f"https://www.instagram.com/reel/{shortcode}/",
        normalized,
    ]

    seen: set[str] = set()
    variants: list[str] = []
    for candidate in candidates:
        base = candidate.split("?", 1)[0].rstrip("/") + "/"
        if base not in seen:
            seen.add(base)
            variants.append(base)
    return variants
