#!/usr/bin/env bash
set -euo pipefail

# Generate a self-signed TLS certificate for local HTTPS (required by iPhone Safari for camera access).
# Includes Subject Alternative Names (SAN) for localhost, 127.0.0.1, and the detected LAN IP.

CERT_DIR="${1:-certs}"
mkdir -p "$CERT_DIR"

LAN_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
if [[ -z "$LAN_IP" ]]; then
  LAN_IP="127.0.0.1"
fi

SAN="DNS:localhost,IP:127.0.0.1"
if [[ "$LAN_IP" != "127.0.0.1" ]]; then
  SAN="${SAN},IP:${LAN_IP}"
fi

echo "Generating local TLS certificate in ${CERT_DIR}/ for SAN: ${SAN}"
openssl req -x509 -newkey rsa:2048 -nodes \
  -keyout "${CERT_DIR}/key.pem" \
  -out "${CERT_DIR}/cert.pem" \
  -days 365 \
  -subj "/CN=VisionBridge Local Dev" \
  -addext "subjectAltName=${SAN}"

chmod 600 "${CERT_DIR}/key.pem"
echo "Done! Certificates written to ${CERT_DIR}/cert.pem and ${CERT_DIR}/key.pem"
echo "On your laptop, open: https://${LAN_IP}:5173 (or set PUBLIC_URL=https://${LAN_IP}:5173)"
