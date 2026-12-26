"""Authenticated client for the isolated Colab host broker."""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class BrokerError(RuntimeError):
    pass


def _config():
    base = os.environ.get("APSIS_COLAB_BROKER_URL", "").rstrip("/")
    token_file = os.environ.get("APSIS_COLAB_BROKER_TOKEN_FILE", "")
    if not base or not token_file:
        raise BrokerError("Colab broker is not configured")
    token = Path(token_file).read_text(encoding="utf-8").strip()
    if not token:
        raise BrokerError("Colab broker token is empty")
    return base, token


def _call(operation: str, payload: dict):
    base, token = _config()
    req = Request(base + "/" + operation, data=json.dumps(payload).encode(),
                  headers={"Authorization": "Bearer " + token,
                           "Content-Type": "application/json", "Accept": "application/json"},
                  method="POST")
    try:
        with urlopen(req, timeout=650 if operation in ("provision", "save") else 100) as response:
            result = json.load(response)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise BrokerError(f"Colab broker {operation} failed") from exc
    if not isinstance(result, dict) or result.get("ok") is False:
        raise BrokerError(f"Colab broker rejected {operation}")
    return result


def provision(generation: int, snapshot: str | None, accelerator: str = "CPU") -> None:
    result = _call("provision", {"generation": generation, "accelerator": accelerator, "snapshot": snapshot})
    if result.get("status") not in (None, "ready"):
        raise BrokerError("Colab provision did not become ready")


def inspect(generation: int) -> str:
    value = _call("inspect", {"generation": generation}).get("status")
    if value not in {"ready", "paused", "missing", "unhealthy"}:
        raise BrokerError("Colab broker returned an invalid status")
    return value


def terminate(generation: int) -> None:
    _call("terminate", {"generation": generation})


def save(generation: int, keep_paused: bool) -> str:
    result = _call("save", {"generation": generation, "keep_paused": keep_paused})
    snapshot = result.get("snapshot")
    if not isinstance(snapshot, str) or not snapshot:
        raise BrokerError("Colab broker did not return a workspace snapshot")
    return snapshot


def resume(generation: int) -> None:
    _call("resume", {"generation": generation})


def capabilities():
    try:
        base, token = _config()
        req = Request(base + "/health", headers={"Authorization": "Bearer " + token})
        with urlopen(req, timeout=2) as response:
            return json.load(response)
    except (BrokerError, OSError, ValueError):
        return {}


def enabled():
    return capabilities().get("ready") is True


def snapshot_enabled():
    return capabilities().get("snapshot_supported") is True


def remove_save(snapshot: str) -> None:
    if _call("remove-save", {"snapshot": snapshot}).get("deleted") is not True:
        raise BrokerError("Drive deletion unconfirmed")
