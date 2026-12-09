"""Generate a secret-free Postman v2.1 collection & local environment from FastAPI OpenAPI 3.1."""

from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
POSTMAN_DIR = REPO_ROOT / "postman"

sys.path.insert(0, str(BACKEND_DIR))


def build_collection() -> tuple[dict[str, Any], dict[str, Any]]:
    from app.core.config import Settings
    from app.main import create_app

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="development",
        default_execution_mode="SIMULATION",
        database_backend="sqlite_dev_fallback",
        database_url="sqlite+aiosqlite:///./data/nexora_dev.db",
        llm_provider="simulation",
        gemini_api_key="",
    )
    app = create_app(settings)
    openapi = app.openapi()

    folders: dict[str, list[dict[str, Any]]] = {}
    for path_str, methods in sorted(openapi.get("paths", {}).items()):
        for method, operation in methods.items():
            method_upper = method.upper()
            if method_upper not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                continue
            tags = operation.get("tags") or ["General"]
            folder_name = str(tags[0])
            summary = str(operation.get("summary") or f"{method_upper} {path_str}")
            is_public = path_str.endswith(("/health/live", "/health/ready", "/auth/login", "/auth/register", "/auth/refresh"))

            headers = [{"key": "Accept", "value": "application/json"}]
            if not is_public:
                headers.append({"key": "X-Organization-ID", "value": "{{organization_id}}"})

            request_obj: dict[str, Any] = {
                "method": method_upper,
                "header": headers,
                "url": {
                    "raw": "{{base_url}}" + path_str,
                    "host": ["{{base_url}}"],
                    "path": [seg for seg in path_str.lstrip("/").split("/") if seg],
                },
                "description": str(operation.get("description") or summary),
            }
            if method_upper in {"POST", "PUT", "PATCH"}:
                headers.append({"key": "Content-Type", "value": "application/json"})
                request_obj["body"] = {
                    "mode": "raw",
                    "raw": "{}",
                    "options": {"raw": {"language": "json"}},
                }

            folders.setdefault(folder_name, []).append(
                {"name": summary, "request": request_obj, "response": []}
            )

    collection: dict[str, Any] = {
        "info": {
            "name": f"NEXORA API ({settings.app_version})",
            "description": (
                "Auto-generated from NEXORA FastAPI OpenAPI 3.1 schema. "
                "Zero secrets included — configure local variables in NEXORA_Local.postman_environment.json."
            ),
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "auth": {
            "type": "bearer",
            "bearer": [{"key": "token", "value": "{{access_token}}", "type": "string"}],
        },
        "variable": [
            {"key": "base_url", "value": "http://127.0.0.1:8000"},
            {"key": "access_token", "value": ""},
            {"key": "organization_id", "value": ""},
            {"key": "workspace_id", "value": ""},
        ],
        "item": [
            {"name": folder_name, "item": items}
            for folder_name, items in sorted(folders.items())
        ],
    }

    environment: dict[str, Any] = {
        "name": "NEXORA Local Development (SIMULATION)",
        "values": [
            {"key": "base_url", "value": "http://127.0.0.1:8000", "enabled": True},
            {"key": "access_token", "value": "", "enabled": True},
            {"key": "refresh_token", "value": "", "enabled": True},
            {"key": "organization_id", "value": "", "enabled": True},
            {"key": "workspace_id", "value": "", "enabled": True},
        ],
        "_postman_variable_scope": "environment",
    }
    return collection, environment


def main() -> None:
    POSTMAN_DIR.mkdir(parents=True, exist_ok=True)
    col, env = build_collection()
    col_path = POSTMAN_DIR / "NEXORA_API_v1.postman_collection.json"
    env_path = POSTMAN_DIR / "NEXORA_Local.postman_environment.json"
    col_path.write_text(json.dumps(col, indent=2) + "\n", encoding="utf-8")
    env_path.write_text(json.dumps(env, indent=2) + "\n", encoding="utf-8")
    total_endpoints = sum(len(f["item"]) for f in col["item"])
    print(f"Generated {col_path.name} ({len(col['item'])} folders, {total_endpoints} endpoints)")
    print(f"Generated {env_path.name}")


if __name__ == "__main__":
    main()
