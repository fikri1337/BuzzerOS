import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from src.account_labels import ACCOUNT_LABELS_FILE
from src.cookie_loader import get_user_id_from_cookies, load_cookies_from_file
from src.fingerprint import get_user_agent_for_account
from src.paths import COMMENTS_FILE, IMAGE_EXTENSIONS, IMAGE_SOURCE_DIR, SESSIONS_DIR
from src.proxy_loader import load_proxy_for_account


@dataclass
class Account:
    name: str
    session_file: Path
    cookies: list[dict]
    user_id: str | None
    user_agent: str
    proxy: dict | None = None


@dataclass
class CommentAssignment:
    slot: int
    account: Account
    comment: str


def validate_unique_accounts(accounts: list[Account]) -> None:
    user_ids: dict[str, str] = {}
    for account in accounts:
        if not account.user_id:
            continue
        if account.user_id in user_ids and user_ids[account.user_id] != account.name:
            raise ValueError(
                f"Akun '{account.name}' dan '{user_ids[account.user_id]}' "
                f"memakai user_id Instagram yang sama ({account.user_id}). "
                "Setiap file session harus akun IG berbeda."
            )
        user_ids[account.user_id] = account.name


def load_accounts() -> list[Account]:
    session_files = [
        path
        for path in sorted(SESSIONS_DIR.glob("*.json"))
        if path.name != ACCOUNT_LABELS_FILE.name
    ]
    if not session_files:
        raise FileNotFoundError(
            f"Tidak ada session di folder '{SESSIONS_DIR}'. "
            "Simpan file cookie JSON per akun di sana."
        )

    accounts: list[Account] = []
    for session_file in session_files:
        cookies = load_cookies_from_file(session_file)
        user_id = get_user_id_from_cookies(cookies)
        account_name = session_file.stem
        accounts.append(
            Account(
                name=account_name,
                session_file=session_file,
                cookies=cookies,
                user_id=user_id,
                user_agent=get_user_agent_for_account(account_name),
                proxy=load_proxy_for_account(account_name),
            )
        )
    return accounts


def parse_comments_entries(content: str) -> list[tuple[int, str]]:
    """
    Parse teks komentar dengan format:
      [1] komentar akun pertama
      [2] komentar akun kedua

    Setiap baris [n] membuka komentar baru. Slot duplikat diperbolehkan:
      [2] sangat bagus
      [2] luar biasa
    -> dua komentar terpisah untuk worker akun2.
    """
    entries: list[tuple[int, str]] = []
    current_num: int | None = None
    current_lines: list[str] = []

    def flush_current() -> None:
        nonlocal current_num, current_lines
        if current_num is None:
            return
        comment = "\n".join(current_lines).strip()
        if comment:
            entries.append((current_num, comment))
        current_num = None
        current_lines = []

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        match = re.match(r"^\[(\d+)\]\s*(.*)$", line)
        if match:
            flush_current()
            current_num = int(match.group(1))
            rest = match.group(2).strip()
            current_lines = [rest] if rest else []
            continue

        if current_num is not None:
            current_lines.append(line)

    flush_current()
    return entries


def parse_comments_text(content: str) -> dict[int, str]:
    """Ringkasan satu komentar per slot (yang terakhir) — untuk kompatibilitas."""
    comments: dict[int, str] = {}
    for slot, comment in parse_comments_entries(content):
        comments[slot] = comment
    return comments


def worker_account_name(slot: int) -> str:
    """Nama worker untuk slot [n], misalnya [3] -> akun3."""
    return f"akun{slot}"


def build_accounts_by_name(accounts: list[Account]) -> dict[str, Account]:
    return {account.name.lower(): account for account in accounts}


def list_deferred_worker_slots(
    accounts: list[Account],
    entries: list[tuple[int, str]],
) -> list[int]:
    accounts_by_name = build_accounts_by_name(accounts)
    deferred: list[int] = []
    slots_with_comments = {slot for slot, comment in entries if comment.strip()}
    for slot in sorted(slots_with_comments):
        if worker_account_name(slot).lower() not in accounts_by_name:
            deferred.append(slot)
    return deferred


def parse_comments_map() -> dict[int, str]:
    if not COMMENTS_FILE.exists():
        raise FileNotFoundError(f"File komentar tidak ditemukan: '{COMMENTS_FILE}'")
    return parse_comments_text(COMMENTS_FILE.read_text(encoding="utf-8"))


def plan_mass_comments(
    accounts: list[Account],
    comments_content: str,
    log: Callable[[str], None] | None = None,
    single_account: bool = False,
) -> list[CommentAssignment]:
    """
    Worker mode: [n] dikirim worker akun{n} (sessions/akun{n}.json).
    Urutan eksekusi mengikuti nomor slot; komentar duplikat [n] diurutkan
    sesuai urutan di input. single_account=True: semua komentar via akun1.
    """
    entries = parse_comments_entries(comments_content)
    if not entries:
        raise ValueError("Tidak ada komentar. Gunakan format: [1] teks komentar")

    accounts_by_name = build_accounts_by_name(accounts)

    if single_account:
        if not accounts:
            raise ValueError("Tidak ada akun di sessions/.")

        account = accounts_by_name.get(worker_account_name(1).lower()) or accounts[0]
        assignments: list[CommentAssignment] = []
        for slot, comment in entries:
            if not comment.strip():
                if log:
                    log(f"[!] Komentar [{slot}] dilewati - kosong")
                continue
            assignments.append(
                CommentAssignment(slot=slot, account=account, comment=comment)
            )

        if not assignments:
            raise ValueError("Tidak ada komentar yang bisa dikirim.")

        if log:
            log(
                f"[*] Mode satu akun: {len(assignments)} komentar via worker '{account.name}'"
            )
        return assignments

    indexed_entries = list(enumerate(entries))
    ordered_entries = sorted(indexed_entries, key=lambda item: (item[1][0], item[0]))

    assignments: list[CommentAssignment] = []
    deferred_slots: list[int] = []
    seen_deferred: set[int] = set()

    for _, (slot, comment) in ordered_entries:
        if not comment.strip():
            if log:
                log(f"[!] Komentar [{slot}] dilewati - kosong")
            continue

        worker_name = worker_account_name(slot)
        account = accounts_by_name.get(worker_name.lower())
        if account is None:
            if slot not in seen_deferred:
                deferred_slots.append(slot)
                seen_deferred.add(slot)
                if log:
                    log(
                        f"[!] Worker [{slot}] ditunda - akun '{worker_name}' "
                        "belum ada di sessions/"
                    )
            continue

        assignments.append(
            CommentAssignment(slot=slot, account=account, comment=comment)
        )

    if assignments:
        validate_unique_accounts([item.account for item in assignments])

    if not assignments:
        if deferred_slots:
            nums = ", ".join(f"[{n}]" for n in deferred_slots)
            raise ValueError(
                f"Tidak ada komentar yang bisa dikirim. Worker {nums} belum tersedia."
            )
        raise ValueError("Tidak ada komentar yang bisa dikirim.")

    if deferred_slots and log:
        nums = ", ".join(f"[{n}]" for n in deferred_slots)
        log(f"[!] Worker {nums} ditunda - session akun belum tersedia")

    if log:
        log(f"[*] Worker mode: {len(assignments)} komentar siap dikirim")

    return assignments


def list_images() -> list[Path]:
    if not IMAGE_SOURCE_DIR.exists():
        raise FileNotFoundError(f"Folder '{IMAGE_SOURCE_DIR}' tidak ditemukan.")

    images = [
        path
        for path in IMAGE_SOURCE_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    ]
    if not images:
        raise FileNotFoundError(
            f"Tidak ada gambar di '{IMAGE_SOURCE_DIR}'. "
            f"Format didukung: {', '.join(sorted(IMAGE_EXTENSIONS))}"
        )
    return images
