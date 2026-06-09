from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import count

from src.accounts import Account, CommentAssignment, load_accounts, plan_mass_comments
from src.browser import BrowserSession, dismiss_popups, post_comment, random_delay
from src.instagram_urls import normalize_post_url
from src.errors import AccountResult, RunReport
from src.logging_util import LogCollector, LogFn
from src.runner import (
    exception_to_result,
    log_preflight_warnings,
    open_account_on_post,
    preflight_check,
)
MAX_PARALLEL_WORKERS = 20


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


def _clamp_max_parallel(max_parallel: int) -> int:
    return max(1, min(int(max_parallel), MAX_PARALLEL_WORKERS))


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

    page, context, early_error = open_account_on_post(
        browser, account, post_url, writer
    )
    if early_error:
        _log_result(writer, early_error)
        report.add(early_error)
        return

    try:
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


def _build_group_schedule(
    groups: list[list[CommentAssignment]],
) -> list[tuple[list[CommentAssignment], int]]:
    schedule: list[tuple[list[CommentAssignment], int]] = []
    next_index = 1
    for group in groups:
        schedule.append((group, next_index))
        next_index += len(group)
    return schedule


def _run_groups_sequential(
    browser: BrowserSession,
    post_url: str,
    schedule: list[tuple[list[CommentAssignment], int]],
    writer: LogFn,
    report: RunReport,
    total_count: int,
) -> None:
    for group_index, (group, start_index) in enumerate(schedule):
        _run_comment_batch(
            browser,
            post_url,
            group,
            writer,
            report,
            start_index=start_index,
            total_count=total_count,
        )
        if group_index < len(schedule) - 1:
            random_delay(log=writer)


def _run_groups_parallel(
    post_url: str,
    schedule: list[tuple[list[CommentAssignment], int]],
    writer: LogFn,
    report: RunReport,
    total_count: int,
    max_parallel: int,
    headless: bool,
) -> None:
    writer(
        f"[*] Mode paralel: max {max_parallel} browser/tab, "
        f"{len(schedule)} antrian akun di pool"
    )
    if not headless:
        writer(
            f"[*] Anti-detect aktif — hingga {max_parallel} jendela Chrome "
            "akan terbuka (grid), masing-masing pakai proxy akun."
        )
    else:
        writer("[*] Anti-detect aktif (mode headless).")

    slot_counter = count()

    def worker(task: tuple[list[CommentAssignment], int]) -> None:
        group, start_index = task
        account = group[0].account
        window_slot = next(slot_counter) % max_parallel
        writer(
            f"[>] Slot {window_slot + 1}/{max_parallel}: mulai {_account_label(account)} "
            f"({len(group)} komentar)"
        )
        with BrowserSession(headless=headless, window_slot=window_slot) as browser:
            _run_comment_batch(
                browser,
                post_url,
                group,
                writer,
                report,
                start_index=start_index,
                total_count=total_count,
            )
        writer(f"[<] Slot pool: selesai {_account_label(account)}")

    with ThreadPoolExecutor(max_workers=max_parallel) as executor:
        futures = [executor.submit(worker, task) for task in schedule]
        for future in as_completed(futures):
            future.result()


def execute(
    post_url: str,
    comments_content: str,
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

    if not comments_content.strip():
        raise ValueError("Konten komentar tidak boleh kosong.")

    accounts = load_accounts()
    assignments = plan_mass_comments(accounts, comments_content, log=writer)
    problems = preflight_check([item.account for item in assignments])
    log_preflight_warnings(problems, writer)

    writer(f"Akan mengirim {len(assignments)} komentar (worker akunN).")
    for item in assignments:
        writer(
            f"  worker akun{item.slot} -> {_account_label(item.account)} <- {item.comment}"
        )

    groups = _group_consecutive_assignments(assignments)
    schedule = _build_group_schedule(groups)
    report = RunReport()

    if use_parallel:
        _run_groups_parallel(
            post_url,
            schedule,
            writer,
            report,
            total_count=len(assignments),
            max_parallel=max_parallel,
            headless=headless,
        )
    else:
        with BrowserSession(headless=headless) as browser:
            _run_groups_sequential(
                browser,
                post_url,
                schedule,
                writer,
                report,
                total_count=len(assignments),
            )

    payload = report.to_dict("Mass Komentar")
    payload["parallel"] = use_parallel
    payload["max_parallel"] = max_parallel if use_parallel else 1
    if log is None:
        payload["logs"] = collector.lines
    return payload


def run(headless: bool = False) -> None:
    print("\n=== Mass Komentar ===\n")
    post_url = input("\nMasukkan URL postingan target: ").strip()
    if input("\nLanjut kirim komentar? (y/n): ").strip().lower() != "y":
        print("Dibatalkan.")
        return
    comments = input("\nPaste komentar ([1] ... [2] ...): ").strip()
    parallel = input("\nParalel? (y/n): ").strip().lower() == "y"
    max_parallel = 5
    if parallel:
        raw = input("Max browser paralel (1-20, default 5): ").strip()
        if raw.isdigit():
            max_parallel = int(raw)
    result = execute(
        post_url,
        comments,
        headless=headless,
        parallel=parallel,
        max_parallel=max_parallel,
        log=print,
    )
    print(f"\nSelesai. Berhasil: {result['success']}, Gagal: {result['failed']}")

