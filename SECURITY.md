# VisionBridge Security Specification

## 1. Pairing & Session Authentication

- **Cryptographically Secure Identifiers**: Session IDs (`secrets.token_urlsafe(12)`), single-use pairing tokens (`secrets.token_urlsafe(24)`), host tokens, and phone tokens (`secrets.token_urlsafe(24)`) are generated using Python's CSPRNG (`secrets`).
- **Constant-Time Token Comparison**: All token and PIN verifications use `secrets.compare_digest()` to prevent timing side-channel attacks.
- **Role Isolation**: `host_token` and `phone_token` are distinct. A phone cannot impersonate the laptop dashboard, invoke session control/export endpoints, or send host-only signaling messages (`answer`, `command`).
- **Single-Use & Expiring Pairing**: Pairing codes expire after `PAIRING_TTL_SECONDS` (default 10 minutes) if unclaimed, are single-use (subsequent claims return `409 Conflict`), and active sessions have a hard maximum lifetime (`SESSION_MAX_AGE_SECONDS`, default 4 hours).
- **Rate Limiting**: Per-IP sliding-window rate limits restrict session creation (30 / 10 min) and failed PIN/token guesses (10 / 10 min → `429 Too Many Requests`). Set `TRUST_PROXY=true` behind a reverse proxy so client IPs are resolved accurately.

## 2. Transport & Camera Privacy

- **HTTPS Requirement for Mobile Camera**: iOS Safari enforces secure contexts (`https://`) for `getUserMedia`. VisionBridge provides `scripts/generate_certs.sh` for local LAN TLS and supports reverse-proxy/tunnel HTTPS via `PUBLIC_URL`.
- **Explicit Consent**: The phone camera never starts automatically on page load. The user must explicitly tap **Allow Camera & Start Streaming**, sees a persistent red **LIVE** indicator, and can terminate capture immediately with **Stop Sharing** or by closing the tab.
- **No Persistent Video Recording**: Video frames are processed in memory only; nothing is written to disk.
- **Encrypted Media**: WebRTC media streams are encrypted end-to-end with DTLS-SRTP (both peer-to-peer and when relayed via TURN).

## 3. API & Infrastructure Hardening

- **CORS Restrictions**: Allowed origins are strictly configured via `CORS_ORIGINS` (no wildcard `*` with credentials).
- **Security Headers**: FastAPI middleware and Nginx both emit `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: SAMEORIGIN`, and `Permissions-Policy: camera=(self), microphone=(), geolocation=()`.
- **Payload Limits**: Signaling WebSocket messages are capped at `128 KB`; inference frames are capped at `MAX_FRAME_BYTES` (`512 KB` default).
- **Non-Root Container**: The backend Dockerfile runs under an unprivileged `appuser` account.
- **Secret Hygiene**: `.gitignore` excludes `.env`, `certs/`, `*.pem`, `*.key`, virtual environments, model weights, and local datasets. `.env.example` contains placeholders only.
