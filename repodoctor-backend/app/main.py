"""
RepoDoctor — FastAPI Application Entry Point
Replaces Java's Spring Boot RepodoctorApplication + all config classes.
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.database import create_tables
from app.routers.api import router
from app.services.github_service import GitHubApiException

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run startup/shutdown logic (replaces Spring Boot @PostConstruct)."""
    logger.info("🩺 RepoDoctor Python API starting up...")
    os.makedirs("data", exist_ok=True)
    create_tables()
    logger.info("✅ Database initialized")
    yield
    logger.info("RepoDoctor API shutting down.")


app = FastAPI(
    title="RepoDoctor API",
    description="GitHub Repository Quality Analysis Platform — Python/FastAPI Edition",
    version="2.0.0",
    docs_url="/swagger-ui",
    redoc_url="/api-docs",
    lifespan=lifespan,
)

# CORS (replaces Java CorsConfig — allows React frontend on port 5173)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
        "http://localhost:8080",
        "https://repodoctor.vercel.app",
        "https://repo-doctor-tau.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API Info Endpoint (replaces Java ApiInfoController) ──────────

@app.get("/")
def api_info():
    return {
        "name": "RepoDoctor API",
        "version": "1.0",
        "status": "UP",
        "description": "API for analyzing GitHub repository quality"
    }

# Ensure frontend router path works as well
@app.get("/health")
def root_health_check():
    return {"status": "UP", "service": "RepoDoctor Python API"}

# Include all routes
app.include_router(router)


# ── Global Exception Handlers (replaces Java GlobalExceptionHandler) ──────────

@app.exception_handler(GitHubApiException)
async def github_api_exception_handler(request: Request, exc: GitHubApiException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "errorCode": exc.error_code,
            "message": exc.message,
            "status": exc.status_code,
        }
    )


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    return JSONResponse(
        status_code=400,
        content={"errorCode": "INVALID_REQUEST", "message": str(exc)}
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception: %s", str(exc), exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"errorCode": "INTERNAL_ERROR", "message": "An unexpected error occurred."}
    )
