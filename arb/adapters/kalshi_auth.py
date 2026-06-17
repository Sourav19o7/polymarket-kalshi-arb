"""Kalshi API request signing (RSA-PSS over SHA-256).

Kalshi authenticates every request with three headers:
  KALSHI-ACCESS-KEY        — your API key id
  KALSHI-ACCESS-TIMESTAMP  — current time in milliseconds
  KALSHI-ACCESS-SIGNATURE  — base64(RSA-PSS-SHA256(timestamp + METHOD + path))

The signed message uses the request path WITHOUT the query string. Verify the
PSS salt length against current Kalshi docs if signatures are rejected; the
official starter code uses DIGEST_LENGTH.
"""
from __future__ import annotations

import base64
import time
from collections.abc import Generator

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey


def signing_message(timestamp_ms: str, method: str, path: str) -> str:
    """The exact string Kalshi expects to be signed."""
    return f"{timestamp_ms}{method.upper()}{path}"


def sign_pss(private_key: RSAPrivateKey, message: str) -> str:
    """RSA-PSS sign `message` and return a base64 string."""
    signature = private_key.sign(
        message.encode(),
        padding.PSS(
            mgf=padding.MGF1(hashes.SHA256()),
            salt_length=padding.PSS.DIGEST_LENGTH,
        ),
        hashes.SHA256(),
    )
    return base64.b64encode(signature).decode()


def load_private_key_pem(path: str) -> RSAPrivateKey:
    """Load an unencrypted PKCS#8/PEM RSA private key from disk."""
    with open(path, "rb") as f:
        key = serialization.load_pem_private_key(f.read(), password=None)
    if not isinstance(key, RSAPrivateKey):
        raise TypeError("Kalshi requires an RSA private key.")
    return key


class KalshiAuth(httpx.Auth):
    """httpx auth hook that signs each outgoing request."""

    def __init__(self, key_id: str, private_key: RSAPrivateKey):
        self._key_id = key_id
        self._private_key = private_key

    def auth_flow(self, request: httpx.Request) -> Generator[httpx.Request, httpx.Response, None]:
        timestamp_ms = str(int(time.time() * 1000))
        # Sign the path only (no query string), per Kalshi's scheme.
        path = request.url.raw_path.decode().split("?", 1)[0]
        message = signing_message(timestamp_ms, request.method, path)
        request.headers["KALSHI-ACCESS-KEY"] = self._key_id
        request.headers["KALSHI-ACCESS-TIMESTAMP"] = timestamp_ms
        request.headers["KALSHI-ACCESS-SIGNATURE"] = sign_pss(self._private_key, message)
        yield request
