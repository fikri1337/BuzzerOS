from urllib.parse import urlparse

from src.paths import PROXIES_DIR


def parse_proxy_line(proxy_line: str) -> dict:
    line = proxy_line.strip()
    if not line or line.startswith("#"):
        raise ValueError("Baris proxy kosong.")

    parsed = urlparse(line)
    if not parsed.scheme or not parsed.hostname or not parsed.port:
        raise ValueError(
            f"Format proxy tidak valid: {line}\n"
            "Contoh: http://user:pass@1.2.3.4:8080 atau socks5://1.2.3.4:1080"
        )

    scheme = parsed.scheme.lower()
    # Proxy HTTP CONNECT (free-proxy-list) harus http:// di Playwright, bukan https://
    if scheme == "https":
        scheme = "http"

    proxy: dict = {"server": f"{scheme}://{parsed.hostname}:{parsed.port}"}
    if parsed.username:
        proxy["username"] = parsed.username
    if parsed.password:
        proxy["password"] = parsed.password
    return proxy


def load_proxy_for_account(account_name: str) -> dict | None:
    """
    Baca proxy dari proxies/<nama_akun>.txt
    Satu baris per file. Opsional — tanpa file = tanpa proxy.
    """
    proxy_file = PROXIES_DIR / f"{account_name}.txt"
    if not proxy_file.exists():
        return None

    lines = [
        line.strip()
        for line in proxy_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    if not lines:
        return None

    return parse_proxy_line(lines[0])


def format_proxy_display(proxy: dict | None) -> str:
    if not proxy:
        return "tanpa proxy (IP lokal)"
    server = proxy.get("server", "")
    if proxy.get("username"):
        return f"{server} (auth: {proxy['username']})"
    return server
