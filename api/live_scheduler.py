import logging
import threading

from api.jobs import job_manager
from src.live_session import verify_accounts_live

logger = logging.getLogger(__name__)

LIVE_VERIFY_INTERVAL_SECONDS = 30 * 60


class LiveVerifyScheduler:
    def __init__(self, interval_seconds: int = LIVE_VERIFY_INTERVAL_SECONDS) -> None:
        self.interval_seconds = interval_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="live-verify-scheduler", daemon=True)
        self._thread.start()
        logger.info("Live verify otomatis aktif (interval %d menit).", self.interval_seconds // 60)

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)

    def _loop(self) -> None:
        self._run_once()
        while not self._stop.wait(self.interval_seconds):
            self._run_once()

    def _run_once(self) -> None:
        if job_manager.has_running_jobs():
            logger.info("Live verify otomatis ditunda — bot sedang berjalan.")
            return
        try:
            verify_accounts_live(headless=True)
            logger.info("Live verify otomatis selesai.")
        except FileNotFoundError:
            logger.info("Live verify otomatis dilewati — belum ada akun.")
        except Exception:
            logger.exception("Live verify otomatis gagal.")


live_verify_scheduler = LiveVerifyScheduler()
