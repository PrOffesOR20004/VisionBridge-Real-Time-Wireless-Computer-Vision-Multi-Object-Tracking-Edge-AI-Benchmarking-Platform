"""Application configuration loaded from environment variables."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """VisionBridge runtime configuration."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server
    app_name: str = "VisionBridge"
    app_version: str = "2.0.0"
    host: str = "0.0.0.0"
    port: int = 8000
    public_url: str = ""
    cors_origins: str = "http://localhost:5173,https://localhost:5173,http://localhost:8000,https://localhost:8000"
    trust_proxy: bool = False
    log_level: str = "INFO"

    # Optional HTTPS for local iPhone Safari camera access
    ssl_key: str = ""
    ssl_cert: str = ""

    # WebRTC ICE / STUN / TURN
    stun_urls: str = "stun:stun.l.google.com:19302,stun:stun1.l.google.com:19302"
    turn_urls: str = ""
    turn_username: str = ""
    turn_credential: str = ""
    turn_secret: str = ""
    ice_servers_json: str = ""

    # AI Model & Inference
    model_name: str = "yolo11n.pt"
    model_dir: str = str(Path(__file__).resolve().parent.parent / "models")
    inference_backend: str = Field(default="pytorch", pattern="^(pytorch|onnx)$")
    device: str = Field(default="auto", pattern="^(auto|cuda|cpu)$")
    input_resolution: int = Field(default=640, ge=160, le=1280)
    detection_confidence: float = Field(default=0.35, ge=0.05, le=0.95)
    tracking_threshold: float = Field(default=0.25, ge=0.05, le=0.95)
    max_lost_seconds: float = Field(default=3.0, ge=0.5, le=30.0)
    min_detection_area: int = Field(default=400, ge=0, le=500000)
    target_inference_fps: float = Field(default=20.0, ge=1.0, le=60.0)
    frame_skip: int = Field(default=0, ge=0, le=10)

    # Pairing & Security
    pairing_ttl_seconds: int = Field(default=600, ge=30, le=3600)
    session_max_age_seconds: int = Field(default=14400, ge=300, le=86400)
    max_active_sessions: int = Field(default=50, ge=1, le=500)
    rate_limit_create_per_10min: int = Field(default=30, ge=1, le=500)
    rate_limit_pair_fail_per_10min: int = Field(default=10, ge=1, le=100)
    max_frame_bytes: int = Field(default=512_000, ge=32_768, le=5_000_000)

    # Benchmarks & Artifacts
    benchmark_output_dir: str = str(Path(__file__).resolve().parent.parent / "benchmarks" / "results")

    @field_validator("public_url")
    @classmethod
    def strip_trailing_slash(cls, v: str) -> str:
        return v.strip().rstrip("/")

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        if self.public_url and self.public_url not in origins:
            origins.append(self.public_url)
        return origins

    def ensure_dirs(self) -> None:
        os.makedirs(self.model_dir, exist_ok=True)
        os.makedirs(self.benchmark_output_dir, exist_ok=True)

    def build_ice_servers(self) -> list[dict[str, Any]]:
        """Build RTCIceServer configuration supporting STUN, static TURN, or coturn HMAC secret."""
        import base64
        import hashlib
        import hmac
        import time

        if self.ice_servers_json:
            try:
                parsed = json.loads(self.ice_servers_json)
                if isinstance(parsed, list):
                    return parsed
            except json.JSONDecodeError:
                pass

        stun_list = [u.strip() for u in self.stun_urls.split(",") if u.strip()]
        servers: list[dict[str, Any]] = []
        if stun_list:
            servers.append({"urls": stun_list})

        turn_list = [u.strip() for u in self.turn_urls.split(",") if u.strip()]
        if turn_list:
            if self.turn_secret:
                expiry = int(time.time()) + 6 * 3600
                username = f"{expiry}:visionbridge"
                digest = hmac.new(
                    self.turn_secret.encode("utf-8"),
                    username.encode("utf-8"),
                    hashlib.sha1,
                ).digest()
                credential = base64.b64encode(digest).decode("ascii")
                servers.append(
                    {"urls": turn_list, "username": username, "credential": credential}
                )
            elif self.turn_username and self.turn_credential:
                servers.append(
                    {
                        "urls": turn_list,
                        "username": self.turn_username,
                        "credential": self.turn_credential,
                    }
                )
        return servers


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
