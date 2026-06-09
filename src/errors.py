import threading
from dataclasses import dataclass, field
from datetime import datetime


ERROR_COOKIE_EXPIRED = "COOKIE_EXPIRED"
ERROR_SESSION_MISSING = "SESSION_MISSING"
ERROR_CSRF_MISSING = "CSRF_MISSING"
ERROR_NOT_LOGGED_IN = "NOT_LOGGED_IN"
ERROR_CHECKPOINT = "CHECKPOINT"
ERROR_CHALLENGE = "CHALLENGE"
ERROR_ACTION_BLOCKED = "ACTION_BLOCKED"
ERROR_ELEMENT_NOT_FOUND = "ELEMENT_NOT_FOUND"
ERROR_TIMEOUT = "TIMEOUT"
ERROR_PROXY_FAILED = "PROXY_FAILED"
ERROR_UNKNOWN = "UNKNOWN"


@dataclass
class AccountResult:
    account_name: str
    user_id: str | None
    success: bool
    message: str
    error_code: str | None = None


@dataclass
class RunReport:
    results: list[AccountResult] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def add(self, result: AccountResult) -> None:
        with self._lock:
            self.results.append(result)

    @property
    def success_count(self) -> int:
        return sum(1 for item in self.results if item.success)

    @property
    def failed_count(self) -> int:
        return sum(1 for item in self.results if not item.success)

    def to_dict(self, action_label: str) -> dict:
        return {
            "action": action_label,
            "total": len(self.results),
            "success": self.success_count,
            "failed": self.failed_count,
            "results": [
                {
                    "account_name": item.account_name,
                    "user_id": item.user_id,
                    "success": item.success,
                    "message": item.message,
                    "error_code": item.error_code,
                }
                for item in self.results
            ],
        }

    def print_summary(self, action_label: str) -> None:
        print("\n" + "=" * 50)
        print(f"  RINGKASAN - {action_label}")
        print("=" * 50)

        successes = [item for item in self.results if item.success]
        failures = [item for item in self.results if not item.success]

        print(f"\nTotal akun : {len(self.results)}")
        print(f"Berhasil   : {len(successes)}")
        print(f"Gagal      : {len(failures)}")

        if successes:
            print("\n[BERHASIL]")
            for item in successes:
                label = _format_account(item.account_name, item.user_id)
                print(f"  [OK] {label}")
                print(f"    -> {item.message}")

        if failures:
            print("\n[GAGAL]")
            for item in failures:
                label = _format_account(item.account_name, item.user_id)
                code = f" [{item.error_code}]" if item.error_code else ""
                print(f"  [X] {label}{code}")
                print(f"    -> {item.message}")

        expired = [item for item in failures if item.error_code == ERROR_COOKIE_EXPIRED]
        if expired:
            print(f"\n[!] {len(expired)} akun cookie-nya EXPIRED - export ulang dari browser.")

        print("=" * 50 + "\n")


def _format_account(name: str, user_id: str | None) -> str:
    if user_id:
        return f"{name} (user_id: {user_id})"
    return name


def format_expiry(timestamp: float | int) -> str:
    return datetime.fromtimestamp(timestamp).strftime("%d/%m/%Y %H:%M")
