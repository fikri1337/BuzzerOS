import json
import re

from src.paths import SESSIONS_DIR

ACCOUNT_LABELS_FILE = SESSIONS_DIR / "account_labels.json"
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._]+$")


def normalize_account_username(value: str) -> str:
    username = value.strip().lstrip("@")
    if not username:
        raise ValueError("Username akun tidak boleh kosong.")
    if not USERNAME_PATTERN.fullmatch(username):
        raise ValueError(
            "Username akun tidak valid. Gunakan huruf, angka, titik, dan underscore."
        )
    return username


def load_account_labels() -> dict[str, str]:
    if not ACCOUNT_LABELS_FILE.exists():
        return {}
    try:
        data = json.loads(ACCOUNT_LABELS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(
            f"File label akun rusak ({ACCOUNT_LABELS_FILE.name}): {error.msg}"
        ) from error
    if not isinstance(data, dict):
        raise ValueError(
            f"Format label akun tidak valid di {ACCOUNT_LABELS_FILE.name}."
        )
    return {str(key): str(value) for key, value in data.items()}


def save_account_labels(labels: dict[str, str]) -> None:
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    ACCOUNT_LABELS_FILE.write_text(
        json.dumps(labels, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def get_account_label(name: str) -> str | None:
    return load_account_labels().get(name)


def set_account_label(name: str, username: str) -> str:
    labels = load_account_labels()
    labels[name] = normalize_account_username(username)
    save_account_labels(labels)
    return labels[name]


def remove_account_label(name: str) -> None:
    labels = load_account_labels()
    if name not in labels:
        return
    del labels[name]
    if labels:
        save_account_labels(labels)
    elif ACCOUNT_LABELS_FILE.exists():
        ACCOUNT_LABELS_FILE.unlink()


def rename_account_label(old_name: str, new_name: str) -> None:
    labels = load_account_labels()
    if old_name not in labels:
        return
    labels[new_name] = labels.pop(old_name)
    save_account_labels(labels)
