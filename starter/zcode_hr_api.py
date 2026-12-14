"""Loopback-only FastAPI preview bridge for clients such as OpenClaw."""
from __future__ import annotations

import json
from fastapi import FastAPI, HTTPException, Request
from zcode_hr import preview

app = FastAPI(title="ZCODE HR Preview", description="Local validation only. For a real Employee write, approve it in the ZCODE desktop app.")


def require_local(request: Request, *, post=False):
    if request.client is None or request.client.host not in {"127.0.0.1", "::1"}:
        raise HTTPException(403, "Loopback clients only.")
    if request.headers.get("host") not in {"127.0.0.1:17321", "localhost:17321", "[::1]:17321"}:
        raise HTTPException(403, "Use the local ZCODE API origin.")
    origin = request.headers.get("origin")
    if origin and origin not in {"http://127.0.0.1:17321", "http://localhost:17321"}:
        raise HTTPException(403, "Cross-origin requests are not accepted.")
    if post and request.headers.get("x-zcode-bridge") != "1":
        raise HTTPException(403, "Send the X-ZCODE-Bridge header.")


@app.get("/health")
async def health(request: Request):
    require_local(request)
    return {"ok": True, "mode": "preview-only", "writes": False}


@app.post("/v1/hr/employee/preview")
async def employee_preview(request: Request):
    require_local(request, post=True)
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, "Use application/json.")
    buf = bytearray()
    async for chunk in request.stream():
        if len(buf) + len(chunk) > 8192:
            raise HTTPException(413, "Employee draft exceeds 8 KB.")
        buf.extend(chunk)
    try:
        return {"mode": "preview-only", "saved": False, **preview(json.loads(buf))}
    except (ValueError, TypeError) as exc:
        raise HTTPException(400, str(exc)) from None


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=17321, access_log=False, proxy_headers=False)
