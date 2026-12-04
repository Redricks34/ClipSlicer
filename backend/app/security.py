from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from cryptography.fernet import Fernet


def _derive_fernet_key(secret: str) -> bytes:
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


class TokenCipher:
    """Symmetric Fernet cipher for storing OAuth tokens and API secrets."""

    def __init__(self, secret: str) -> None:
        if not secret:
            raise ValueError("Secret key must not be empty")
        self._fernet = Fernet(_derive_fernet_key(secret))

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")


def generate_pkce_pair(challenge_encoding: str = "base64url") -> tuple[str, str]:
    """Generate (code_verifier, code_challenge) for OAuth2 PKCE S256.

    TikTok Desktop/Mobile OAuth requires lowercase hex SHA-256 ('hex'),
    whereas standard RFC 7636 OAuth uses unpadded base64url ('base64url').
    """
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode("ascii").rstrip("=")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    if challenge_encoding == "hex":
        challenge = digest.hex()
    else:
        challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def sign_oauth_state(payload: dict[str, Any], *, secret: str) -> str:
    """Create an HMAC-SHA256 signed OAuth state token containing timestamp."""
    envelope = {
        "iat": int(time.time()),
        "nonce": secrets.token_urlsafe(8),
        "data": payload,
    }
    raw = json.dumps(envelope, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(secret.encode("utf-8"), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"


def verify_oauth_state(token: str, *, secret: str, max_age_seconds: int = 600) -> dict[str, Any]:
    """Verify signed OAuth state token and return original payload dict."""
    if "." not in token:
        raise ValueError("Malformed OAuth state token")
    b64_payload, sig = token.rsplit(".", 1)
    expected_sig = hmac.new(secret.encode("utf-8"), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise ValueError("Invalid OAuth state signature")

    padding = "=" * (-len(b64_payload) % 4)
    raw = base64.urlsafe_b64decode(b64_payload + padding)
    envelope = json.loads(raw.decode("utf-8"))
    iat = int(envelope.get("iat", 0))
    if time.time() - iat > max_age_seconds:
        raise ValueError("OAuth state token has expired")
    return dict(envelope.get("data") or {})
