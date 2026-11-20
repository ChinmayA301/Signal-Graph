"""CORS origin parsing.

Regression: CORS_ALLOW_ORIGINS was set on Render to the frontend URL with a
trailing slash ("https://signal-graph-web-drbh.vercel.app/"). Browsers send the
Origin header without one, the byte-for-byte match failed, every preflight
returned 400, and the deployed UI reported only "Failed to fetch".
"""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from app.core.config import Settings, normalize_origin

VERCEL = "https://signal-graph-web-drbh.vercel.app"


@pytest.mark.parametrize(
    "raw,expected",
    [
        (VERCEL, VERCEL),
        (VERCEL + "/", VERCEL),  # the misconfiguration that broke the deploy
        (VERCEL + "/some/path", VERCEL),
        ("  " + VERCEL + "/  ", VERCEL),
        ('"' + VERCEL + '"', VERCEL),  # quoted when pasted into a dashboard
        ("HTTPS://Signal-Graph-Web-Drbh.Vercel.App", VERCEL),
        ("http://localhost:3000/", "http://localhost:3000"),
        ("signal-graph-web-drbh.vercel.app", None),  # no scheme: refuse to guess
        ("*", None),
        ("", None),
    ],
)
def test_normalize_origin(raw: str, expected: str | None) -> None:
    assert normalize_origin(raw) == expected


def test_cors_origins_dedupes_and_drops_invalid() -> None:
    s = Settings(cors_allow_origins=f"{VERCEL}/, {VERCEL}, *, bare-host.com, http://localhost:3000")
    assert s.cors_origins == [VERCEL, "http://localhost:3000"]


def test_cors_origins_falls_back_when_nothing_valid() -> None:
    assert Settings(cors_allow_origins="*").cors_origins == ["http://localhost:3000"]


def test_trailing_slash_config_passes_a_real_browser_preflight() -> None:
    """Drive Starlette's CORS middleware the way a browser does."""
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=Settings(cors_allow_origins=VERCEL + "/").cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.post("/analyze")
    def analyze() -> dict:
        return {"ok": True}

    with TestClient(app) as client:
        resp = client.options(
            "/analyze",
            headers={
                "Origin": VERCEL,  # browsers never append a slash
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == VERCEL
