"""Ingestion API: uvicorn aqualens.api:app --port 8000"""
from __future__ import annotations

import base64
import binascii
import json
import os
import secrets
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field, ValidationError

from .history import load_entries, save_entry
from .validation import validate_image_bytes

app = FastAPI(title="AquaLens AI ingestion API")


class SensorData(BaseModel):
    turbidity: float | None = Field(default=None, ge=0, le=100_000)
    ph: float | None = Field(default=None, ge=0, le=14)
    tds: float | None = Field(default=None, ge=0, le=1_000_000)
    samples: int | None = Field(default=None, ge=1)
    source: str | None = None
    water_source: str = Field(default="Container Sample", min_length=1, max_length=200)
    timestamp: datetime = Field(default_factory=lambda: datetime.now().astimezone())
    image_path: str | None = None
    image_base64: str | None = None
    image_name: str | None = None


class EntryRequest(BaseModel):
    sensor_data: SensorData


def require_key(x_api_key: str | None = Header(default=None)) -> None:
    expected = os.getenv("AQUALENS_API_KEY")
    if expected and not secrets.compare_digest(x_api_key or "", expected):
        raise HTTPException(401, "Invalid or missing API key")


def read_image(path: str) -> tuple[str, bytes]:
    root = os.getenv("AQUALENS_IMAGE_ROOT")
    if not root:
        raise HTTPException(422, "image_path is not accepted: AQUALENS_IMAGE_ROOT is not configured; send image_base64 or use /api/entries/upload")
    resolved, root_path = Path(path).expanduser().resolve(), Path(root).expanduser().resolve()
    if not resolved.is_relative_to(root_path):
        raise HTTPException(422, "image_path is outside the allowed image root")
    if not resolved.is_file():
        raise HTTPException(422, f"image_path not found: {resolved.name}")
    return resolved.name, resolved.read_bytes()


def store(data: SensorData, name: str | None, content: bytes | None) -> dict:
    if content is not None:
        try:
            validate_image_bytes(name, content)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    entry_id = save_entry(data.water_source, None, data.timestamp, data.turbidity, data.ph, data.tds, content, name, samples=data.samples, source=data.source)
    return {"id": entry_id, "status": "stored"}


@app.post("/api/readings", status_code=201, dependencies=[Depends(require_key)])
@app.post("/api/entries", status_code=201, dependencies=[Depends(require_key)], include_in_schema=False)
async def create_reading(request: Request) -> dict:
    """JSON body {"sensor_data": {...}}, or multipart with `sensor_data` (JSON string, or `payload` wrapping it) plus an `image` file."""
    upload = None
    try:
        if request.headers.get("content-type", "").startswith(("multipart/", "application/x-www-form-urlencoded")):
            form = await request.form()
            raw = form.get("sensor_data") or form.get("payload")
            if raw is None:
                raise ValueError("multipart body needs a 'sensor_data' (or 'payload') field")
            body = json.loads(raw)
            body = body if "sensor_data" in body else {"sensor_data": body}
            upload = form.get("image")
        else:
            body = await request.json()
        d = EntryRequest.model_validate(body).sensor_data
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, str(exc)) from exc
    if upload is not None and hasattr(upload, "read"):
        name, content = upload.filename or "capture.jpg", await upload.read()
    elif d.image_base64:
        try:
            name, content = d.image_name or "capture.jpg", base64.b64decode(d.image_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(422, "image_base64 is not valid base64") from exc
    elif d.image_path:
        name, content = read_image(d.image_path)
    elif any(v is not None for v in (d.turbidity, d.ph, d.tds)):
        name, content = None, None
    else:
        raise HTTPException(422, "Provide an image (file, image_base64 or image_path) and/or sensor readings")
    return store(d, name, content)


@app.post("/api/entries/upload", status_code=201, dependencies=[Depends(require_key)])
async def upload_entry(turbidity: float | None = Form(default=None, ge=0), ph: float | None = Form(default=None, ge=0, le=14), tds: float | None = Form(default=None, ge=0), water_source: str = Form(default="Container Sample", min_length=1),
                       timestamp: datetime | None = Form(default=None), samples: int | None = Form(default=None, ge=1), source: str | None = Form(default=None),
                       image: UploadFile | None = File(default=None)) -> dict:
    data = SensorData(turbidity=turbidity, ph=ph, tds=tds, samples=samples, source=source, water_source=water_source, **({"timestamp": timestamp} if timestamp else {}))
    if image is not None and image.filename:
        return store(data, image.filename, await image.read())
    if all(v is None for v in (turbidity, ph, tds)):
        raise HTTPException(422, "Provide an image and/or sensor readings")
    return store(data, None, None)


@app.get("/api/entries", dependencies=[Depends(require_key)])
def list_entries() -> list[dict]:
    return [{k: v for k, v in e.items() if k != "image"} for e in load_entries()]


def start_background_server() -> bool:
    import socket
    import threading

    import uvicorn

    host, port = os.getenv("AQUALENS_API_HOST", "0.0.0.0"), int(os.getenv("AQUALENS_API_PORT", "8000"))
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            return False
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="info"))
    server.install_signal_handlers = lambda: None
    threading.Thread(target=server.run, name="aqualens-api", daemon=True).start()
    return True
