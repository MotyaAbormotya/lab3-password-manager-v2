"""Размер окна сохраняется отдельно от парольного хранилища."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

DEFAULT_SIZE = (900, 560)
MIN_SIZE = (680, 420)


class SizeError(ValueError):
    pass


def validate_size(width: int, height: int, ceiling: tuple[int, int]) -> tuple[int, int]:
    max_width, max_height = (max(low, high) for low, high in zip(MIN_SIZE, ceiling))
    if (type(width) is not int or type(height) is not int
            or not MIN_SIZE[0] <= width <= max_width
            or not MIN_SIZE[1] <= height <= max_height):
        raise SizeError(f"Допустимый размер от {MIN_SIZE[0]} × {MIN_SIZE[1]} "
                        f"до {max_width} × {max_height} пикселей.")
    return width, height


def load_size(path: Path) -> tuple[int, int]:
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return DEFAULT_SIZE
    if (not isinstance(settings, dict) or type(settings.get("width")) is not int
            or type(settings.get("height")) is not int):
        raise SizeError("Не удалось прочитать сохранённый размер.")
    return settings["width"], settings["height"]


def save_size(path: Path, width: int, height: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            json.dump({"width": width, "height": height}, file)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
