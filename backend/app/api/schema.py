"""Expose the JSON Schema for the script payload.

The frontend Monaco editor pulls this and wires it as the validator for the
in-app JSON editor.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.core.schemas import ScriptRequest

router = APIRouter()


@router.get("/schema", summary="JSON Schema for ScriptRequest")
def get_schema() -> dict:
    return ScriptRequest.model_json_schema()
