import time

from src.accounts import Account, load_accounts
from src.browser import BrowserSession, dismiss_popups
from src.errors import AccountResult
from src.logging_util import LogFn
from src.runner import open_account_page
from src.session_check import verify_live_session

_live_cache: dict[str, dict] = {}
_live_cache_at: float | None = None


def get_live_cache() -> tuple[dict[str, dict], float | None]:
    return _live_cache, _live_cache_at


def update_live_cache(results: list[dict]) -> None:
    global _live_cache, _live_cache_at
    _live_cache = {item["name"]: item for item in results}
    _live_cache_at = time.time()


def remap_live_cache_after_renames(renumbered: list[dict[str, str]]) -> None:
    global _live_cache
    if not renumbered:
        return

    rename_map = {item["from"]: item["to"] for item in renumbered}
    updated_cache: dict[str, dict] = {}
    for name, entry in _live_cache.items():
        new_name = rename_map.get(name, name)
        updated_entry = dict(entry)
        updated_entry["name"] = new_name
        updated_cache[new_name] = updated_entry
    _live_cache = updated_cache


def remove_live_cache_entry(name: str) -> None:
    _live_cache.pop(name, None)


def verify_accounts_live(headless: bool = True, log: LogFn | None = None) -> list[dict]:
    """
    Cek session secara live: buka Instagram per akun dengan Playwright.
    Memverifikasi beranda, inbox, dan halaman postingan agar session cukup untuk bot.
    """
    accounts = load_accounts()
    results: list[dict] = []

    with BrowserSession(headless=headless) as browser:
        for index, account in enumerate(accounts, start=1):
            if log:
                log(f"[{index}/{len(accounts)}] Cek live: {account.name}")

            page, context, early_error = open_account_page(browser, account, log)
            if early_error:
                results.append(_result_from_error(account, early_error))
            else:
                valid, message, code = verify_live_session(page, dismiss_popups)
                results.append(
                    {
                        "name": account.name,
                        "valid": valid,
                        "message": message or "Login Instagram berhasil.",
                        "code": code,
                    }
                )

            if context:
                context.close()

    update_live_cache(results)
    return results


def _result_from_error(account: Account, error: AccountResult) -> dict:
    return {
        "name": account.name,
        "valid": False,
        "message": error.message,
        "code": error.error_code,
    }
