"""Secure QR device pairing, session creation, and ICE server endpoints."""

from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Header, HTTPException, Request

from app.core.pairing import PairingError, generate_qr_data_url
from app.models.schemas import PairRequest, PairResponse, SessionCreateResponse
from app.state import AppState

router = APIRouter(prefix="/api", tags=["pairing"])


def _client_ip(request: Request, trust_proxy: bool) -> str:
    if trust_proxy:
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _base_url(request: Request, public_url: str) -> str:
    if public_url:
        return public_url
    origin = request.headers.get("origin", "").strip().rstrip("/")
    if origin.startswith(("http://", "https://")):
        return origin
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", "localhost:8000"))
    return f"{scheme}://{host}"


@router.get("/ice-servers")
async def get_ice_servers(request: Request) -> dict:
    state: AppState = request.app.state.vb
    return {"ice_servers": state.settings.build_ice_servers()}


@router.post("/sessions", response_model=SessionCreateResponse)
async def create_session(request: Request) -> SessionCreateResponse:
    state: AppState = request.app.state.vb
    ip = _client_ip(request, state.settings.trust_proxy)
    try:
        sess = state.pairing.create_session(client_ip=ip)
    except PairingError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    # Initialize the per-session AI pipeline immediately
    state.get_or_create_pipeline(sess.session_id)

    base = _base_url(request, state.settings.public_url)
    query = urlencode({"sid": sess.session_id, "pt": sess.pairing_token})
    phone_url = f"{base}/phone?{query}"
    qr_data_url = generate_qr_data_url(phone_url)

    return SessionCreateResponse(
        session_id=sess.session_id,
        pin=sess.pin,
        pairing_token=sess.pairing_token,
        host_token=sess.host_token,
        expires_at=sess.expires_at,
        phone_url=phone_url,
        qr_data_url=qr_data_url,
        ice_servers=state.settings.build_ice_servers(),
    )


@router.post("/sessions/pair", response_model=PairResponse)
async def pair_by_pin(body: PairRequest, request: Request) -> PairResponse:
    state: AppState = request.app.state.vb
    ip = _client_ip(request, state.settings.trust_proxy)
    if not body.pin:
        raise HTTPException(status_code=400, detail="A 6-digit pairing PIN is required.")
    try:
        sess = state.pairing.claim_pairing(client_ip=ip, pin=body.pin)
    except PairingError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return PairResponse(
        session_id=sess.session_id,
        phone_token=sess.phone_token or "",
        ice_servers=state.settings.build_ice_servers(),
        expires_at=sess.max_age_at,
    )


@router.post("/sessions/{session_id}/pair", response_model=PairResponse)
async def pair_session(session_id: str, body: PairRequest, request: Request) -> PairResponse:
    state: AppState = request.app.state.vb
    ip = _client_ip(request, state.settings.trust_proxy)
    try:
        sess = state.pairing.claim_pairing(
            client_ip=ip,
            session_id=session_id,
            pin=body.pin,
            pairing_token=body.pairing_token,
        )
    except PairingError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return PairResponse(
        session_id=sess.session_id,
        phone_token=sess.phone_token or "",
        ice_servers=state.settings.build_ice_servers(),
        expires_at=sess.max_age_at,
    )


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    request: Request,
    x_session_token: str = Header(default="", alias="X-Session-Token"),
) -> dict:
    state: AppState = request.app.state.vb
    sess = state.pairing.get_session(session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if not sess.verify_host(x_session_token):
        raise HTTPException(status_code=401, detail="Invalid host session token")

    await state.signaling.close_session(session_id)
    await state.close_pipeline(session_id)
    state.pairing.remove_session(session_id)
    return {"status": "closed", "session_id": session_id}
