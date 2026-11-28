"""FastAPI app: three endpoints plus the static frontend. Stateless by design."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .detector import analyze
from .parser import ParseError, parse_csv
from .sample_data import sample_csv

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="Ledger Ghost", version="1.0.0")


def _run(text: str) -> dict:
    try:
        txns, warnings = parse_csv(text)
    except ParseError as e:
        raise HTTPException(status_code=400, detail=str(e))
    result = analyze(txns)
    result["warnings"] = warnings
    return result


@app.post("/api/analyze")
async def analyze_upload(file: UploadFile = File(...)) -> dict:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than 5 MB.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return _run(text)


@app.get("/api/sample")
def sample() -> dict:
    return _run(sample_csv())


@app.get("/api/sample.csv", response_class=PlainTextResponse)
def sample_download() -> PlainTextResponse:
    return PlainTextResponse(sample_csv(), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="ledger-ghost-sample.csv"'})


app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
