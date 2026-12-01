import sys

from edstem_mcp import keychain, windows_credentials
from edstem_mcp.errors import AuthError


def _store():
    if sys.platform == "win32":
        return windows_credentials
    if keychain.is_supported():
        return keychain
    return None


def store_name() -> str | None:
    store = _store()
    return store.NAME if store is not None else None


def load_token(api_url: str) -> str | None:
    store = _store()
    return store.load_token(api_url) if store is not None else None


def save_token(api_url: str, token: str) -> None:
    store = _store()
    if store is None:
        raise AuthError(
            "Terminal setup requires macOS or Windows. Set EDSTEM_TOKEN instead."
        )
    store.save_token(api_url, token)
