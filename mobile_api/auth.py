"""
auth.py
Bearer-token authentication for every protected route.

Fails closed: if no valid token is configured on the server, every
protected request is rejected (503), never silently allowed.
"""

import logging
import secrets

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import config

log = logging.getLogger("astun.mobile_api.auth")

# auto_error=False so we control the response for a missing header too.
_bearer = HTTPBearer(auto_error=False)


def require_token(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
) -> None:
    if not config.token_is_configured():
        log.error(
            "ASTUN_API_TOKEN is missing or shorter than %d characters; "
            "rejecting all protected requests.",
            config.MIN_TOKEN_LENGTH,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Server authentication is not configured.",
        )

    supplied = credentials.credentials if credentials else ""

    # Constant-time comparison so response timing leaks nothing.
    if not secrets.compare_digest(
        supplied.encode("utf-8"), config.API_TOKEN.encode("utf-8")
    ):
        log.warning("Rejected request with missing or invalid token.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )
