"""Unit tests for secure QR pairing, single-use tokens, expiry, and rate limiting."""

from __future__ import annotations

import pytest

from app.config import Settings
from app.core.pairing import PairingError, PairingManager, generate_qr_data_url


def _settings(**overrides) -> Settings:
    defaults = dict(
        pairing_ttl_seconds=60,
        session_max_age_seconds=600,
        rate_limit_create_per_10min=5,
        rate_limit_pair_fail_per_10min=3,
        max_active_sessions=10,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def test_session_creation_and_single_use_pairing_by_token():
    mgr = PairingManager(_settings())
    sess = mgr.create_session(client_ip="10.0.0.1", now=1000.0)
    assert len(sess.pin) == 6 and sess.pin.isdigit()
    assert len(sess.pairing_token) >= 24
    assert len(sess.host_token) >= 24
    assert sess.verify_host(sess.host_token)
    assert not sess.verify_host("wrong-token")

    claimed = mgr.claim_pairing(
        client_ip="10.0.0.2",
        session_id=sess.session_id,
        pairing_token=sess.pairing_token,
        now=1010.0,
    )
    assert claimed.phone_token is not None
    assert claimed.verify_phone(claimed.phone_token)
    assert not claimed.verify_phone(sess.host_token)

    # Single-use: second claim must fail with 409
    with pytest.raises(PairingError) as exc:
        mgr.claim_pairing(
            client_ip="10.0.0.3",
            session_id=sess.session_id,
            pairing_token=sess.pairing_token,
            now=1012.0,
        )
    assert exc.value.status_code == 409


def test_pairing_expiry():
    mgr = PairingManager(_settings(pairing_ttl_seconds=30))
    sess = mgr.create_session(client_ip="10.0.0.1", now=2000.0)

    with pytest.raises(PairingError) as exc:
        mgr.claim_pairing(
            client_ip="10.0.0.2",
            pin=sess.pin,
            now=2031.0,
        )
    assert exc.value.status_code == 404


def test_wrong_pin_rate_limiting():
    mgr = PairingManager(_settings(rate_limit_pair_fail_per_10min=3))
    mgr.create_session(client_ip="10.0.0.1", now=3000.0)

    for i in range(3):
        with pytest.raises(PairingError) as exc:
            mgr.claim_pairing(client_ip="192.168.1.9", pin="999999", now=3001.0 + i)
        assert exc.value.status_code == 404

    with pytest.raises(PairingError) as exc:
        mgr.claim_pairing(client_ip="192.168.1.9", pin="999999", now=3010.0)
    assert exc.value.status_code == 429


def test_qr_data_url_generation():
    url = generate_qr_data_url("https://192.168.1.50:5173/phone?sid=abc&pt=xyz")
    assert url.startswith("data:image/png;base64,")
    assert len(url) > 200
