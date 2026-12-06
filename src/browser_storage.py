from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict

import streamlit.components.v1 as components

_STORAGE_KEY = "ai-selfstudy-resume-v1"
_MAX_STORAGE_BYTES = 2_000_000
_component = components.declare_component(
    "ai_selfstudy_browser_storage",
    path=str(Path(__file__).parent / "browser_storage_component"),
)


def read_browser_state(page_id: str) -> Any:
    return _component(
        action="read",
        storage_key=_STORAGE_KEY,
        payload=None,
        revision=f"read:{page_id}",
        default=None,
        key=f"browser_state_read_{page_id}",
    )


def write_browser_state(page_id: str, state: Dict[str, Any]) -> Any:
    serialized = json.dumps(
        state, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    if len(serialized.encode("utf-8")) > _MAX_STORAGE_BYTES:
        raise ValueError("Saved app state is too large for browser storage.")

    revision = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return _component(
        action="write",
        storage_key=_STORAGE_KEY,
        payload=state,
        revision=revision,
        default=None,
        key=f"browser_state_write_{page_id}",
    )
