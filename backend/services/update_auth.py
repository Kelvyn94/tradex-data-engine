"""Authentication guard for privileged manual data-ingestion operations."""
import hmac
import os

from fastapi import HTTPException


def require_update_token(provided_token: str | None) -> None:
    expected_token = os.getenv("DATA_ENGINE_UPDATE_TOKEN", "")
    if not expected_token:
        raise HTTPException(
            status_code=503,
            detail="Manual updates are disabled: DATA_ENGINE_UPDATE_TOKEN is not configured.",
        )
    if not provided_token or not hmac.compare_digest(provided_token, expected_token):
        raise HTTPException(status_code=401, detail="Invalid or missing update token.")
