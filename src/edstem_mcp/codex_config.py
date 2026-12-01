"""Read and update the Codex MCP configuration for edstem-mcp."""

import json
import os
import re
import sys
import tomllib
from pathlib import Path
from typing import Literal

DEFAULT_BASE_URL = "https://au.edstem.org/api"
TOOL_TIMEOUT_SEC = 600
_TABLE_HEADER_RE = re.compile(r"^\s*\[([^\]]+)\]\s*(?:#.*)?$")
_EDSTEM_TABLES = {"mcp_servers.edstem", "mcp_servers.edstem.env"}


class CodexConfigError(RuntimeError):
    """Could not safely update Codex's config.toml."""


def codex_config_path() -> Path:
    codex_home = os.environ.get("CODEX_HOME", "").strip()
    if codex_home:
        return Path(codex_home).expanduser() / "config.toml"
    return Path.home() / ".codex" / "config.toml"


def project_directory() -> Path:
    candidate = Path(__file__).resolve().parents[2]
    if (candidate / "pyproject.toml").is_file():
        return candidate
    return Path.cwd().resolve()


def render_server_block(
    project_dir: Path,
    *,
    platform: str = sys.platform,
    base_url: str | None = None,
) -> str:
    args = ["--directory", project_dir.as_posix(), "run"]
    if platform == "win32":
        args.extend(["--with", "tzdata"])
    args.append("edstem-mcp")

    formatted_args = ", ".join(json.dumps(arg) for arg in args)
    lines = [
        "[mcp_servers.edstem]",
        'command = "uv"',
        f"args = [{formatted_args}]",
        f"tool_timeout_sec = {TOOL_TIMEOUT_SEC}",
    ]

    normalized_url = base_url.rstrip("/") if base_url else None
    if normalized_url and normalized_url != DEFAULT_BASE_URL:
        lines.extend(
            [
                "",
                "[mcp_servers.edstem.env]",
                f"EDSTEM_BASE_URL = {json.dumps(normalized_url)}",
            ]
        )

    return "\n".join(lines) + "\n"


def _strip_edstem_sections(text: str) -> tuple[str, bool]:
    kept_lines: list[str] = []
    skipping = False
    found_existing = False

    for line in text.splitlines(keepends=True):
        match = _TABLE_HEADER_RE.match(line)
        if match:
            table_name = match.group(1).strip()
            if table_name in _EDSTEM_TABLES:
                skipping = True
                found_existing = True
                continue
            skipping = False
        if not skipping:
            kept_lines.append(line)

    cleaned = "".join(kept_lines).rstrip()
    return cleaned, found_existing


def _has_edstem_entry(parsed: dict[str, object]) -> bool:
    mcp_servers = parsed.get("mcp_servers")
    return isinstance(mcp_servers, dict) and "edstem" in mcp_servers


def upsert_codex_config(
    config_path: Path,
    server_block: str,
) -> Literal["created", "updated"]:
    existing = config_path.read_text(encoding="utf-8") if config_path.exists() else ""

    if existing.strip():
        try:
            parsed = tomllib.loads(existing)
        except tomllib.TOMLDecodeError as exc:
            raise CodexConfigError(
                f"{config_path} contains invalid TOML: {exc}"
            ) from None
    else:
        parsed = {}

    has_entry = _has_edstem_entry(parsed)
    cleaned, found_table = _strip_edstem_sections(existing)
    if has_entry and not found_table:
        raise CodexConfigError(
            f"{config_path} defines mcp_servers.edstem inline; update it manually."
        )

    if cleaned:
        updated = f"{cleaned}\n\n{server_block}"
    else:
        updated = server_block

    try:
        tomllib.loads(updated)
    except tomllib.TOMLDecodeError as exc:
        raise CodexConfigError(
            f"Generated invalid TOML for {config_path}: {exc}"
        ) from None

    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(updated, encoding="utf-8")
    return "updated" if found_table else "created"
