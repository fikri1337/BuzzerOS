from playwright.sync_api import Error as PlaywrightError

from src.accounts import Account
from src.browser import dismiss_popups, open_instagram, open_instagram_post
from src.fingerprint import short_user_agent
from src.logging_util import LogFn
from src.proxy_loader import format_proxy_display
from src.errors import (
    ERROR_ACTION_BLOCKED,
    ERROR_COOKIE_EXPIRED,
    ERROR_ELEMENT_NOT_FOUND,
    ERROR_PROXY_FAILED,
    ERROR_TIMEOUT,
    ERROR_UNKNOWN,
    AccountResult,
)
from src.session_check import check_login_on_page, validate_session_file


def preflight_check(accounts: list[Account]) -> list[tuple[Account, str, str]]:
    """Return list of (account, message, error_code) for invalid sessions."""
    problems: list[tuple[Account, str, str]] = []
    for account in accounts:
        valid, message, code = validate_session_file(account.session_file, account.cookies)
        if not valid and message and code:
            problems.append((account, message, code))
    return problems


def log_preflight_warnings(
    problems: list[tuple[Account, str, str]],
    log: LogFn | None = None,
) -> None:
    if not problems:
        return
    writer = log or print
    writer("[!] PERINGATAN - ada session bermasalah sebelum dijalankan:")
    for account, message, code in problems:
        label = account.name
        if account.user_id:
            label += f" (user_id: {account.user_id})"
        writer(f"  [X] {label} [{code}] -> {message}")


def print_preflight_warnings(problems: list[tuple[Account, str, str]]) -> None:
    log_preflight_warnings(problems, print)


def open_account_on_post(
    browser,
    account: Account,
    post_url: str,
    log: LogFn | None = None,
):
    """Buka postingan langsung dengan cookie akun (lebih stabil untuk komentar)."""
    valid, message, code = validate_session_file(account.session_file, account.cookies)
    if not valid:
        return None, None, AccountResult(
            account_name=account.name,
            user_id=account.user_id,
            success=False,
            message=message or "Session tidak valid.",
            error_code=code,
        )

    writer = log or print
    writer(
        f"  Proxy: {format_proxy_display(account.proxy)} | "
        f"UA: {short_user_agent(account.user_agent)}"
    )

    context = browser.new_context_for_account(account)
    try:
        page = context.new_page()
        open_instagram_post(page, post_url, log=writer)
        dismiss_popups(page)
        logged_in, login_message, login_code = check_login_on_page(page)
        if not logged_in:
            context.close()
            return None, None, AccountResult(
                account_name=account.name,
                user_id=account.user_id,
                success=False,
                message=login_message or "Gagal akses postingan dengan cookie.",
                error_code=login_code,
            )
        return page, context, None
    except Exception as error:
        context.close()
        return None, None, exception_to_result(account, error)


def open_account_page(browser, account: Account, log: LogFn | None = None):
    """
    Validasi cookie file + buka Instagram.
    Returns (page, context, error_result) — error_result set if failed early.
    """
    valid, message, code = validate_session_file(account.session_file, account.cookies)
    if not valid:
        return None, None, AccountResult(
            account_name=account.name,
            user_id=account.user_id,
            success=False,
            message=message or "Session tidak valid.",
            error_code=code,
        )

    writer = log or print
    writer(
        f"  Proxy: {format_proxy_display(account.proxy)} | "
        f"UA: {short_user_agent(account.user_agent)}"
    )

    context = browser.new_context_for_account(account)
    try:
        page = open_instagram(context)
        dismiss_popups(page)
        logged_in, login_message, login_code = check_login_on_page(page)
        if not logged_in:
            context.close()
            return None, None, AccountResult(
                account_name=account.name,
                user_id=account.user_id,
                success=False,
                message=login_message or "Gagal login dengan cookie.",
                error_code=login_code,
            )
        return page, context, None
    except Exception as error:
        context.close()
        return None, None, exception_to_result(account, error)


def exception_to_result(account: Account, error: Exception) -> AccountResult:
    message = str(error)
    code = ERROR_UNKNOWN

    if isinstance(error, PlaywrightError):
        if "ERR_PROXY_CONNECTION_FAILED" in message or "ERR_TUNNEL_CONNECTION_FAILED" in message:
            code = ERROR_PROXY_FAILED
            message = (
                "Proxy gagal konek ke Instagram. Coba proxy lain di Proxy Setup "
                "(pastikan status valid + bisa buka IG)."
            )
        elif "Timeout" in message:
            code = ERROR_TIMEOUT
            message = f"Timeout — Instagram tidak merespons: {message}"
        elif "not found" in message.lower():
            code = ERROR_ELEMENT_NOT_FOUND
        elif "interrupted" in message.lower() or "closed" in message.lower():
            code = ERROR_ACTION_BLOCKED
            message = f"Browser terputus atau halaman ditutup: {message}"

    if "Create/New post" in message or "buat posting" in message.lower():
        code = ERROR_ELEMENT_NOT_FOUND
        if "cookie expired" in message.lower() or "login" in message.lower():
            code = ERROR_COOKIE_EXPIRED
        message = f"Gagal buka halaman posting. Coba export ulang cookie akun ini. ({message})"

    if "caption" in message.lower():
        code = ERROR_ELEMENT_NOT_FOUND
        message = f"Gagal mengisi caption. Mungkin belum login atau halaman belum siap. ({message})"

    if "komentar" in message.lower():
        code = ERROR_ELEMENT_NOT_FOUND
        message = f"Gagal mengirim komentar. Pastikan URL postingan valid dan akun bisa akses. ({message})"

    if "like" in message.lower():
        code = ERROR_ELEMENT_NOT_FOUND
        message = f"Gagal like postingan. Pastikan URL postingan valid dan akun bisa akses. ({message})"

    if "follow" in message.lower():
        code = ERROR_ELEMENT_NOT_FOUND
        message = f"Gagal follow akun. Pastikan username/URL profil valid. ({message})"

    if "share" in message.lower() or "mass report" in message.lower() or "titik 3" in message.lower():
        code = ERROR_ELEMENT_NOT_FOUND
        message = f"Gagal Mass Report. Pastikan profil valid dan menu Options tersedia. ({message})"

    return AccountResult(
        account_name=account.name,
        user_id=account.user_id,
        success=False,
        message=message,
        error_code=code,
    )
