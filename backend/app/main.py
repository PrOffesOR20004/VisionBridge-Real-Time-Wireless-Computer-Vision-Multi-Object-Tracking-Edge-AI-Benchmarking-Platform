"""VisionBridge FastAPI application entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import analytics, benchmark, health, pairing, stream
from app.config import Settings, get_settings
from app.core.detector import ObjectDetector
from app.core.pairing import PairingManager
from app.core.signaling import SignalingManager
from app.state import AppState


def create_app(settings: Settings | None = None, load_model_on_startup: bool = True) -> FastAPI:
    cfg = settings or get_settings()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        detector = ObjectDetector(
            model_name=cfg.model_name,
            model_dir=cfg.model_dir,
            backend=cfg.inference_backend,
            device=cfg.device,
            input_resolution=cfg.input_resolution,
        )
        if load_model_on_startup:
            detector.load()

        app.state.vb = AppState(
            settings=cfg,
            detector=detector,
            pairing=PairingManager(cfg),
            signaling=SignalingManager(),
        )
        try:
            yield
        finally:
            await app.state.vb.shutdown()

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="Real-Time Wireless Computer Vision, Multi-Object Tracking & Edge AI Benchmarking Platform",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Session-Token"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(self), microphone=(), geolocation=()"
        )
        return response

    app.include_router(health.router)
    app.include_router(pairing.router)
    app.include_router(stream.router)
    app.include_router(analytics.router)
    app.include_router(benchmark.router)

    # Serve built React frontend in production / Docker when present
    frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    if frontend_dist.exists() and (frontend_dist / "index.html").exists():
        assets_dir = frontend_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        async def serve_spa(full_path: str):
            if full_path.startswith(("api/", "ws/")):
                return {"detail": "Not found"}
            candidate = frontend_dist / full_path
            if full_path and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(frontend_dist / "index.html"))

    return app


app = create_app()
