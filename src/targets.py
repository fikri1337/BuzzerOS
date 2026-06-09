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
