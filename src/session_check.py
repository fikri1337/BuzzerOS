import time
from pathlib import Path

from playwright.sync_api import Page

from src.errors import (
    ERROR_CHECKPOINT,
    ERROR_CHALLENGE,
    ERROR_COOKIE_EXPIRED,
    ERROR_CSRF_MISSING,
    ERROR_NOT_LOGGED_IN,
    ERROR_SESSION_MISSING,
    format_expiry,
)


def _find_cookie(cookies: list[dict], name: str) -> dict | None:
    for cookie in cookies:
        if cookie["name"] == name:
            return cookie
    return None


def _is_cookie_expired(cookie: dict) -> bool:
    expires = cookie.get("expires")
    if expires is None:
        return False
    return time.time() >= expires


def validate_session_file(path: Path, cookies: list[dict]) -> tuple[bool, str | None, str | None]:
    """
    Cek cookie sebelum buka browser.
    Returns: (valid, error_message, error_code)
    """
    session = _find_cookie(cookies, "sessionid")
    if not session:
        return (
            False,
            f"Cookie 'sessionid' tidak ditemukan di {path.name}. Export ulang cookie dari browser.",
            ERROR_SESSION_MISSING,
        )

    if not session.get("value", "").strip():
        return (
            False,
            f"Cookie 'sessionid' kosong di {path.name}. Export ulang cookie dari browser.",
            ERROR_SESSION_MISSING,
        )

    if _is_cookie_expired(session):
        expired_at = session.get("expires", 0)
        return (
            False,
            f"Cookie session EXPIRED di {path.name} (kedaluwarsa: {format_expiry(expired_at)}). "
            "Login ulang di browser lalu export cookie baru.",
            ERROR_COOKIE_EXPIRED,
        )

    csrf = _find_cookie(cookies, "csrftoken")
    if not csrf:
        return (
            False,
            f"Cookie 'csrftoken' tidak ditemukan di {path.name}. Export ulang cookie dari browser.",
            ERROR_CSRF_MISSING,
        )

    if _is_cookie_expired(csrf):
        expired_at = csrf.get("expires", 0)
        return (
            False,
            f"Cookie csrftoken EXPIRED di {path.name} (kedaluwarsa: {format_expiry(expired_at)}). "
            "Login ulang di browser lalu export cookie baru.",
            ERROR_COOKIE_EXPIRED,
        )

    return True, None, None


def check_login_on_page(page: Page) -> tuple[bool, str | None, str | None]:
    """
    Cek status login setelah buka Instagram.
    Returns: (logged_in, error_message, error_code)
    """
    url = page.url.lower()

    if "/accounts/login" in url or "/accounts/signup" in url:
        return (
            False,
            "Cookie expired — browser diarahkan ke halaman login. Export cookie baru.",
            ERROR_COOKIE_EXPIRED,
        )

    if "/challenge" in url or "/accounts/suspended" in url:
        return (
            False,
            "Akun memerlukan verifikasi atau terkena checkpoint Instagram.",
            ERROR_CHECKPOINT,
        )

    if "/auth_platform" in url or "two_factor" in url:
        return (
            False,
            "Akun memerlukan verifikasi tambahan (2FA / challenge).",
            ERROR_CHALLENGE,
        )

    if page.locator('input[name="username"]').count() > 0:
        return (
            False,
            "Cookie expired — form login muncul. Session tidak valid.",
            ERROR_COOKIE_EXPIRED,
        )

    if page.locator('input[name="password"]').count() > 0:
        return (
            False,
            "Cookie expired — form login muncul. Session tidak valid.",
            ERROR_COOKIE_EXPIRED,
        )

    login_prompt = page.get_by_text("Log in", exact=True)
    if login_prompt.count() > 0 and "/accounts/login" in url:
        return (
            False,
            "Cookie expired — belum login. Export cookie baru dari browser.",
            ERROR_COOKIE_EXPIRED,
        )

    save_login = page.get_by_text("Save your login info?")
    if save_login.count() > 0:
        return True, None, None

    home_indicators = page.locator(
        'svg[aria-label="Home"], '
        'svg[aria-label="Beranda"], '
        'svg[aria-label="New post"], '
        'svg[aria-label="New Post"], '
        'span:has-text("Create")'
    )
    if home_indicators.count() > 0:
        return True, None, None

    if "instagram.com" in url and "/accounts/" not in url:
        return True, None, None

    return (
        False,
        "Status login tidak diketahui — kemungkinan cookie expired atau session invalid.",
        ERROR_NOT_LOGGED_IN,
    )
