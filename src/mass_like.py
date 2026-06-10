from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import count

from src.accounts import Account, load_accounts, validate_unique_accounts
from src.browser import BrowserSession, dismiss_popups, like_post, open_instagram_post, random_delay
from src.instagram_urls import normalize_post_url
from src.errors import AccountResult, RunReport
from src.logging_util import LogCollector, LogFn
from src.runner import exception_to_result, log_preflight_warnings, open_account_page, preflight_check
from src.session_check import check_login_on_page

MAX_PARALLEL_WORKERS = 20


def _account_label(account: Account) -> str:
    if account.user_id:
        return f"{account.name} (user_id: {account.user_id})"
    return account.name


def _log_result(log: LogFn, result: AccountResult) -> None:
    status = "[OK]" if result.success else "[FAIL]"
    code = f" ({result.error_code})" if result.error_code else ""
    log(f"  {status}{code} {result.message}")


def _clamp_max_parallel(max_parallel: int) -> int:
    return max(1, min(int(max_parallel), MAX_PARALLEL_WORKERS))


def _run_account_like(
    browser: BrowserSession,
    account: Account,
    post_url: str,
    writer: LogFn,
    report: RunReport,
    index: int,
    total: int,
) -> None:
    writer(f"[{index}/{total}] {_account_label(account)}")

    page, context, early_error = open_account_page(browser, account, writer)
    if early_error:
        _log_result(writer, early_error)
        report.add(early_error)
        return

    try:
        dismiss_popups(page)
        open_instagram_post(page, post_url, log=writer)

        logged_in, login_message, login_code = check_login_on_page(page)
        if not logged_in:
            result = AccountResult(
                account_name=account.name,
                user_id=account.user_id,
                success=False,
                message=login_message or "Gagal akses postingan.",
                error_code=login_code,
            )
            _log_result(writer, result)
            report.add(result)
            return

        message = like_post(page)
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


def _run_parallel(
    accounts: list[Account],
    post_url: str,
    writer: LogFn,
    report: RunReport,
    max_parallel: int,
    headless: bool,
) -> None:
    total = len(accounts)
    writer(f"[*] Mode paralel: max {max_parallel} browser/tab, {total} akun di pool")
    if not headless:
        writer(
            f"[*] Anti-detect aktif — hingga {max_parallel} jendela Chrome "
            "akan terbuka (grid), masing-masing pakai proxy akun."
        )
    else:
        writer("[*] Anti-detect aktif (mode headless).")

    slot_counter = count()

    def worker(task: tuple[int, Account]) -> None:
        index, account = task
        window_slot = next(slot_counter) % max_parallel
        writer(f"[>] Slot {window_slot + 1}/{max_parallel}: mulai {_account_label(account)}")
        with BrowserSession(headless=headless, window_slot=window_slot) as browser:
            _run_account_like(
                browser,
                account,
                post_url,
                writer,
                report,
                index=index,
                total=total,
            )
        writer(f"[<] Slot pool: selesai {_account_label(account)}")

    with ThreadPoolExecutor(max_workers=max_parallel) as executor:
        futures = [
            executor.submit(worker, (index, account))
            for index, account in enumerate(accounts, start=1)
        ]
        for future in as_completed(futures):
            future.result()


def execute(
    post_url: str,
    headless: bool = False,
    parallel: bool = False,
    max_parallel: int = 5,
    log: LogFn | None = None,
) -> dict:
    collector = LogCollector()
    writer: LogFn = log or collector
    post_url = normalize_post_url(post_url)
    max_parallel = _clamp_max_parallel(max_parallel)
    use_parallel = parallel and max_parallel > 1

    accounts = load_accounts()
    validate_unique_accounts(accounts)
    problems = preflight_check(accounts)
    log_preflight_warnings(problems, writer)

    writer(f"Like dari {len(accounts)} akun.")
    report = RunReport()

    if use_parallel:
        _run_parallel(
            accounts,
            post_url,
            writer,
            report,
            max_parallel=max_parallel,
            headless=headless,
        )
    else:
        with BrowserSession(headless=headless) as browser:
            for index, account in enumerate(accounts, start=1):
                _run_account_like(
                    browser,
                    account,
                    post_url,
                    writer,
                    report,
                    index=index,
                    total=len(accounts),
                )
                if index < len(accounts):
                    random_delay(log=writer)

    payload = report.to_dict("Mass Like")
    payload["parallel"] = use_parallel
    payload["max_parallel"] = max_parallel if use_parallel else 1
    if log is None:
        payload["logs"] = collector.lines
    return payload


def run(headless: bool = False) -> None:
    print("\n=== Mass Like ===\n")
    post_url = input("\nMasukkan URL postingan target: ").strip()
    if input("\nLanjut like? (y/n): ").strip().lower() != "y":
        print("Dibatalkan.")
        return
    parallel = input("\nParalel? (y/n): ").strip().lower() == "y"
    max_parallel = 5
    if parallel:
        raw = input("Max browser paralel (1-20, default 5): ").strip()
        if raw.isdigit():
            max_parallel = int(raw)
    result = execute(
        post_url,
        headless=headless,
        parallel=parallel,
        max_parallel=max_parallel,
        log=print,
    )
    print(f"\nSelesai. Berhasil: {result['success']}, Gagal: {result['failed']}")
