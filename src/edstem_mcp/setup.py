import asyncio
import json
import shutil
import sys
import warnings
from getpass import GetPassWarning, getpass
from pathlib import Path

from pydantic import AnyHttpUrl, SecretStr

from edstem_mcp import credentials
from edstem_mcp.config import Settings
from edstem_mcp.edstem.client import EdStemClient
from edstem_mcp.edstem.courses import list_enrolments
from edstem_mcp.errors import AuthError


async def _verify(settings: Settings) -> None:
    async with EdStemClient.open(settings) as client:
        await list_enrolments(client)


def _launch_arguments(project_dir: Path, *, platform: str = sys.platform) -> list[str]:
    args = ["--directory", project_dir.as_posix(), "run"]
    if platform == "win32":
        args.extend(["--with", "tzdata"])
    return [*args, "edstem-mcp"]


def _is_ephemeral_uvx(executable: str) -> bool:
    parts = Path(executable).parts
    return "uv" in parts and "archive-v0" in parts


def _launch_command(
    source_dir: Path,
    project_dir: Path,
    *,
    executable: str | None = None,
    platform: str = sys.platform,
) -> tuple[str, list[str]]:
    if source_dir.name == "src" and (project_dir / "pyproject.toml").is_file():
        return shutil.which("uv") or "uv", _launch_arguments(
            project_dir, platform=platform
        )
    python_bin = executable or sys.executable
    if _is_ephemeral_uvx(python_bin):
        return shutil.which("uvx") or "uvx", ["edstem-mcp"]
    return python_bin, ["-m", "edstem_mcp"]


def setup(*, base_url: str | None = None) -> None:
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

    secret = SecretStr(token)
    settings = (
        Settings(token=secret)
        if base_url is None
        else Settings(token=secret, base_url=AnyHttpUrl(base_url))
    )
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
    source_dir = Path(__file__).resolve().parents[1]
    project_dir = source_dir.parent
    command, args = _launch_command(source_dir, project_dir)
    launch = {
        "command": command,
        "args": args,
        "env": {"EDSTEM_BASE_URL": api_url},
    }
    sys.stderr.write(
        "Local stdio MCP launch settings. Give this line to your agent if needed.\n"
        f"{json.dumps(launch)}\n"
    )
