import http.client
import json
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from src.paths import (
    FREE_PROXY_LIST_URL,
    INSTAGRAM_CHECK_URL,
    IPINFO_CHECK_URL,
    PROXIES_DIR,
    PROXY_POOL_FILE,
    SESSIONS_DIR,
)
from src.proxy_loader import parse_proxy_line

ROW_PATTERN = re.compile(
    r"<tr><td>([\d.]+)</td><td>(\d+)</td><td>([A-Z]{2})</td>"
    r"<td[^>]*>([^<]*)</td><td>([^<]*)</td><td[^>]*>([^<]*)</td>"
    r"<td[^>]*>([^<]*)</td><td[^>]*>([^<]*)</td></tr>",
    re.IGNORECASE,
)

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) BuzzerOS/1.2"


def _sorted_session_names() -> list[str]:
    return sorted(path.stem for path in SESSIONS_DIR.glob("*.json"))


def _now_ts() -> int:
    return int(time.time())


def _proxy_url(ip: str, port: int | str, _https_supported: bool = False) -> str:
    # Kolom "Https" di free-proxy-list = support tunnel HTTPS, bukan skema proxy.
    return f"http://{ip}:{port}"


def _empty_pool() -> dict:
    return {
        "source": FREE_PROXY_LIST_URL,
        "updated_at": None,
        "checked_at": None,
        "proxies": [],
    }


def _normalize_pool_entry(item: dict) -> dict:
    ip = item.get("ip")
    port = item.get("port")
    if ip and port:
        item["proxy_url"] = _proxy_url(ip, port)
    return item


def load_pool() -> dict:
    if not PROXY_POOL_FILE.exists():
        return _empty_pool()
    try:
        pool = json.loads(PROXY_POOL_FILE.read_text(encoding="utf-8"))
        pool["proxies"] = [_normalize_pool_entry(dict(item)) for item in pool.get("proxies", [])]
        return pool
    except json.JSONDecodeError:
        return _empty_pool()


def save_pool(pool: dict) -> None:
    PROXIES_DIR.mkdir(parents=True, exist_ok=True)
    PROXY_POOL_FILE.write_text(
        json.dumps(pool, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _fetch_html(url: str) -> str:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def download_free_proxies() -> dict:
    html = _fetch_html(FREE_PROXY_LIST_URL)
    rows = ROW_PATTERN.findall(html)
    if not rows:
        raise RuntimeError("Gagal parse daftar proxy dari free-proxy-list.net.")

    existing = load_pool()
    assigned_map = {
        item.get("id"): item.get("assigned_to")
        for item in existing.get("proxies", [])
        if item.get("assigned_to")
    }

    proxies: list[dict] = []
    for index, row in enumerate(rows, start=1):
        ip, port, code, country, anonymity, google, https_flag, last_checked = row
        https_supported = https_flag.strip().lower() == "yes"
        proxy = {
            "id": index,
            "ip": ip,
            "port": int(port),
            "country_code": code,
            "country": country.strip(),
            "anonymity": anonymity.strip(),
            "google": google.strip().lower() == "yes",
            "https": https_supported,
            "last_checked": last_checked.strip(),
            "proxy_url": _proxy_url(ip, port, https_supported),
            "status": "unchecked",
            "ipinfo": None,
            "checked_at": None,
            "error": None,
            "assigned_to": assigned_map.get(index),
        }
        proxies.append(proxy)

    pool = {
        "source": FREE_PROXY_LIST_URL,
        "updated_at": _now_ts(),
        "checked_at": existing.get("checked_at"),
        "proxies": proxies,
    }
    save_pool(pool)
    return {
        "count": len(proxies),
        "pool_file": str(PROXY_POOL_FILE),
        "updated_at": pool["updated_at"],
    }


def _build_proxy_opener(server: str) -> urllib.request.OpenerDirector:
    handlers = [
        urllib.request.ProxyHandler({"http": server, "https": server}),
        urllib.request.HTTPHandler(),
    ]
    return urllib.request.build_opener(*handlers)


def _request_through_proxy(
    opener: urllib.request.OpenerDirector,
    url: str,
    *,
    timeout: float,
    accept: str = "application/json",
    max_bytes: int | None = None,
) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": accept},
    )
    with opener.open(request, timeout=timeout) as response:
        if max_bytes is None:
            return response.read()
        return response.read(max_bytes)


def _check_instagram_reachable(opener: urllib.request.OpenerDirector, timeout: float) -> None:
    try:
        body = _request_through_proxy(
            opener,
            INSTAGRAM_CHECK_URL,
            timeout=timeout,
            accept="text/html",
            max_bytes=4096,
        )
        if len(body) < 32:
            raise RuntimeError("Respons Instagram terlalu pendek.")
    except urllib.error.HTTPError as error:
        if error.code in {200, 301, 302, 403}:
            return
        raise RuntimeError(f"Instagram HTTP {error.code}") from error
    except http.client.IncompleteRead:
        return


def _check_one_proxy(proxy: dict, timeout: float = 10.0) -> dict:
    proxy_url = _proxy_url(proxy["ip"], proxy["port"])
    parsed = parse_proxy_line(proxy_url)
    server = parsed["server"]
    opener = _build_proxy_opener(server)

    result = dict(proxy)
    result["proxy_url"] = proxy_url
    result["checked_at"] = _now_ts()
    try:
        payload = json.loads(
            _request_through_proxy(opener, IPINFO_CHECK_URL, timeout=timeout).decode("utf-8")
        )
        if not payload.get("ip"):
            raise RuntimeError("Respons ipinfo.io tidak valid.")

        _check_instagram_reachable(opener, timeout)

        result["status"] = "valid"
        result["ipinfo"] = {
            "ip": payload.get("ip"),
            "city": payload.get("city"),
            "region": payload.get("region"),
            "country": payload.get("country"),
            "org": payload.get("org"),
            "timezone": payload.get("timezone"),
        }
        result["error"] = None
    except Exception as error:
        result["status"] = "invalid"
        result["ipinfo"] = None
        result["error"] = str(error)
    return result


def check_proxies(
    *,
    limit: int = 80,
    only_unchecked: bool = True,
    max_workers: int = 25,
    timeout: float = 10.0,
) -> dict:
    pool = load_pool()
    proxies = pool.get("proxies") or []
    if not proxies:
        raise FileNotFoundError("Pool proxy kosong. Download dulu dari free-proxy-list.net.")

    targets = [
        item
        for item in proxies
        if (not only_unchecked or item.get("status") == "unchecked")
    ][:limit]

    if not targets:
        return _pool_summary(pool, message="Tidak ada proxy yang perlu dicek.")

    by_id = {item["id"]: item for item in proxies}
    valid_count = 0
    invalid_count = 0

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(_check_one_proxy, target, timeout): target["id"]
            for target in targets
        }
        for future in as_completed(futures):
            checked = future.result()
            by_id[checked["id"]] = checked
            if checked["status"] == "valid":
                valid_count += 1
            else:
                invalid_count += 1

    pool["proxies"] = [by_id[item["id"]] for item in proxies]
    pool["checked_at"] = _now_ts()
    save_pool(pool)

    summary = _pool_summary(pool)
    summary.update(
        {
            "tested": len(targets),
            "valid_new": valid_count,
            "invalid_new": invalid_count,
            "message": f"Dicek {len(targets)} proxy via ipinfo.io.",
        }
    )
    return summary


def _pool_summary(pool: dict, message: str | None = None) -> dict:
    proxies = pool.get("proxies") or []
    valid = [item for item in proxies if item.get("status") == "valid"]
    invalid = [item for item in proxies if item.get("status") == "invalid"]
    unchecked = [item for item in proxies if item.get("status") == "unchecked"]
    assigned = [item for item in proxies if item.get("assigned_to")]

    payload = {
        "source": pool.get("source"),
        "pool_file": str(PROXY_POOL_FILE),
        "updated_at": pool.get("updated_at"),
        "checked_at": pool.get("checked_at"),
        "total": len(proxies),
        "valid_count": len(valid),
        "invalid_count": len(invalid),
        "unchecked_count": len(unchecked),
        "assigned_count": len(assigned),
        "proxies": proxies,
        "accounts": _sorted_session_names(),
    }
    if message:
        payload["message"] = message
    return payload


def get_pool_status() -> dict:
    return _pool_summary(load_pool())


def assign_proxies(assignments: list[dict]) -> dict:
    if not assignments:
        raise ValueError("Tidak ada assignment proxy.")

    pool = load_pool()
    by_id = {item["id"]: item for item in pool.get("proxies") or []}
    account_names = set(_sorted_session_names())
    used_accounts: set[str] = set()
    results: list[dict] = []

    for item in assignments:
        proxy_id = int(item["proxy_id"])
        account = str(item["account"]).strip()
        if account not in account_names:
            raise ValueError(f"Session '{account}' tidak ditemukan.")
        if account in used_accounts:
            raise ValueError(f"Akun '{account}' dipilih lebih dari sekali.")
        used_accounts.add(account)

        proxy = by_id.get(proxy_id)
        if not proxy:
            raise ValueError(f"Proxy id {proxy_id} tidak ditemukan.")
        if proxy.get("status") != "valid":
            raise ValueError(
                f"Proxy #{proxy_id} ({proxy['ip']}:{proxy['port']}) belum valid. Cek dulu."
            )

        proxy_url = proxy["proxy_url"]
        parse_proxy_line(proxy_url)
        proxy_path = PROXIES_DIR / f"{account}.txt"
        PROXIES_DIR.mkdir(parents=True, exist_ok=True)
        proxy_path.write_text(proxy_url + "\n", encoding="utf-8")

        for other in by_id.values():
            if other.get("assigned_to") == account and other["id"] != proxy_id:
                other["assigned_to"] = None

        proxy["assigned_to"] = account
        results.append(
            {
                "proxy_id": proxy_id,
                "account": account,
                "proxy_url": proxy_url,
                "proxy_file": str(proxy_path),
            }
        )

    pool["proxies"] = sorted(by_id.values(), key=lambda item: item["id"])
    save_pool(pool)
    return {"assigned": results, "count": len(results)}
