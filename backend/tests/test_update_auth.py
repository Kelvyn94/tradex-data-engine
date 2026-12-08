import pytest
from fastapi import HTTPException

from backend.services.update_auth import require_update_token


def test_manual_update_disabled_without_server_token(monkeypatch):
    monkeypatch.delenv("DATA_ENGINE_UPDATE_TOKEN", raising=False)
    with pytest.raises(HTTPException) as exc:
        require_update_token(None)
    assert exc.value.status_code == 503


@pytest.mark.parametrize("provided_token", [None, "incorrect-token"])
def test_manual_update_rejects_missing_or_invalid_token(monkeypatch, provided_token):
    monkeypatch.setenv("DATA_ENGINE_UPDATE_TOKEN", "expected-secret")
    with pytest.raises(HTTPException) as exc:
        require_update_token(provided_token)
    assert exc.value.status_code == 401


def test_manual_update_accepts_matching_token(monkeypatch):
    monkeypatch.setenv("DATA_ENGINE_UPDATE_TOKEN", "expected-secret")
    assert require_update_token("expected-secret") is None
