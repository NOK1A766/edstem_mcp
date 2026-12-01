import asyncio
import sys
import warnings
from getpass import GetPassWarning, getpass

from pydantic import SecretStr

from edstem_mcp import credentials
from edstem_mcp.config import Settings
from edstem_mcp.edstem.client import EdStemClient
from edstem_mcp.edstem.courses import list_enrolments
from edstem_mcp.errors import AuthError


async def _verify(settings: Settings) -> None:
    async with EdStemClient.open(settings) as client:
        await list_enrolments(client)


def setup() -> None:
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
