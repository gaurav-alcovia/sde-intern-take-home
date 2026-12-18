from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


def _load_dotenv(env_path: Path) -> None:
    """Populate os.environ from a local .env file without overriding existing vars."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def _resolve_path(raw: str, base: Path) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else (base / path).resolve()


@dataclass(frozen=True)
class Settings:
    """Validated runtime settings loaded from environment variables."""

    app_host: str
    app_port: int
    log_level: str
    environment: str
    data_dir: Path
    actions_log_path: Path

    @classmethod
    def from_env(cls, project_root: Path = PROJECT_ROOT) -> Settings:
        _load_dotenv(project_root / ".env")

        host = os.environ.get("APP_HOST", "127.0.0.1").strip() or "127.0.0.1"
        raw_port = os.environ.get("APP_PORT", "8000").strip()
        try:
            port = int(raw_port)
        except ValueError as exc:
            raise ValueError(f"APP_PORT must be an integer, got {raw_port!r}") from exc
        if not (1 <= port <= 65535):
            raise ValueError(f"APP_PORT must be between 1 and 65535, got {port}")

        log_level = os.environ.get("LOG_LEVEL", "INFO").strip().upper()
        if log_level not in VALID_LOG_LEVELS:
            raise ValueError(
                f"LOG_LEVEL must be one of {sorted(VALID_LOG_LEVELS)}, got {log_level!r}"
            )

        environment = os.environ.get("ENVIRONMENT", "development").strip() or "development"
        data_dir = _resolve_path(os.environ.get("DATA_DIR", "data").strip() or "data", project_root)
        actions_log_path = _resolve_path(
            os.environ.get("ACTIONS_LOG_PATH", "actions_log.jsonl").strip() or "actions_log.jsonl",
            project_root,
        )

        if not data_dir.is_dir():
            raise ValueError(f"DATA_DIR does not exist or is not a directory: {data_dir}")

        return cls(
            app_host=host,
            app_port=port,
            log_level=log_level,
            environment=environment,
            data_dir=data_dir,
            actions_log_path=actions_log_path,
        )
