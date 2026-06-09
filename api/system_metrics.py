import threading
from datetime import datetime, timezone

import psutil

_PLAYWRIGHT_BROWSER_NAMES = frozenset(
    {
        "chrome.exe",
        "chromium.exe",
        "headless_shell.exe",
        "chrome",
        "chromium",
        "headless_shell",
    }
)

_cpu_lock = threading.Lock()
_cpu_percent: float = 0.0
_cpu_sampler_started = False


def _cpu_sampler_loop() -> None:
    global _cpu_percent
    # Interval blocking 1 detik — selaras dengan Task Manager (rata-rata per detik)
    while True:
        sample = psutil.cpu_percent(interval=1)
        with _cpu_lock:
            _cpu_percent = sample


def start_cpu_sampler() -> None:
    global _cpu_sampler_started
    if _cpu_sampler_started:
        return
    _cpu_sampler_started = True
    thread = threading.Thread(
        target=_cpu_sampler_loop,
        name="buzzeros-cpu-sampler",
        daemon=True,
    )
    thread.start()


def _get_cpu_percent() -> float:
    start_cpu_sampler()
    with _cpu_lock:
        return _cpu_percent


def _is_playwright_browser_process(proc: psutil.Process) -> bool:
    """Hanya proses Chromium yang diluncurkan Playwright (bukan Chrome biasa user)."""
    try:
        exe = (proc.exe() or "").replace("\\", "/").lower()
        if "ms-playwright" in exe:
            return True

        cmdline = " ".join(proc.cmdline()).replace("\\", "/").lower()
        if "ms-playwright" in cmdline:
            return True
        if "playwright_chromiumdev_profile" in cmdline:
            return True
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return False
    return False


def _count_playwright_processes() -> int:
    count = 0
    for proc in psutil.process_iter(["name"]):
        try:
            name = (proc.info.get("name") or "").lower()
            if name not in _PLAYWRIGHT_BROWSER_NAMES:
                continue
            if _is_playwright_browser_process(proc):
                count += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return count


def get_system_metrics() -> dict:
    memory = psutil.virtual_memory()
    return {
        "cpu_percent": round(_get_cpu_percent(), 1),
        "memory_percent": round(memory.percent, 1),
        "memory_used_mb": round(memory.used / (1024 * 1024)),
        "memory_total_mb": round(memory.total / (1024 * 1024)),
        "playwright_processes": _count_playwright_processes(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
