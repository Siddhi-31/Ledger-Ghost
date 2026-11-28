from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_sample_endpoint():
    r = client.get("/api/sample")
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["active"] >= 7 and body["forecast"]


def test_sample_csv_download():
    r = client.get("/api/sample.csv")
    assert r.status_code == 200 and r.text.startswith("Date,Description,Amount")


def test_upload_roundtrip():
    csv_bytes = client.get("/api/sample.csv").content
    r = client.post("/api/analyze", files={"file": ("s.csv", csv_bytes, "text/csv")})
    assert r.status_code == 200 and r.json()["subscriptions"]


def test_bad_upload_returns_400_with_message():
    r = client.post("/api/analyze", files={"file": ("x.csv", b"hello,world\n1,2\n", "text/csv")})
    assert r.status_code == 400 and "columns" in r.json()["detail"]


def test_oversize_upload_rejected():
    r = client.post("/api/analyze", files={"file": ("big.csv", b"a" * (5 * 1024 * 1024 + 10), "text/csv")})
    assert r.status_code == 413


def test_frontend_served():
    assert client.get("/").status_code == 200
