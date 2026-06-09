import time

from src.accounts import Account, load_accounts
from src.browser import BrowserSession
from src.errors import AccountResult
from src.logging_util import LogFn
from src.runner import open_account_page

_live_cache: dict[str, dict] = {}
_live_cache_at: float | None = None


def get_live_cache() -> tuple[dict[str, dict], float | None]:
    return _live_cache, _live_cache_at


def update_live_cache(results: list[dict]) -> None:
    global _live_cache, _live_cache_at
    _live_cache = {item["name"]: item for item in results}
    _live_cache_at = time.time()


def verify_accounts_live(headless: bool = False, log: LogFn | None = None) -> list[dict]:
    """
    Cek session secara live: buka Instagram per akun dengan Playwright.
    Ini lebih akurat daripada cek expiry cookie di file saja.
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
                results.append(
                    {
                        "name": account.name,
                        "valid": True,
                        "message": "Login Instagram berhasil.",
                        "code": None,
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
