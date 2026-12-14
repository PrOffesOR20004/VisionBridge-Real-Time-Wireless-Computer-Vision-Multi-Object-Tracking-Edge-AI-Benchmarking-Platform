"""Centralized application state shared across API routers."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.config import Settings
from app.core.detector import ObjectDetector
from app.core.pairing import PairingManager
from app.core.pipeline import VisionPipeline
from app.core.signaling import SignalingManager


@dataclass
class AppState:
    settings: Settings
    detector: ObjectDetector
    pairing: PairingManager
    signaling: SignalingManager
    pipelines: dict[str, VisionPipeline] = field(default_factory=dict)

    def get_or_create_pipeline(self, session_id: str) -> VisionPipeline:
        pipe = self.pipelines.get(session_id)
        if pipe is None:
            pipe = VisionPipeline(
                session_id=session_id,
                detector=self.detector,
                settings=self.settings,
            )
            pipe.start_worker()
            self.pipelines[session_id] = pipe
        return pipe

    async def close_pipeline(self, session_id: str) -> None:
        pipe = self.pipelines.pop(session_id, None)
        if pipe is not None:
            await pipe.stop_worker()

    async def shutdown(self) -> None:
        for sid in list(self.pipelines.keys()):
            await self.close_pipeline(sid)
            await self.signaling.close_session(sid)
