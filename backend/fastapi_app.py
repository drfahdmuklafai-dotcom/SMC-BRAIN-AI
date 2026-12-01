"""
Production FastAPI ASGI Entrypoint for Windows VPS / Docker Uvicorn deployment.
Delegates all routing & logic to the tested SMCBrainApplication core.
"""

from __future__ import annotations

import os
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse

from backend.core import SMCBrainApplication

core_app = SMCBrainApplication()

app = FastAPI(
    title="SMC BRAIN AI API",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

allowed_origins = [
    o.strip()
    for o in os.environ.get("SMC_ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-MT5-Secret"],
)


@app.api_route("/api/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def proxy_to_core(request: Request, full_path: str) -> Response:
    raw_body = await request.body()
    headers = {k: v for k, v in request.headers.items()}
    query = dict(request.query_params)
    client_ip = request.client.host if request.client else "127.0.0.1"
    status, payload = core_app.handle_request(
        method=request.method,
        path=f"/api/{full_path}",
        headers=headers,
        raw_body=raw_body,
        query=query,
        client_ip=client_ip,
    )
    if isinstance(payload, str):
        return PlainTextResponse(content=payload, status_code=status)
    return JSONResponse(content=payload, status_code=status)
