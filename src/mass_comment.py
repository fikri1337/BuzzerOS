from src.accounts import Account, CommentAssignment, load_accounts, plan_mass_comments
from src.browser import BrowserSession, open_post_for_comment, post_comment, random_delay
from src.targets import normalize_instagram_post_url
from src.errors import AccountResult, RunReport
from src.logging_util import LogCollector, LogFn
from src.runner import exception_to_result, log_preflight_warnings, open_account_page, preflight_check
from src.session_check import check_login_on_page


def _account_label(account: Account) -> str:
    if account.user_id:
        return f"{account.name} (user_id: {account.user_id})"
    return account.name


def _log_result(log: LogFn, result: AccountResult) -> None:
    status = "[OK]" if result.success else "[FAIL]"
    code = f" ({result.error_code})" if result.error_code else ""
    log(f"  {status}{code} {result.message}")


def _group_consecutive_assignments(
    assignments: list[CommentAssignment],
) -> list[list[CommentAssignment]]:
    groups: list[list[CommentAssignment]] = []
    for item in assignments:
        if groups and groups[-1][0].account.name == item.account.name:
            groups[-1].append(item)
        else:
            groups.append([item])
    return groups


def _run_comment_batch(
    browser: BrowserSession,
    post_url: str,
    assignments: list[CommentAssignment],
    writer: LogFn,
    report: RunReport,
    start_index: int,
    total_count: int,
) -> None:
    account = assignments[0].account

    page, context, early_error = open_account_page(browser, account, writer)
    if early_error:
        _log_result(writer, early_error)
        report.add(early_error)
        return

    try:
        open_post_for_comment(page, post_url, log=writer)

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

        for offset, item in enumerate(assignments):
            writer(
                f"[{item.slot}] ({start_index + offset}/{total_count}) "
                f"{_account_label(account)}"
            )
            post_comment(page, item.comment)
            result = AccountResult(
                account_name=account.name,
                user_id=account.user_id,
                success=True,
                message=f"Komentar [{item.slot}] berhasil dikirim.",
            )
            _log_result(writer, result)
            report.add(result)
            if offset < len(assignments) - 1:
                random_delay(log=writer)
    except Exception as error:
        result = exception_to_result(account, error)
        _log_result(writer, result)
        report.add(result)
    finally:
        if context:
            context.close()


def execute(
    post_url: str,
    comments_content: str,
    headless: bool = True,
    single_account: bool = False,
    log: LogFn | None = None,
) -> dict:
    collector = LogCollector()
    writer: LogFn = log or collector
    post_url = normalize_instagram_post_url(post_url)

    if not comments_content.strip():
        raise ValueError("Konten komentar tidak boleh kosong.")

    accounts = load_accounts()
    assignments = plan_mass_comments(
        accounts,
        comments_content,
        log=writer,
        single_account=single_account,
    )
    problems = preflight_check([item.account for item in assignments])
    log_preflight_warnings(problems, writer)

    writer(f"Akan mengirim {len(assignments)} komentar (worker akunN).")
    for item in assignments:
        writer(
            f"  worker akun{item.slot} -> {_account_label(item.account)} <- {item.comment}"
        )

    report = RunReport()

    with BrowserSession(headless=headless) as browser:
        if single_account:
            account = assignments[0].account
            writer(
                f"Mode satu akun: {len(assignments)} komentar via {_account_label(account)}"
            )

        groups = _group_consecutive_assignments(assignments)
        next_index = 1
        for group_index, group in enumerate(groups):
            _run_comment_batch(
                browser,
                post_url,
                group,
                writer,
                report,
                start_index=next_index,
                total_count=len(assignments),
            )
            next_index += len(group)
            if group_index < len(groups) - 1:
                random_delay(log=writer)

    payload = report.to_dict("Mass Komentar")
    if log is None:
        payload["logs"] = collector.lines
    return payload


def run(headless: bool = True) -> None:
    print("\n=== Mass Komentar ===\n")
    post_url = input("\nMasukkan URL postingan target: ").strip()
    if input("\nLanjut kirim komentar? (y/n): ").strip().lower() != "y":
        print("Dibatalkan.")
        return
    comments = input("\nPaste komentar ([1] ... [2] ...): ").strip()
    result = execute(post_url, comments, headless=headless, log=print)
    print(f"\nSelesai. Berhasil: {result['success']}, Gagal: {result['failed']}")
