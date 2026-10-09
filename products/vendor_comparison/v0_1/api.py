import json
from fastapi import FastAPI, HTTPException, Request
from extractor import compare
from cli import MAX_INPUT_BYTES, validate_payload

app = FastAPI(title="Vendor Comparison v0.1", version="0.1.0")

@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}

@app.post("/compare")
async def compare_content(request: Request):
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        raise HTTPException(status_code=415, detail="Expected application/json")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_INPUT_BYTES:
            raise HTTPException(status_code=413, detail="JSON input exceeds byte limit")
        raw.extend(chunk)
    try:
        payload = json.loads(raw)
        return compare(validate_payload(payload))
    except (ValueError, TypeError, RecursionError):
        raise HTTPException(status_code=422, detail="Invalid JSON or vendor input; check schema and content limits") from None
