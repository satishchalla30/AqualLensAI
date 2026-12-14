from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .schemas import SensorInput

MAX_IMAGES = 5
MAX_IMAGE_BYTES = 8 * 1024 * 1024
IMAGE_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}


def parse_sensor_json(raw: str) -> SensorInput:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Sensor file is not valid JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError("Sensor JSON must contain an object")
    try:
        return SensorInput.model_validate(data)
    except Exception as exc:
        raise ValueError(f"Sensor values are invalid: {exc}") from exc


def validate_image_bytes(name: str, content: bytes) -> None:
    expected = IMAGE_FORMATS.get(Path(name).suffix.lower())
    if expected is None:
        raise ValueError(f"{name}: only JPG/JPEG/PNG images are supported")
    if not content:
        raise ValueError(f"{name}: file is empty")
    if len(content) > MAX_IMAGE_BYTES:
        raise ValueError(f"{name}: exceeds the {MAX_IMAGE_BYTES // (1024 * 1024)} MB image limit")
    try:
        with Image.open(__import__("io").BytesIO(content)) as image:
            if image.format != expected:
                raise ValueError(f"{name}: file contents are not a {expected} image")
            image.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError(f"{name}: image cannot be read") from exc


def validate_images(images: list[tuple[str, bytes]]) -> None:
    if not images:
        raise ValueError("Upload at least one JPG or PNG image")
    if len(images) > MAX_IMAGES:
        raise ValueError(f"Upload no more than {MAX_IMAGES} images")
    for name, content in images:
        validate_image_bytes(name, content)
