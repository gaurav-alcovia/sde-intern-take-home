from __future__ import annotations

import json
import time
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .auth import resolve_caller
from .config import Settings
from .datetime_utils import format_ist
from .errors import ErrorCode, ToolError
from .logging_config import configure_logging, get_logger
from .repository import DataStore
from .tool_catalog import TOOL_CATALOG
from .tools import TOOL_REGISTRY

logger = get_logger("app")


def _ok(data: Any) -> dict[str, Any]:
    return {"ok": True, "data": data}


def _fail(code: ErrorCode | str, message: str) -> dict[str, Any]:
    code_str = code.value if isinstance(code, ErrorCode) else code
    return {"ok": False, "error": {"code": code_str, "message": message}}


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or Settings.from_env()
    configure_logging(resolved_settings.log_level)

    store = DataStore(resolved_settings.data_dir, resolved_settings.actions_log_path)

    application = FastAPI(
        title="Alcovia Assistant Tool Layer",
        version="1.0.0",
        description="Authorization-enforced tool service for the Alcovia AI assistant.",
    )
    application.state.settings = resolved_settings
    application.state.store = store

    @application.get("/health")
    def health() -> dict[str, Any]:
        return _ok({"status": "healthy", "now": format_ist(store.now)})

    @application.get("/tools")
    def list_tools() -> dict[str, Any]:
        return {"tools": TOOL_CATALOG}

    @application.post("/reset")
    def reset() -> dict[str, Any]:
        store.reset()
        return _ok({"reset": True})

    @application.post("/tools/{tool_name}")
    async def call_tool(tool_name: str, request: Request) -> JSONResponse:
        started = time.perf_counter()
        try:
            raw_body = await request.body()
            payload = json.loads(raw_body) if raw_body else None
        except json.JSONDecodeError:
            return JSONResponse(
                _fail(ErrorCode.INVALID_REQUEST, "Request body must be valid JSON.")
            )

        if not isinstance(payload, dict):
            return JSONResponse(
                _fail(
                    ErrorCode.INVALID_REQUEST,
                    "Request body must be a JSON object with caller_id, role, and args.",
                )
            )

        caller_id = payload.get("caller_id")
        role = payload.get("role")
        args = payload.get("args", {}) if "args" in payload else {}
        if not isinstance(args, dict):
            return JSONResponse(_fail(ErrorCode.INVALID_REQUEST, "'args' must be a JSON object."))

        handler = TOOL_REGISTRY.get(tool_name)
        if handler is None:
            return JSONResponse(_fail(ErrorCode.NOT_FOUND, f"Unknown tool {tool_name!r}."))

        try:
            caller = resolve_caller(caller_id, role, store)
            data = handler(caller, args, store)
        except ToolError as exc:
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            logger.info(
                "tool=%s caller=%s role=%s ok=false code=%s duration_ms=%.2f",
                tool_name,
                str(caller_id)[:32],
                str(role)[:16],
                exc.code.value,
                elapsed_ms,
            )
            return JSONResponse(_fail(exc.code, exc.message))
        except Exception:
            logger.exception("Unhandled error in tool=%s", tool_name)
            return JSONResponse(
                _fail(ErrorCode.INVALID_REQUEST, "Unexpected internal error processing request."),
                status_code=500,
            )

        elapsed_ms = (time.perf_counter() - started) * 1000.0
        logger.info(
            "tool=%s caller=%s role=%s ok=true duration_ms=%.2f",
            tool_name,
            caller.caller_id,
            caller.role,
            elapsed_ms,
        )
        return JSONResponse(_ok(data))

    return application


app = create_app()
