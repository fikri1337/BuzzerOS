import json
import re

from src.account_labels import (
    get_account_label,
    remove_account_label,
    rename_account_label,
    set_account_label,
)
from src.accounts import Account, load_accounts
from src.cookie_loader import get_user_id_from_cookies, parse_edit_this_cookie
from src.fingerprint import get_user_agent_for_account
from src.paths import PROXIES_DIR, SESSIONS_DIR
from src.cookie_loader import load_cookies_from_file
from src.proxy_loader import format_proxy_display, load_proxy_for_account, parse_proxy_line
from src.live_session import (
    get_live_cache,
    reconcile_live_cache_with_accounts,
    remap_live_cache_after_renames,
    remove_live_cache_entry,
    trigger_live_verify_if_needed,
)
from src.runner import preflight_check

ACCOUNT_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9_-]+$")
AKUN_NAME_PATTERN = re.compile(r"^akun(\d+)$", re.IGNORECASE)
RENUMBER_TEMP_PREFIX = "__renum__"


def normalize_account_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise ValueError("Nama akun tidak boleh kosong.")
    if not ACCOUNT_NAME_PATTERN.match(name):
        raise ValueError(
            "Nama akun hanya boleh huruf, angka, underscore, dan strip (-)."
        )
    return name


def list_existing_akun_numbers() -> list[int]:
    """Cek nomor akunN dari sessions/*.json dan proxies/*.txt."""
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    PROXIES_DIR.mkdir(parents=True, exist_ok=True)
    numbers: list[int] = []
    for directory, suffix in ((SESSIONS_DIR, ".json"), (PROXIES_DIR, ".txt")):
        for path in directory.glob(f"*{suffix}"):
            match = re.fullmatch(r"akun(\d+)", path.stem, re.IGNORECASE)
            if match:
                numbers.append(int(match.group(1)))
    return sorted(set(numbers))


def suggest_next_account_name() -> str:
    numbers = list_existing_akun_numbers()
    return f"akun{max(numbers, default=0) + 1}"


def get_proxy_raw(account_name: str) -> str | None:
    proxy_file = PROXIES_DIR / f"{account_name}.txt"
    if not proxy_file.exists():
        return None
    lines = [
        line.strip()
        for line in proxy_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    return lines[0] if lines else None


def get_account_detail(name: str) -> dict:
    name = normalize_account_name(name)
    session_path = SESSIONS_DIR / f"{name}.json"
    if not session_path.exists():
        raise ValueError(f"Akun '{name}' tidak ditemukan.")

    cookies = load_cookies_from_file(session_path)
    user_id = get_user_id_from_cookies(cookies)
    account = Account(
        name=name,
        session_file=session_path,
        cookies=cookies,
        user_id=user_id,
        user_agent=get_user_agent_for_account(name),
        proxy=load_proxy_for_account(name),
    )
    problems = preflight_check([account])
    cookie_valid = len(problems) == 0
    cookie_error = problems[0][1] if problems else None
    cookie_error_code = problems[0][2] if problems else None

    live_cache, live_checked_at = get_live_cache()
    live = live_cache.get(name)
    if live is not None:
        session_valid = live["valid"]
        session_error = live.get("message")
        session_error_code = live.get("code")
        check_mode = "live"
    else:
        session_valid = cookie_valid
        session_error = cookie_error
        session_error_code = cookie_error_code
        check_mode = "cookie"

    return {
        "name": name,
        "account_username": get_account_label(name),
        "user_id": user_id,
        "proxy": format_proxy_display(account.proxy),
        "proxy_raw": get_proxy_raw(name) or "",
        "cookie_valid": cookie_valid,
        "session_valid": session_valid,
        "session_error": session_error,
        "session_error_code": session_error_code,
        "check_mode": check_mode,
        "live_checked_at": live_checked_at,
        "session_file": str(session_path),
        "proxy_file": str(PROXIES_DIR / f"{name}.txt"),
    }


def update_account(
    name: str,
    proxy: str | None = None,
    account_username: str | None = None,
    *,
    update_proxy: bool = False,
) -> dict:
    name = normalize_account_name(name)
    session_path = SESSIONS_DIR / f"{name}.json"
    if not session_path.exists():
        raise ValueError(f"Akun '{name}' tidak ditemukan.")

    if account_username is not None:
        set_account_label(name, account_username)

    proxy_path = PROXIES_DIR / f"{name}.txt"
    proxy_saved = False
    if update_proxy:
        if proxy and proxy.strip():
            PROXIES_DIR.mkdir(parents=True, exist_ok=True)
            parse_proxy_line(proxy)
            proxy_path.write_text(proxy.strip() + "\n", encoding="utf-8")
            proxy_saved = True
        elif proxy_path.exists():
            proxy_path.unlink()

    detail = get_account_detail(name)
    detail["proxy_saved"] = proxy_saved
    return detail


def update_account_proxy(name: str, proxy: str | None) -> dict:
    return update_account(name, proxy=proxy, update_proxy=True)


def validate_session_json(raw: str) -> list[dict]:
    raw = raw.strip()
    if not raw:
        raise ValueError("Session JSON tidak boleh kosong.")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError(f"JSON tidak valid: {error.msg}") from error

    if not isinstance(data, list):
        raise ValueError("Format session harus array JSON (format EditThisCookie).")
    if not data:
        raise ValueError("Array session kosong.")

    for index, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Cookie #{index} bukan object JSON.")
        for field in ("name", "value", "domain"):
            if field not in item or item[field] is None or not str(item[field]).strip():
                raise ValueError(f"Cookie #{index} kurang field '{field}'.")

    parse_edit_this_cookie(data)
    return data


def check_duplicate_user_id(user_id: str | None, exclude_name: str | None = None) -> None:
    if not user_id:
        return
    try:
        accounts = load_accounts()
    except FileNotFoundError:
        return
    for account in accounts:
        if exclude_name and account.name == exclude_name:
            continue
        if account.user_id == user_id:
            raise ValueError(
                f"user_id {user_id} sudah dipakai akun '{account.name}'. "
                "Setiap session harus akun Instagram berbeda."
            )


def save_account(
    name: str,
    session_json: str,
    proxy: str | None = None,
    account_username: str | None = None,
) -> dict:
    name = normalize_account_name(name)
    if not account_username or not account_username.strip():
        raise ValueError("Username akun wajib diisi.")
    data = validate_session_json(session_json)
    playwright_cookies = parse_edit_this_cookie(data)
    user_id = get_user_id_from_cookies(playwright_cookies)

    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    session_path = SESSIONS_DIR / f"{name}.json"
    if session_path.exists():
        raise ValueError(f"Akun '{name}' sudah ada. Gunakan nama lain.")

    check_duplicate_user_id(user_id)

    set_account_label(name, account_username)

    session_path.write_text(
        json.dumps(data, indent=4, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    proxy_saved = False
    if proxy and proxy.strip():
        PROXIES_DIR.mkdir(parents=True, exist_ok=True)
        parse_proxy_line(proxy)
        proxy_path = PROXIES_DIR / f"{name}.txt"
        proxy_path.write_text(proxy.strip() + "\n", encoding="utf-8")
        proxy_saved = True

    account = Account(
        name=name,
        session_file=session_path,
        cookies=playwright_cookies,
        user_id=user_id,
        user_agent=get_user_agent_for_account(name),
        proxy=load_proxy_for_account(name),
    )
    problems = preflight_check([account])
    session_valid = len(problems) == 0
    session_error = problems[0][1] if problems else None
    session_error_code = problems[0][2] if problems else None

    return {
        "name": name,
        "account_username": get_account_label(name),
        "user_id": user_id,
        "session_valid": session_valid,
        "session_error": session_error,
        "session_error_code": session_error_code,
        "proxy_saved": proxy_saved,
        "file": str(session_path),
    }


def parse_akun_number(name: str) -> int | None:
    match = AKUN_NAME_PATTERN.fullmatch(name)
    return int(match.group(1)) if match else None


def _rename_account_storage(old_name: str, new_name: str) -> None:
    old_session = SESSIONS_DIR / f"{old_name}.json"
    new_session = SESSIONS_DIR / f"{new_name}.json"
    if old_session.exists():
        if new_session.exists():
            raise ValueError(
                f"Tidak bisa rename '{old_name}' ke '{new_name}' — file tujuan sudah ada."
            )
        old_session.rename(new_session)

    old_proxy = PROXIES_DIR / f"{old_name}.txt"
    new_proxy = PROXIES_DIR / f"{new_name}.txt"
    if old_proxy.exists():
        if new_proxy.exists():
            raise ValueError(
                f"Tidak bisa rename proxy '{old_name}' ke '{new_name}' — file tujuan sudah ada."
            )
        old_proxy.rename(new_proxy)

    if get_account_label(old_name) is not None:
        rename_account_label(old_name, new_name)


def compact_account_numbers() -> list[dict[str, str]]:
    """
    Rapikan nomor akun supaya selalu berurutan dari akun1 tanpa bolong.
    Contoh: hanya akun2 ada -> jadi akun1. akun2, akun4 -> akun1, akun2.
    """
    numbers = sorted(list_existing_akun_numbers())
    if not numbers:
        return []

    mappings: list[tuple[str, str]] = []
    for new_index, old_number in enumerate(numbers, start=1):
        if old_number != new_index:
            mappings.append((f"akun{old_number}", f"akun{new_index}"))

    if not mappings:
        return []

    renames: list[dict[str, str]] = []

    for old_name, _new_name in mappings:
        temp_name = f"{RENUMBER_TEMP_PREFIX}{old_name}"
        _rename_account_storage(old_name, temp_name)

    for old_name, new_name in mappings:
        temp_name = f"{RENUMBER_TEMP_PREFIX}{old_name}"
        _rename_account_storage(temp_name, new_name)
        renames.append({"from": old_name, "to": new_name})

    return renames


def ensure_accounts_compact() -> list[dict[str, str]]:
    renumbered = compact_account_numbers()
    if renumbered:
        remap_live_cache_after_renames(renumbered)
    reconcile_live_cache_with_accounts()
    return renumbered


def delete_account(name: str) -> dict:
    name = normalize_account_name(name)
    session_path = SESSIONS_DIR / f"{name}.json"
    if not session_path.exists():
        raise ValueError(f"Akun '{name}' tidak ditemukan.")

    session_path.unlink()
    remove_account_label(name)
    proxy_path = PROXIES_DIR / f"{name}.txt"
    if proxy_path.exists():
        proxy_path.unlink()

    remove_live_cache_entry(name)
    renumbered = ensure_accounts_compact()

    return {"deleted": name, "renumbered": renumbered}
