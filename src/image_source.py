import re
from pathlib import Path

from src.paths import IMAGE_EXTENSIONS, IMAGE_SOURCE_DIR

IMAGE_STEM_PATTERN = re.compile(r"^images(\d+)$", re.IGNORECASE)
MANAGED_IMAGE_PATTERN = re.compile(
    r"^images\d+\.(?:jpg|jpeg|png|webp|gif)$",
    re.IGNORECASE,
)
RENUMBER_TEMP_PREFIX = "__renum__"


def _ensure_image_dir() -> None:
    IMAGE_SOURCE_DIR.mkdir(parents=True, exist_ok=True)


def _is_image_file(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS


def parse_image_number(name: str) -> int | None:
    stem = Path(name).stem
    match = IMAGE_STEM_PATTERN.fullmatch(stem)
    return int(match.group(1)) if match else None


def list_existing_image_numbers() -> list[int]:
    _ensure_image_dir()
    numbers: list[int] = []
    for path in IMAGE_SOURCE_DIR.iterdir():
        if not _is_image_file(path):
            continue
        number = parse_image_number(path.name)
        if number is not None:
            numbers.append(number)
    return sorted(set(numbers))


def suggest_next_image_name(extension: str = ".jpg") -> str:
    ext = extension.lower() if extension.startswith(".") else f".{extension.lower()}"
    if ext not in IMAGE_EXTENSIONS:
        raise ValueError(
            f"Format '{ext}' tidak didukung. Gunakan: {', '.join(sorted(IMAGE_EXTENSIONS))}"
        )
    numbers = list_existing_image_numbers()
    return f"images{max(numbers, default=0) + 1}{ext}"


def list_image_files(*, require_non_empty: bool = False) -> list[Path]:
    _ensure_image_dir()
    images = [path for path in IMAGE_SOURCE_DIR.iterdir() if _is_image_file(path)]
    images.sort(
        key=lambda path: (
            parse_image_number(path.name) is None,
            parse_image_number(path.name) or 0,
            path.name.lower(),
        )
    )
    if require_non_empty and not images:
        raise FileNotFoundError(
            f"Tidak ada gambar di '{IMAGE_SOURCE_DIR}'. "
            f"Format didukung: {', '.join(sorted(IMAGE_EXTENSIONS))}"
        )
    return images


def validate_managed_image_name(name: str) -> str:
    name = Path(name).name
    if not MANAGED_IMAGE_PATTERN.fullmatch(name):
        raise ValueError("Nama gambar tidak valid.")
    return name


def _rename_image_file(old_name: str, new_name: str) -> None:
    old_path = IMAGE_SOURCE_DIR / old_name
    new_path = IMAGE_SOURCE_DIR / new_name
    if old_path.exists():
        if new_path.exists():
            raise ValueError(
                f"Tidak bisa rename '{old_name}' ke '{new_name}' — file tujuan sudah ada."
            )
        old_path.rename(new_path)


def compact_image_numbers() -> list[dict[str, str]]:
    numbers = sorted(list_existing_image_numbers())
    if not numbers:
        return []

    mappings: list[tuple[str, str]] = []
    for new_index, old_number in enumerate(numbers, start=1):
        if old_number != new_index:
            old_paths = [
                path
                for path in IMAGE_SOURCE_DIR.iterdir()
                if _is_image_file(path) and parse_image_number(path.name) == old_number
            ]
            for old_path in old_paths:
                new_name = f"images{new_index}{old_path.suffix.lower()}"
                mappings.append((old_path.name, new_name))

    if not mappings:
        return []

    renames: list[dict[str, str]] = []

    for old_name, _new_name in mappings:
        temp_name = f"{RENUMBER_TEMP_PREFIX}{old_name}"
        _rename_image_file(old_name, temp_name)

    for old_name, new_name in mappings:
        temp_name = f"{RENUMBER_TEMP_PREFIX}{old_name}"
        _rename_image_file(temp_name, new_name)
        renames.append({"from": old_name, "to": new_name})

    return renames


def save_uploaded_image(content: bytes, original_filename: str) -> dict:
    if not content:
        raise ValueError("File gambar kosong.")

    suffix = Path(original_filename).suffix.lower()
    if suffix not in IMAGE_EXTENSIONS:
        raise ValueError(
            f"Format '{suffix or '(tanpa ekstensi)'}' tidak didukung. "
            f"Gunakan: {', '.join(sorted(IMAGE_EXTENSIONS))}"
        )

    _ensure_image_dir()
    target_name = suggest_next_image_name(suffix)
    target_path = IMAGE_SOURCE_DIR / target_name
    target_path.write_bytes(content)

    return {
        "name": target_name,
        "url": f"/image-source/{target_name}",
        "size_bytes": len(content),
    }


def delete_image_file(name: str) -> dict:
    name = validate_managed_image_name(name)
    path = IMAGE_SOURCE_DIR / name
    if not path.exists():
        raise ValueError(f"Gambar '{name}' tidak ditemukan.")

    path.unlink()
    renumbered = compact_image_numbers()
    return {"deleted": name, "renumbered": renumbered}


def build_images_payload() -> dict:
    images = list_image_files(require_non_empty=False)
    numbers = list_existing_image_numbers()
    suggested = suggest_next_image_name(
        images[0].suffix if images else ".jpg"
    )

    payload = {
        "images": [
            {
                "name": image.name,
                "url": f"/image-source/{image.name}",
                "number": parse_image_number(image.name),
                "managed": parse_image_number(image.name) is not None,
            }
            for image in images
        ],
        "folder": str(IMAGE_SOURCE_DIR),
        "count": len(images),
        "existing_numbers": numbers,
        "suggested_name": suggested,
        "next_number": max(numbers, default=0) + 1,
    }
    if not images:
        payload["error"] = (
            f"Belum ada gambar di '{IMAGE_SOURCE_DIR}'. "
            f"Upload akan disimpan sebagai {suggested}."
        )
    return payload
