import asyncio
import sys
import warnings
from getpass import GetPassWarning, getpass

from pydantic import SecretStr

from edstem_mcp import credentials
from edstem_mcp.codex_config import (
    DEFAULT_BASE_URL,
    CodexConfigError,
    codex_config_path,
    project_directory,
    render_server_block,
    upsert_codex_config,
)
from edstem_mcp.config import Settings
from edstem_mcp.edstem.client import EdStemClient
from edstem_mcp.edstem.courses import list_enrolments
from edstem_mcp.errors import AuthError


async def _verify(settings: Settings) -> None:
    async with EdStemClient.open(settings) as client:
        await list_enrolments(client)


def _confirm_codex_registration(config_path: str) -> bool:
    sys.stderr.write(f"Register edstem MCP server in {config_path}? [Y/n]: ")
    sys.stderr.flush()
    answer = sys.stdin.readline()
    if not answer:
        return False
    return answer.strip().lower() in {"", "y", "yes"}


def _configure_codex(api_url: str, *, skip_codex_config: bool) -> None:
    config_path = codex_config_path()
    custom_url = api_url if api_url != DEFAULT_BASE_URL else None
    server_block = render_server_block(project_directory(), base_url=custom_url)

    if skip_codex_config or not _confirm_codex_registration(str(config_path)):
        sys.stderr.write(
            f"\nSkipped automatic Codex config update. Add this to {config_path}:\n\n"
            f"{server_block}"
        )
        return

    try:
        action = upsert_codex_config(config_path, server_block)
    except (CodexConfigError, OSError) as exc:
        sys.stderr.write(
            f"Could not update {config_path} automatically: {exc}\n"
            f"Add this block manually:\n\n{server_block}"
        )
        return

    verb = "Updated" if action == "updated" else "Added"
    sys.stderr.write(
        f"{verb} [mcp_servers.edstem] in {config_path}. Restart Codex to use it.\n"
    )


def setup(*, skip_codex_config: bool = False) -> None:
    if not sys.stdin.isatty():
        raise AuthError("Run setup in an interactive terminal.")
    store_name = credentials.store_name()
    if store_name is None:
        raise AuthError(
            "Terminal setup requires macOS or Windows. Set EDSTEM_TOKEN in the server environment."
        )

    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        try:
            token = getpass("EdStem API key: ")
        except (EOFError, KeyboardInterrupt):
            raise AuthError("Setup cancelled.") from None
        except GetPassWarning:
            raise AuthError("This terminal cannot safely hide the API key.") from None

    settings = Settings(token=SecretStr(token))
    asyncio.run(_verify(settings))
    api_url = settings.credential_url
    credentials.save_token(api_url, token)
    try:
        saved_token = credentials.load_token(api_url)
    except AuthError:
        saved_token = None
    if saved_token != token:
        raise AuthError(
            f"Saved the key but could not read it from {store_name} without prompting. "
            "Check access to the edstem-mcp credential or set EDSTEM_TOKEN."
        )
    sys.stderr.write(f"EdStem API key verified and saved in {store_name}.\n")
    _configure_codex(api_url, skip_codex_config=skip_codex_config)
