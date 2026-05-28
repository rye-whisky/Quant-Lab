"""Quant Lab FastAPI application."""
from __future__ import annotations

import os
from pathlib import Path
from threading import Thread

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from server.routers import factors, strategies, backtest, reports, data
from server.services import data_service

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIST = ROOT_DIR / "web" / "dist"

app = FastAPI(
    title="AH Quant Lab",
    description="A-share multi-factor quant research platform",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_prefix = "/api/v1"
app.include_router(factors.router, prefix=api_prefix)
app.include_router(strategies.router, prefix=api_prefix)
app.include_router(backtest.router, prefix=api_prefix)
app.include_router(reports.router, prefix=api_prefix)
app.include_router(data.router, prefix=api_prefix)


@app.on_event("startup")
def warm_local_stock_master() -> None:
    Thread(target=data_service.warm_stock_master, daemon=True).start()


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "version": "0.2.0"}


# Serve React SPA (must be last)
if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(WEB_DIST / "assets")), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        file_path = WEB_DIST / full_path
        if full_path and file_path.exists() and file_path.is_file():
            return FileResponse(str(file_path))
        return FileResponse(str(WEB_DIST / "index.html"))
