import random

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


def _account_label(account: Account) -> str:
    if account.user_id:
        return f"{account.name} (user_id: {account.user_id})"
    return account.name


def _log_result(log: LogFn, result: AccountResult) -> None:
    status = "[OK]" if result.success else "[FAIL]"
    code = f" ({result.error_code})" if result.error_code else ""
    log(f"  {status}{code} {result.message}")


def execute(caption: str, headless: bool = False, log: LogFn | None = None) -> dict:
    collector = LogCollector()
    writer: LogFn = log or collector

    if not caption.strip():
        raise ValueError("Caption tidak boleh kosong.")

    accounts = load_accounts()
    images = list_images()
    problems = preflight_check(accounts)
    log_preflight_warnings(problems, writer)

    writer(f"Ditemukan {len(accounts)} akun, {len(images)} gambar tersedia.")
    report = RunReport()

    with BrowserSession(headless=headless) as browser:
        for index, account in enumerate(accounts):
            image = random.choice(images)
            writer(f"[{index + 1}/{len(accounts)}] {_account_label(account)} | gambar: {image.name}")

            page, context, early_error = open_account_page(browser, account, writer)
            if early_error:
                _log_result(writer, early_error)
                report.add(early_error)
                if index < len(accounts) - 1:
                    random_delay()
                continue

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
            except Exception as error:
                result = exception_to_result(account, error)
                _log_result(writer, result)
                report.add(result)
            finally:
                if context:
                    context.close()

            if index < len(accounts) - 1:
                random_delay()

    payload = report.to_dict("Account Care")
    if log is None:
        payload["logs"] = collector.lines
    return payload


def run(headless: bool = False) -> None:
    print("\n=== Account Care - Buat Postingan ===\n")
    caption = input("\nMasukkan caption (sama untuk semua akun): ").strip()
    if input(f"\nLanjut posting? (y/n): ").strip().lower() != "y":
        print("Dibatalkan.")
        return
    result = execute(caption, headless=headless, log=print)
    print(f"\nSelesai. Berhasil: {result['success']}, Gagal: {result['failed']}")
