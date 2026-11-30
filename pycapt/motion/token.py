"""Stateless, signed challenge tokens (HMAC-SHA256).

The server keeps only a secret key: the answer is hashed into the token, so the
client never sees it, and a token can be checked without a database.

Note: a stateless token cannot by itself stop replay of a solved token within its
lifetime; pass ``used_nonces`` to :func:`verify_token` to reject replays.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time

from .generator import normalize_answer


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _answer_digest(key: bytes, nonce: str, answer: str) -> str:
    msg = f"{nonce}:{normalize_answer(answer)}".encode()
    return _b64(hmac.new(key, msg, hashlib.sha256).digest())


def issue_token(secret: bytes, answer: str, ttl: int = 120, now=None) -> str:
    now = int(time.time() if now is None else now)
    nonce = secrets.token_urlsafe(12)
    payload = {"n": nonce, "e": now + ttl, "a": _answer_digest(secret, nonce, answer)}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_token(secret: bytes, token: str, response: str, now=None, used_nonces=None) -> bool:
    """Check signature, expiry and answer. Pass a set-like ``used_nonces``
    (shared by all verifiers, entries kept until expiry) to reject replays: a
    nonce is recorded only when verification succeeds."""
    try:
        body, sig = token.split(".")
        expected = _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return False
        payload = json.loads(_unb64(body))
        now = int(time.time() if now is None else now)
        if now >= payload["e"]:  # a token is valid for exactly ``ttl`` seconds
            return False
        if not hmac.compare_digest(payload["a"], _answer_digest(secret, payload["n"], response)):
            return False
        if used_nonces is not None:
            if payload["n"] in used_nonces:
                return False
            used_nonces.add(payload["n"])
        return True
    except (ValueError, KeyError, TypeError, AttributeError, json.JSONDecodeError):
        # malformed tokens (bad base64, non-ASCII signature, wrong JSON shape)
        return False
