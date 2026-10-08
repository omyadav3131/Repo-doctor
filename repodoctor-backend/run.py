#!/usr/bin/env python3
"""
Entry point — run with: python run.py
Or directly: uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
"""

import uvicorn
from app.core.config import get_settings

if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=True,
        log_level="info",
    )
