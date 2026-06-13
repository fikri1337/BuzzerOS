import json
from pathlib import Path


def _map_same_site(value: str | None) -> str:
    mapping = {
        "unspecified": "None",
        "no_restriction": "None",
        "none": "None",
        "lax": "Lax",
        "strict": "Strict",
    }
    if value is None:
        return "None"
    normalized = str(value).strip().lower()
    if not normalized:
        return "None"
    return mapping.get(normalized, "None")


def parse_edit_this_cookie(raw_cookies: list[dict]) -> list[dict]:
    playwright_cookies = []
    for item in raw_cookies:
        cookie: dict = {
            "name": item["name"],
            "value": item["value"],
            "domain": item["domain"],
            "path": item.get("path", "/"),
        }
        if "expirationDate" in item and not item.get("session", False):
            cookie["expires"] = int(item["expirationDate"])
        if item.get("httpOnly"):
            cookie["httpOnly"] = True
        if item.get("secure"):
            cookie["secure"] = True
        cookie["sameSite"] = _map_same_site(item.get("sameSite"))
        playwright_cookies.append(cookie)
    return playwright_cookies


def load_cookies_from_file(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        raw = json.load(handle)
    if not isinstance(raw, list):
        raise ValueError(f"Format cookie tidak valid di {path.name}: harus array JSON")
    return parse_edit_this_cookie(raw)


def get_user_id_from_cookies(cookies: list[dict]) -> str | None:
    for cookie in cookies:
        if cookie["name"] == "ds_user_id":
            return cookie["value"]
    return None
