from src.accounts import Account, load_accounts, validate_unique_accounts
from src.browser import BrowserSession, dismiss_popups, follow_user, random_delay
from src.errors import AccountResult, RunReport
from src.logging_util import LogCollector, LogFn
from src.runner import exception_to_result, log_preflight_warnings, open_account_page, preflight_check
from src.targets import parse_target_username, profile_url


def _account_label(account: Account) -> str:
    if account.user_id:
        return f"{account.name} (user_id: {account.user_id})"
    return account.name


def _log_result(log: LogFn, result: AccountResult) -> None:
    status = "[OK]" if result.success else "[FAIL]"
    code = f" ({result.error_code})" if result.error_code else ""
    log(f"  {status}{code} {result.message}")


def execute(target: str, headless: bool = False, log: LogFn | None = None) -> dict:
    collector = LogCollector()
    writer: LogFn = log or collector
    username = parse_target_username(target)

    accounts = load_accounts()
    validate_unique_accounts(accounts)
    problems = preflight_check(accounts)
    log_preflight_warnings(problems, writer)

    writer(f"Follow @{username} dari {len(accounts)} akun.")
    writer(f"URL: {profile_url(username)}")
    report = RunReport()

    with BrowserSession(headless=headless) as browser:
        for index, account in enumerate(accounts):
            writer(f"[{index + 1}/{len(accounts)}] {_account_label(account)}")

            page, context, early_error = open_account_page(browser, account, writer)
            if early_error:
                _log_result(writer, early_error)
                report.add(early_error)
                if index < len(accounts) - 1:
                    random_delay()
                continue

            try:
                dismiss_popups(page)
                message = follow_user(page, username)
                result = AccountResult(
                    account_name=account.name,
                    user_id=account.user_id,
                    success=True,
                    message=message,
                )
                _log_result(writer, result)
                report.add(result)
            except Exception as error:
                result = exception_to_result(account, error)
                _log_result(writer, result)
                report.add(result)
            finally:
                if context:
                    context.close()

            if index < len(accounts) - 1:
                random_delay()

    payload = report.to_dict("Mass Follow")
    if log is None:
        payload["logs"] = collector.lines
    return payload


def run(headless: bool = False) -> None:
    print("\n=== Mass Follow ===\n")
    target = input("\nMasukkan username atau URL profil: ").strip()
    if input("\nLanjut follow? (y/n): ").strip().lower() != "y":
        print("Dibatalkan.")
        return
    result = execute(target, headless=headless, log=print)
    print(f"\nSelesai. Berhasil: {result['success']}, Gagal: {result['failed']}")
