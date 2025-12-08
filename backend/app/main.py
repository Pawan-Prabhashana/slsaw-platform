"""
Main FastAPI application for the Sri Lanka Situational Awareness (SLSAW) platform.

This is our first "hello world" slice, but already structured in a production-style way:
- Centralised settings (via a Settings class).
- Basic logging configuration.
- CORS configuration for the future React dashboard.
- Health endpoint for DevOps / monitoring.
- Competition metadata endpoint that encodes the ModelX brief concepts
  (National Activity, Operational Environment, Risk & Opportunity).

As we evolve, this file will:
- Mount versioned API routers (v1, v2, ...).
- Wire up Elasticsearch/OpenSearch clients.
- Register dependency-injected services (search, insights, etc.).
"""

from datetime import datetime
from typing import List

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pydantic_settings import BaseSettings


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


class Settings(BaseSettings):
    """
    Application-wide configuration.

    In later phases this will also hold:
    - Kafka broker URLs
    - Elasticsearch/OpenSearch endpoint
    - Feature flags (e.g. enable_anomaly_detection)
    - Environment name (local / dev / prod)
    """

    PROJECT_NAME: str = "Sri Lanka Situational Awareness Platform"
    ENVIRONMENT: str = "local"
    API_V1_PREFIX: str = "/api/v1"
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",   # local React dev server
        "http://127.0.0.1:3000",
    ]

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logger = logging.getLogger("slsaw-backend")

if not logger.handlers:
    # Basic console logging for now. We can switch to dictConfig/JSON later.
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

logger.info("Starting SLSAW backend with environment=%s", settings.ENVIRONMENT)


# ---------------------------------------------------------------------------
# Pydantic response models
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    status: str
    environment: str
    timestamp_utc: datetime
    message: str


class CompetitionSummary(BaseModel):
    competition: str
    system_name: str
    description: str
    core_outputs: List[str]
    evaluation_axes: List[str]


# ---------------------------------------------------------------------------
# FastAPI app factory
# ---------------------------------------------------------------------------


def create_application() -> FastAPI:
    """
    Create and configure the FastAPI application instance.

    This pattern (factory function) makes it easier to:
    - Test the app (import create_application() in tests).
    - Inject different settings or dependencies in the future.
    """
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # CORS configuration for frontend -> backend calls
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # -----------------------------------------------------------------------
    # Basic endpoints for now: health + competition summary.
    # Later we will mount versioned routers under settings.API_V1_PREFIX.
    # -----------------------------------------------------------------------

    @app.get("/health", response_model=HealthResponse, tags=["meta"])
    async def health() -> HealthResponse:
        """
        Lightweight health check endpoint.

        Used by:
        - You (during development) to confirm the backend is running.
        - Future Docker / Kubernetes health probes.
        """
        now = datetime.utcnow()
        return HealthResponse(
            status="ok",
            environment=settings.ENVIRONMENT,
            timestamp_utc=now,
            message="SLSAW backend is healthy and ready.",
        )

    @app.get(
        f"{settings.API_V1_PREFIX}/meta/competition",
        response_model=CompetitionSummary,
        tags=["meta"],
    )
    async def competition_meta() -> CompetitionSummary:
        """
        Encodes key ideas from the ModelX Final problem statement.

        This acts as a self-documenting endpoint to remind us (and judges)
        what the system is optimised for.
        """
        return CompetitionSummary(
            competition="ModelX Final – Real-Time Situational Awareness (Sri Lanka)",
            system_name=settings.PROJECT_NAME,
            description=(
                "Real-time platform that fuses Sri Lankan news, social signals, and "
                "open data to give businesses actionable visibility into national "
                "activity, operational conditions, and emerging risks/opportunities."
            ),
            core_outputs=[
                "National Activity Indicators",
                "Operational Environment Indicators",
                "Risk & Opportunity Insights",
            ],
            evaluation_axes=[
                "Relevance & Insight Quality",
                "Technical Soundness",
                "Real-Time Design Thinking",
                "Interpretability & Communication",
                "Innovation",
            ],
        )

    return app


app = create_application()


# ---------------------------------------------------------------------------
# Entry point for `python -m backend.app.main`
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "backend.app.main:app",
        host="0.0.0.0",
        port=8001,
        reload=True,
    )
