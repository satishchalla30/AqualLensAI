import base64
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from aqualens import api, history


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = tmp_path / "t.db"
    monkeypatch.setattr(history, "DEFAULT_DB", db)
    for fn in (history.save_entry, history.load_entries, history.initialize, history._connect):
        fn.__defaults__ = fn.__defaults__[:-1] + (db,)
    monkeypatch.setenv("AQUALENS_IMAGE_ROOT", str(tmp_path))
    monkeypatch.delenv("AQUALENS_API_KEY", raising=False)
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "blue").save(buf, "JPEG")
    (tmp_path / "cap.jpg").write_bytes(buf.getvalue())
    return TestClient(api.app), tmp_path, buf.getvalue()


def payload(**kw):
    d = {"turbidity": 3.42, "ph": 7.18, "tds": 215.6, "samples": 1, "source": "simulated", "water_source": "Local Container Water", "timestamp": "2026-12-10T10:15:30+05:30"}
    return {"sensor_data": {**d, **kw}}


def test_path_ingest(client):
    c, root, _ = client
    r = c.post("/api/entries", json=payload(image_path=str(root / "cap.jpg")))
    assert r.status_code == 201
    rows = c.get("/api/entries").json()
    assert rows[0]["body"] == "Local Container Water" and rows[0]["ph"] == 7.18


def test_base64_ingest(client):
    c, _, jpg = client
    assert c.post("/api/entries", json=payload(image_base64=base64.b64encode(jpg).decode())).status_code == 201


def test_rejections(client):
    c, root, _ = client
    assert c.post("/api/entries", json=payload(ph=15, image_path=str(root / "cap.jpg"))).status_code == 422
    empty = payload()
    for k in ("turbidity", "ph", "tds"):
        del empty["sensor_data"][k]
    assert c.post("/api/entries", json=empty).status_code == 422
    assert c.post("/api/entries", json=payload(image_path="/etc/passwd")).status_code == 422


def test_api_key(client, monkeypatch):
    c, root, _ = client
    monkeypatch.setenv("AQUALENS_API_KEY", "k")
    assert c.post("/api/entries", json=payload(image_path=str(root / "cap.jpg"))).status_code == 401
    assert c.post("/api/entries", json=payload(image_path=str(root / "cap.jpg")), headers={"X-API-Key": "k"}).status_code == 201


def test_readings_multipart(client):
    c, _, jpg = client
    import json
    r = c.post("/api/readings", data={"sensor_data": json.dumps(payload(image_path="/nonexistent/x.jpeg")["sensor_data"])}, files={"image": ("x.jpeg", jpg, "image/jpeg")})
    assert r.status_code == 201
    r = c.post("/api/readings", data={"payload": json.dumps(payload())}, files={"image": ("x.jpeg", jpg, "image/jpeg")})
    assert r.status_code == 201


def test_readings_json(client):
    c, root, _ = client
    assert c.post("/api/readings", json=payload(image_path=str(root / "cap.jpg"))).status_code == 201


def test_images_only(client):
    c, root, _ = client
    d = payload(image_path=str(root / "cap.jpg"))
    for k in ("turbidity", "ph", "tds"):
        del d["sensor_data"][k]
    assert c.post("/api/readings", json=d).status_code == 201
    row = c.get("/api/entries").json()[0]
    assert row["ph"] is None and row["turbidity"] is None


def test_png_accepted(client):
    c, _, _ = client
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(buf, "PNG")
    r = c.post("/api/readings", data={"sensor_data": '{"ph": 7}'}, files={"image": ("x.png", buf.getvalue(), "image/png")})
    assert r.status_code == 201
    bad = c.post("/api/readings", data={"sensor_data": '{"ph": 7}'}, files={"image": ("x.jpg", buf.getvalue(), "image/png")})
    assert bad.status_code == 422


def test_sensor_only_entry(client):
    c, _, _ = client
    assert c.post("/api/readings", json=payload()).status_code == 201
    row = c.get("/api/entries").json()[0]
    assert row["image_name"] is None and row["ph"] == 7.18


def test_sensor_only_variants(client):
    import json
    c, _, _ = client
    sd = payload()["sensor_data"]
    assert c.post("/api/readings", json={"sensor_data": {**sd, "image_path": None}}).status_code == 201
    assert c.post("/api/readings", json={"sensor_data": {**sd, "image_path": ""}}).status_code == 201
    assert c.post("/api/readings", data={"sensor_data": json.dumps(sd)}).status_code == 201
    assert c.post("/api/entries/upload", data={"turbidity": "3", "ph": "7"}).status_code == 201
    assert c.post("/api/entries/upload", data={"water_source": "x"}).status_code == 422
