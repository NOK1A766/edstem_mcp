"""Store personal EdStem keys in the current Windows user's Credential Manager."""

import ctypes as ct
import sys
from hashlib import sha256

from edstem_mcp.errors import AuthError

NAME = "Windows Credential Manager"
_GENERIC = 1
_PERSIST_LOCAL_MACHINE = 2
_NOT_FOUND = 1168
_MAX_BLOB_SIZE = 5 * 512


class _Credential(ct.Structure):
    # Win32's DWORD and FILETIME have the same layout on 32- and 64-bit Windows.
    _fields_ = [
        ("flags", ct.c_uint32),
        ("type", ct.c_uint32),
        ("target_name", ct.c_wchar_p),
        ("comment", ct.c_wchar_p),
        ("last_written", ct.c_uint32 * 2),
        ("blob_size", ct.c_uint32),
        ("blob", ct.POINTER(ct.c_ubyte)),
        ("persist", ct.c_uint32),
        ("attribute_count", ct.c_uint32),
        ("attributes", ct.c_void_p),
        ("target_alias", ct.c_wchar_p),
        ("user_name", ct.c_wchar_p),
    ]


_CredentialPointer = ct.POINTER(_Credential)


def _native() -> ct.CDLL:
    if sys.platform != "win32":
        raise AuthError("Windows Credential Manager requires Windows.")
    try:
        native = ct.WinDLL("Advapi32.dll", use_last_error=True)
    except OSError:
        raise AuthError(
            "Could not load Windows Credential Manager. Set EDSTEM_TOKEN."
        ) from None
    native.CredReadW.argtypes = [
        ct.c_wchar_p,
        ct.c_uint32,
        ct.c_uint32,
        ct.POINTER(_CredentialPointer),
    ]
    native.CredReadW.restype = ct.c_int32
    native.CredWriteW.argtypes = [_CredentialPointer, ct.c_uint32]
    native.CredWriteW.restype = ct.c_int32
    native.CredFree.argtypes = [ct.c_void_p]
    native.CredFree.restype = None
    return native


def _last_error() -> int:
    if sys.platform == "win32":
        return ct.get_last_error()
    raise RuntimeError("Windows error codes require Windows.")


def _target_name(api_url: str) -> str:
    # Credential Manager compares target names case-insensitively. API paths can be case-sensitive.
    digest = sha256(api_url.encode()).hexdigest()
    return f"edstem-mcp:{digest}"


def _access_error(code: int) -> AuthError:
    return AuthError(
        f"Could not access Windows Credential Manager (error {code}). "
        "Use the same Windows account for setup and MCP, or set EDSTEM_TOKEN."
    )


def load_token(api_url: str) -> str | None:
    native = _native()
    result = _CredentialPointer()
    if not native.CredReadW(_target_name(api_url), _GENERIC, 0, ct.byref(result)):
        code = _last_error()
        if code == _NOT_FOUND:
            return None
        raise _access_error(code)
    try:
        credential = result.contents
        return ct.string_at(credential.blob, credential.blob_size).decode("ascii")
    except UnicodeDecodeError:
        raise AuthError(
            "The saved EdStem key is invalid. Run setup or set EDSTEM_TOKEN."
        ) from None
    finally:
        native.CredFree(result)


def save_token(api_url: str, token: str) -> None:
    encoded = token.encode("ascii")
    if len(encoded) > _MAX_BLOB_SIZE:
        raise AuthError(
            "The key is too long for Windows Credential Manager. Set EDSTEM_TOKEN."
        )
    blob = (ct.c_ubyte * len(encoded)).from_buffer_copy(encoded)
    credential = _Credential(
        type=_GENERIC,
        target_name=_target_name(api_url),
        blob_size=len(encoded),
        blob=blob,
        persist=_PERSIST_LOCAL_MACHINE,
    )
    if not _native().CredWriteW(ct.byref(credential), 0):
        raise _access_error(_last_error())
