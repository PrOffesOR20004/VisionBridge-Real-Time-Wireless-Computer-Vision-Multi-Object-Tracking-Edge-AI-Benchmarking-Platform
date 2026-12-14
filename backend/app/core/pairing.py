"""Cryptographically secure QR device pairing, session lifecycle, and rate limiting."""

from __future__ import annotations

import base64
import io
import secrets
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import qrcode

from app.config import Settings


class PairingError(Exception):
    """Raised on pairing or authorization failures with an HTTP status code."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class SlidingWindowRateLimiter:
    """In-memory per-key sliding window rate limiter."""

    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}

    def _prune(self, key: str, now: float) -> deque[float]:
        bucket = self._hits.setdefault(key, deque())
        cutoff = now - self.window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        return bucket

    def is_limited(self, key: str, now: float | None = None) -> bool:
        ts = now if now is not None else time.time()
        return len(self._prune(key, ts)) >= self.limit

    def record(self, key: str, now: float | None = None) -> int:
        ts = now if now is not None else time.time()
        bucket = self._prune(key, ts)
        bucket.append(ts)
        return len(bucket)

    def check_and_record(self, key: str, now: float | None = None) -> bool:
        """Returns True if allowed, False if rate-limited."""
        ts = now if now is not None else time.time()
        bucket = self._prune(key, ts)
        if len(bucket) >= self.limit:
            return False
        bucket.append(ts)
        return True


@dataclass
class PairingSession:
    session_id: str
    pin: str
    pairing_token: str
    host_token: str
    created_at: float
    expires_at: float
    max_age_at: float
    phone_token: str | None = None
    pairing_claimed: bool = False
    phone_connected: bool = False
    host_connected: bool = False
    camera_info: dict[str, Any] = field(default_factory=dict)

    def is_expired(self, now: float | None = None) -> bool:
        ts = now if now is not None else time.time()
        if ts >= self.max_age_at:
            return True
        if not self.pairing_claimed and ts >= self.expires_at:
            return True
        return False

    def verify_host(self, token: str) -> bool:
        return bool(token) and secrets.compare_digest(self.host_token, token)

    def verify_phone(self, token: str) -> bool:
        return (
            bool(token)
            and self.phone_token is not None
            and secrets.compare_digest(self.phone_token, token)
        )


def generate_qr_data_url(content: str) -> str:
    """Generate a high-contrast PNG QR code encoded as a data:image/png;base64 URL."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(content)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


class PairingManager:
    """Manages secure session creation, single-use QR/PIN pairing, and expiry cleanup."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._sessions: dict[str, PairingSession] = {}
        self._pin_index: dict[str, str] = {}
        self._create_limiter = SlidingWindowRateLimiter(
            limit=settings.rate_limit_create_per_10min,
            window_seconds=600.0,
        )
        self._pair_fail_limiter = SlidingWindowRateLimiter(
            limit=settings.rate_limit_pair_fail_per_10min,
            window_seconds=600.0,
        )

    def _generate_unique_pin(self) -> str:
        for _ in range(64):
            pin = f"{secrets.randbelow(1_000_000):06d}"
            if pin not in self._pin_index:
                return pin
        raise PairingError("Unable to allocate unique pairing PIN", status_code=503)

    def cleanup_expired(self, now: float | None = None) -> int:
        ts = now if now is not None else time.time()
        expired_ids = [sid for sid, sess in self._sessions.items() if sess.is_expired(ts)]
        for sid in expired_ids:
            self.remove_session(sid)
        return len(expired_ids)

    def create_session(self, client_ip: str, now: float | None = None) -> PairingSession:
        ts = now if now is not None else time.time()
        self.cleanup_expired(ts)

        if not self._create_limiter.check_and_record(client_ip, ts):
            raise PairingError("Too many sessions created; please wait before retrying.", 429)

        if len(self._sessions) >= self._settings.max_active_sessions:
            raise PairingError("Maximum active session capacity reached.", 503)

        session_id = secrets.token_urlsafe(12)
        pin = self._generate_unique_pin()
        pairing_token = secrets.token_urlsafe(24)
        host_token = secrets.token_urlsafe(24)

        session = PairingSession(
            session_id=session_id,
            pin=pin,
            pairing_token=pairing_token,
            host_token=host_token,
            created_at=ts,
            expires_at=ts + self._settings.pairing_ttl_seconds,
            max_age_at=ts + self._settings.session_max_age_seconds,
        )
        self._sessions[session_id] = session
        self._pin_index[pin] = session_id
        return session

    def get_session(self, session_id: str, now: float | None = None) -> PairingSession | None:
        sess = self._sessions.get(session_id)
        if sess is None:
            return None
        if sess.is_expired(now):
            self.remove_session(session_id)
            return None
        return sess

    def get_session_by_pin(self, pin: str, now: float | None = None) -> PairingSession | None:
        sid = self._pin_index.get(pin)
        if not sid:
            return None
        return self.get_session(sid, now=now)

    def claim_pairing(
        self,
        *,
        client_ip: str,
        session_id: str | None = None,
        pin: str | None = None,
        pairing_token: str | None = None,
        now: float | None = None,
    ) -> PairingSession:
        """Validate a single-use pairing token or 6-digit PIN and issue a phone session token."""
        ts = now if now is not None else time.time()
        self.cleanup_expired(ts)

        if self._pair_fail_limiter.is_limited(client_ip, ts):
            raise PairingError("Too many failed pairing attempts; try again later.", 429)

        session: PairingSession | None = None
        if session_id:
            session = self.get_session(session_id, now=ts)
        elif pin:
            session = self.get_session_by_pin(pin.strip(), now=ts)

        if session is None:
            self._pair_fail_limiter.record(client_ip, ts)
            raise PairingError("Invalid or expired pairing code.", 404)

        if session.pairing_claimed:
            raise PairingError("This pairing code has already been claimed by another device.", 409)

        # Verify either the cryptographic pairing token OR the 6-digit PIN
        valid = False
        if pairing_token and secrets.compare_digest(session.pairing_token, pairing_token):
            valid = True
        elif pin and secrets.compare_digest(session.pin, pin.strip()):
            valid = True

        if not valid:
            self._pair_fail_limiter.record(client_ip, ts)
            raise PairingError("Invalid pairing credentials.", 401)

        session.pairing_claimed = True
        session.phone_token = secrets.token_urlsafe(24)
        # Single-use: invalidate PIN lookup once claimed
        self._pin_index.pop(session.pin, None)
        return session

    def remove_session(self, session_id: str) -> None:
        sess = self._sessions.pop(session_id, None)
        if sess is not None:
            self._pin_index.pop(sess.pin, None)

    def active_session_count(self) -> int:
        self.cleanup_expired()
        return len(self._sessions)
