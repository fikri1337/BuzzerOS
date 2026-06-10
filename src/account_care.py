import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import count
from pathlib import Path

from src.accounts import Account, list_images, load_accounts
from src.browser import (
    BrowserSession,
    click_next_buttons,
    click_share,
    dismiss_popups,
    fill_caption,
    random_delay,
    upload_image,
)
from src.errors import AccountResult, RunReport
from src.logging_util import LogCollector, LogFn
from src.runner import exception_to_result, log_preflight_warnings, open_account_page, preflight_check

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


def _run_account_post(
    browser: BrowserSession,
    account: Account,
    caption: str,
    images: list[Path],
    writer: LogFn,
    report: RunReport,
    index: int,
    total: int,
) -> None:
    image = random.choice(images)
    writer(f"[{index}/{total}] {_account_label(account)} | gambar: {image.name}")

    page, context, early_error = open_account_page(browser, account, writer)
    if early_error:
        _log_result(writer, early_error)
        report.add(early_error)
        return

    try:
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                dismiss_popups(page)
                upload_image(page, str(image))
                click_next_buttons(page)
                fill_caption(page, caption)
                click_share(page)
                result = AccountResult(
                    account_name=account.name,
                    user_id=account.user_id,
                    success=True,
                    message="Postingan berhasil dibuat.",
                )
                _log_result(writer, result)
                report.add(result)
                return
            except Exception as error:
                last_error = error
                if attempt == 0 and "buat posting" in str(error).lower():
                    writer(
                        f"  [!] Coba ulang buka halaman posting untuk {_account_label(account)}..."
                    )
                    page.wait_for_timeout(2000)
                    continue
                break

        if last_error:
            result = exception_to_result(account, last_error)
            _log_result(writer, result)
            report.add(result)
    finally:
        if context:
            context.close()


def _run_parallel(
    accounts: list[Account],
    caption: str,
    images: list[Path],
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
            _run_account_post(
                browser,
                account,
                caption,
                images,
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
    caption: str,
    headless: bool = False,
    parallel: bool = False,
    max_parallel: int = 5,
    log: LogFn | None = None,
) -> dict:
    collector = LogCollector()
    writer: LogFn = log or collector

    if not caption.strip():
        raise ValueError("Caption tidak boleh kosong.")

    accounts = load_accounts()
    images = list_images()
    problems = preflight_check(accounts)
    log_preflight_warnings(problems, writer)

    max_parallel = _clamp_max_parallel(max_parallel)
    use_parallel = parallel and max_parallel > 1

    writer(f"Ditemukan {len(accounts)} akun, {len(images)} gambar tersedia.")
    report = RunReport()

    if use_parallel:
        _run_parallel(
            accounts,
            caption,
            images,
            writer,
            report,
            max_parallel=max_parallel,
            headless=headless,
        )
    else:
        with BrowserSession(headless=headless) as browser:
            for index, account in enumerate(accounts, start=1):
                _run_account_post(
                    browser,
                    account,
                    caption,
                    images,
                    writer,
                    report,
                    index=index,
                    total=len(accounts),
                )
                if index < len(accounts):
                    random_delay(log=writer)

    payload = report.to_dict("Account Care")
    payload["parallel"] = use_parallel
    payload["max_parallel"] = max_parallel if use_parallel else 1
    if log is None:
        payload["logs"] = collector.lines
    return payload


def run(headless: bool = False) -> None:
    print("\n=== Account Care - Buat Postingan ===\n")
    caption = input("\nMasukkan caption (sama untuk semua akun): ").strip()
    if input("\nLanjut posting? (y/n): ").strip().lower() != "y":
        print("Dibatalkan.")
        return
    parallel = input("\nParalel? (y/n): ").strip().lower() == "y"
    max_parallel = 5
    if parallel:
        raw = input("Max browser paralel (1-20, default 5): ").strip()
        if raw.isdigit():
            max_parallel = int(raw)
    result = execute(
        caption,
        headless=headless,
        parallel=parallel,
        max_parallel=max_parallel,
        log=print,
    )
    print(f"\nSelesai. Berhasil: {result['success']}, Gagal: {result['failed']}")
