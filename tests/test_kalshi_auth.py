import base64

import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from arb.adapters.kalshi_auth import (
    KalshiAuth,
    signing_message,
    sign_pss,
    load_private_key_pem,
)


def _make_keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return key, pem


def test_signing_message_format():
    # message = timestamp + METHOD + path (no separators, method uppercase)
    msg = signing_message("1700000000000", "GET", "/trade-api/v2/markets/X/orderbook")
    assert msg == "1700000000000GET/trade-api/v2/markets/X/orderbook"


def test_sign_pss_roundtrip_verifies_with_public_key():
    key, _ = _make_keypair()
    msg = "1700000000000GET/trade-api/v2/portfolio/balance"
    sig_b64 = sign_pss(key, msg)
    sig = base64.b64decode(sig_b64)
    # Verifying with the public key must not raise.
    key.public_key().verify(
        sig,
        msg.encode(),
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()),
                    salt_length=padding.PSS.DIGEST_LENGTH),
        hashes.SHA256(),
    )


def test_load_private_key_pem_roundtrips(tmp_path):
    key, pem = _make_keypair()
    p = tmp_path / "key.pem"
    p.write_bytes(pem)
    loaded = load_private_key_pem(str(p))
    # A signature from the loaded key verifies against the original public key.
    sig = base64.b64decode(sign_pss(loaded, "abc"))
    key.public_key().verify(
        sig, b"abc",
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()),
                    salt_length=padding.PSS.DIGEST_LENGTH),
        hashes.SHA256(),
    )


def test_kalshi_auth_adds_signed_headers():
    key, _ = _make_keypair()
    auth = KalshiAuth(key_id="my-key-id", private_key=key)
    request = httpx.Request("GET", "https://demo-api.kalshi.co/trade-api/v2/markets/X/orderbook?depth=5")
    flow = auth.auth_flow(request)
    signed = next(flow)
    assert signed.headers["KALSHI-ACCESS-KEY"] == "my-key-id"
    assert signed.headers["KALSHI-ACCESS-TIMESTAMP"].isdigit()
    # signature is valid base64 and verifies for the path WITHOUT the query string
    ts = signed.headers["KALSHI-ACCESS-TIMESTAMP"]
    sig = base64.b64decode(signed.headers["KALSHI-ACCESS-SIGNATURE"])
    expected_msg = signing_message(ts, "GET", "/trade-api/v2/markets/X/orderbook")
    key.public_key().verify(
        sig, expected_msg.encode(),
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()),
                    salt_length=padding.PSS.DIGEST_LENGTH),
        hashes.SHA256(),
    )
