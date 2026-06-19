"""Factories that build authenticated platform clients from environment vars.

Kept free of dashboard/UI imports so lightweight scripts (e.g. verify_kalshi.py)
can build a client without pulling in textual.
"""
from __future__ import annotations

import os

import httpx


POLYMARKET_CLOB = "https://clob.polymarket.com"


def build_polymarket_http() -> tuple[httpx.AsyncClient, str]:
    """Async HTTP client for Polymarket public read endpoints (no creds needed)."""
    return httpx.AsyncClient(timeout=15.0), POLYMARKET_CLOB


def build_polymarket_client():
    """Construct a py-clob-client for EXECUTION from env (needs the Polygon
    private key). Only required to place orders, not to read books."""
    from py_clob_client.client import ClobClient
    return ClobClient(
        host=POLYMARKET_CLOB,
        key=os.environ["POLY_PRIVATE_KEY"],
        chain_id=137,
        funder=os.environ.get("POLY_FUNDER_ADDRESS"),
    )


def kalshi_base_url() -> str:
    env = os.getenv("KALSHI_ENV", "demo")
    return ("https://demo-api.kalshi.co" if env == "demo"
            else "https://api.elections.kalshi.com")


def build_kalshi_http() -> tuple[httpx.AsyncClient, str]:
    """Build a signing-authenticated Kalshi client from env.

    If KALSHI_API_KEY_ID / KALSHI_PRIVATE_KEY_PATH are unset, returns an
    unauthenticated client (Kalshi order books require auth, so set them).
    """
    from arb.adapters.kalshi_auth import KalshiAuth, load_private_key_pem
    base = kalshi_base_url()
    key_id = os.getenv("KALSHI_API_KEY_ID")
    key_path = os.getenv("KALSHI_PRIVATE_KEY_PATH")
    auth = None
    if key_id and key_path:
        auth = KalshiAuth(key_id, load_private_key_pem(key_path))
    return httpx.AsyncClient(timeout=10.0, auth=auth), base
