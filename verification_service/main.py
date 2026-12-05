"""FastAPI verification service — deterministic meal safety verification."""
from __future__ import annotations

import os
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from verification_service.engine.orchestrator import VerificationOrchestrator
from verification_service.schemas.verification import VerificationCheckRequest, VerificationReport

app = FastAPI(
    title="Hospital Meal Safety Verification Service",
    description="Deterministic ingredient-level meal safety verification. No ML.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

INTERNAL_TOKEN = os.getenv("INTERNAL_API_TOKEN", "change-me-internal-service-token")
orchestrator = VerificationOrchestrator()


def _authorize(token: Optional[str]) -> None:
    if token != INTERNAL_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid internal API token")


@app.get("/health")
def health():
    return {"status": "ok", "service": "verification", "ml": False}


@app.post("/v1/verify", response_model=VerificationReport)
def verify(
    payload: VerificationCheckRequest,
    x_internal_token: Optional[str] = Header(default=None),
):
    _authorize(x_internal_token)
    return orchestrator.run(payload)


@app.get("/")
def root():
    return {
        "service": "verification",
        "docs": "/docs",
        "principle": "Patient-specific deterministic verification. No machine learning.",
    }
