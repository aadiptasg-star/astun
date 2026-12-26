"""
server.py
FastAPI app for ASTUN Mobile.

Routes:
  GET  /health  - unauthenticated liveness check, reveals nothing
  GET  /status  - authenticated, server and ASTUN-core status
  POST /chat    - authenticated, send a message to ASTUN

This module never imports the existing ASTUN modules directly; that is
bridge.py's job, and it happens in the background after startup.

Run (from the ASTUN project folder):
  python -m uvicorn mobile_api.server:app --host 127.0.0.1 --port 8000
"""

import logging
import os
import time
from datetime import datetime

from fastapi import Depends, FastAPI, HTTPException

from . import bridge, config
from .auth import require_token
from .schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    StatusResponse,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("astun.mobile_api")

_started_at = time.monotonic()

# Interactive docs and the OpenAPI schema are switched off so the
# server doesn't advertise its own surface area.
app = FastAPI(
    title="ASTUN Mobile API",
    version=config.API_VERSION,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.on_event("startup")
def _startup() -> None:
    if config.token_is_configured():
        log.info("API token loaded.")
    else:
        log.error(
            "ASTUN_API_TOKEN is missing or too short (need %d+ characters). "
            "Protected routes will return 503 until it is set in .env.",
            config.MIN_TOKEN_LENGTH,
        )
    bridge.start_loading()


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get(
    "/status",
    response_model=StatusResponse,
    dependencies=[Depends(require_token)],
)
def status_route() -> StatusResponse:
    return StatusResponse(
        status="online",
        service=config.SERVICE_NAME,
        version=config.API_VERSION,
        server_time=datetime.now().astimezone().isoformat(timespec="seconds"),
        uptime_seconds=int(time.monotonic() - _started_at),
        gemini_key_configured=bool(os.getenv("GEMINI_API_KEY")),
        astun_core=bridge.core_state(),
        active_conversations=bridge.conversation_count(),
    )


@app.post(
    "/chat",
    response_model=ChatResponse,
    dependencies=[Depends(require_token)],
)
def chat_route(request: ChatRequest) -> ChatResponse:
    try:
        reply, conversation_id, is_new = bridge.chat(
            request.message, request.conversation_id
        )
    except bridge.CoreUnavailable:
        raise HTTPException(
            status_code=503,
            detail="ASTUN is not ready or is handling another request. Try again shortly.",
        )
    except bridge.CoreTimeout:
        raise HTTPException(
            status_code=504, detail="ASTUN took too long to respond."
        )
    except bridge.CoreError:
        raise HTTPException(
            status_code=502, detail="ASTUN could not produce a response."
        )

    log.info(
        "Chat ok (conversation=%s, new=%s, in=%d chars, out=%d chars).",
        conversation_id, is_new, len(request.message), len(reply),
    )
    return ChatResponse(
        response=reply,
        conversation_id=conversation_id,
        status="success",
        is_new_conversation=is_new,
    )
