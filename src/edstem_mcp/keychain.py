"""Store EdStem credentials in the macOS user's default Keychain."""

import ctypes as C
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock

from edstem_mcp.errors import AuthError

NAME = "macOS Keychain"
_SERVICE = b"edstem-mcp"
_DUPLICATE_ITEM = -25299
_ITEM_NOT_FOUND = -25300
_INTERACTION_LOCK = Lock()


def is_supported() -> bool:
    return sys.platform == "darwin"


def _check(status: int) -> None:
    if status:
        raise AuthError(
            f"Could not access the macOS Keychain (status {status}). "
            "Check that your Keychain is unlocked or set EDSTEM_TOKEN."
        )


class _Keychain:
    def __init__(self) -> None:
        try:
            security = C.CDLL("/System/Library/Frameworks/Security.framework/Security")
            core = C.CDLL(
                "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
            )
        except OSError:
            raise AuthError(
                "Could not load macOS Keychain services. Set EDSTEM_TOKEN."
            ) from None

        ref = C.c_void_p
        size = C.c_uint32
        self.copy_default = security.SecKeychainCopyDefault
        self.copy_default.argtypes = [C.POINTER(ref)]
        self.get_interaction = security.SecKeychainGetUserInteractionAllowed
        self.get_interaction.argtypes = [C.POINTER(C.c_ubyte)]
        self.set_interaction = security.SecKeychainSetUserInteractionAllowed
        self.set_interaction.argtypes = [C.c_ubyte]
        self.find = security.SecKeychainFindGenericPassword
        self.find.argtypes = [
            ref,
            size,
            C.c_char_p,
            size,
            C.c_char_p,
            C.POINTER(size),
            C.POINTER(ref),
            C.POINTER(ref),
        ]
        self.add = security.SecKeychainAddGenericPassword
        self.add.argtypes = [
            ref,
            size,
            C.c_char_p,
            size,
            C.c_char_p,
            size,
            C.c_char_p,
            C.POINTER(ref),
        ]
        self.update = security.SecKeychainItemModifyAttributesAndData
        self.update.argtypes = [ref, ref, size, C.c_char_p]
        self.free = security.SecKeychainItemFreeContent
        self.free.argtypes = [ref, ref]
        self.release = core.CFRelease
        self.release.argtypes = [ref]
        self.release.restype = None

    @contextmanager
    def default(self) -> Iterator[C.c_void_p]:
        keychain = C.c_void_p()
        _check(self.copy_default(C.byref(keychain)))
        try:
            yield keychain
        finally:
            self.release(keychain)

    @contextmanager
    def without_prompts(self) -> Iterator[None]:
        # The Security framework applies this setting to the entire process.
        with _INTERACTION_LOCK:
            previous = C.c_ubyte()
            _check(self.get_interaction(C.byref(previous)))
            _check(self.set_interaction(0))
            try:
                yield
            finally:
                _check(self.set_interaction(previous))


def load_token(api_url: str) -> str | None:
    if not is_supported():
        return None

    native = _Keychain()
    account = api_url.encode()
    length = C.c_uint32()
    data = C.c_void_p()
    with native.without_prompts(), native.default() as keychain:
        status = native.find(
            keychain,
            len(_SERVICE),
            _SERVICE,
            len(account),
            account,
            C.byref(length),
            C.byref(data),
            None,
        )
        if status == _ITEM_NOT_FOUND:
            return None
        _check(status)
        try:
            return C.string_at(data, length.value).decode("ascii")
        except UnicodeDecodeError:
            raise AuthError(
                "The saved EdStem key is invalid. Run setup or set EDSTEM_TOKEN."
            ) from None
        finally:
            native.free(None, data)


def save_token(api_url: str, token: str) -> None:
    native = _Keychain()
    account = api_url.encode()
    value = token.encode("ascii")
    with _INTERACTION_LOCK, native.default() as keychain:
        status = native.add(
            keychain,
            len(_SERVICE),
            _SERVICE,
            len(account),
            account,
            len(value),
            value,
            None,
        )
        if status != _DUPLICATE_ITEM:
            _check(status)
            return

        item = C.c_void_p()
        _check(
            native.find(
                keychain,
                len(_SERVICE),
                _SERVICE,
                len(account),
                account,
                None,
                None,
                C.byref(item),
            )
        )
        try:
            _check(native.update(item, None, len(value), value))
        finally:
            native.release(item)
