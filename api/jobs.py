import threading
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

_WIB = ZoneInfo("Asia/Jakarta")


def _format_job_time(value: datetime | str) -> str:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(_WIB).strftime("%d %b %Y %H:%M:%S WIB")


def _format_duration(started_at: str, finished_at: str) -> str:
    start = datetime.fromisoformat(started_at)
    end = datetime.fromisoformat(finished_at)
    seconds = max(0, int((end - start).total_seconds()))
    if seconds < 60:
        return f"{seconds} detik"
    minutes, rem = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes} menit {rem} detik"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} jam {minutes} menit"


@dataclass
class Job:
    id: str
    name: str
    status: str = "queued"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    started_at: str | None = None
    finished_at: str | None = None
    logs: list[str] = field(default_factory=list)
    result: dict[str, Any] | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "logs": self.logs,
            "result": self.result,
            "error": self.error,
        }


class JobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, name: str, runner: Callable[[Callable[[str], None]], dict]) -> Job:
        job_id = uuid.uuid4().hex[:12]
        job = Job(id=job_id, name=name)
        with self._lock:
            self._jobs[job_id] = job

        thread = threading.Thread(target=self._run_job, args=(job, runner), daemon=True)
        thread.start()
        return job

    def _run_job(self, job: Job, runner: Callable[[Callable[[str], None]], dict]) -> None:
        def log(message: str) -> None:
            with self._lock:
                job.logs.append(message)

        job.status = "running"
        job.started_at = datetime.now(timezone.utc).isoformat()
        log(f"[*] Start time: {_format_job_time(job.started_at)}")
        try:
            job.result = runner(log)
            job.status = "completed"
        except Exception as error:
            job.status = "failed"
            job.error = str(error)
            log(f"[ERROR] {error}")
            log(traceback.format_exc())
        finally:
            job.finished_at = datetime.now(timezone.utc).isoformat()
            log(f"[*] Finish time: {_format_job_time(job.finished_at)}")
            if job.started_at:
                log(f"[*] Durasi: {_format_duration(job.started_at, job.finished_at)}")
            if job.status in {"completed", "failed"}:
                try:
                    from api.database import save_job_history

                    save_job_history(job.to_dict())
                    log("[*] Job disimpan ke database.")
                except Exception as error:
                    log(f"[WARN] Gagal simpan job ke database: {error}")

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list_jobs(self, limit: int = 20) -> list[Job]:
        with self._lock:
            jobs = list(self._jobs.values())
        jobs.sort(key=lambda item: item.created_at, reverse=True)
        return jobs[:limit]

    def delete(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job and job.status in {"queued", "running"}:
                raise ValueError("Job masih berjalan. Tunggu selesai dulu.")
            if job_id in self._jobs:
                del self._jobs[job_id]
                return True
        return False

    def clear_finished(self) -> int:
        with self._lock:
            if any(job.status in {"queued", "running"} for job in self._jobs.values()):
                raise ValueError("Ada job yang masih berjalan. Tunggu selesai dulu.")
            removable = [
                job_id
                for job_id, job in self._jobs.items()
                if job.status in {"completed", "failed"}
            ]
            for job_id in removable:
                del self._jobs[job_id]
        return len(removable)

    def has_running_jobs(self) -> bool:
        with self._lock:
            return any(job.status in {"queued", "running"} for job in self._jobs.values())


job_manager = JobManager()
