import ctypes as ct
import sys
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from edstem_mcp.errors import AuthError


class WindowsCredentialTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "requires Windows Credential Manager")
    def test_windows_credential_manager_round_trip(self) -> None:
        from edstem_mcp import windows_credentials as windows

        url = f"https://{uuid4()}.invalid/api"
        native = windows._native()
        native.CredDeleteW.argtypes = [ct.c_wchar_p, ct.c_uint32, ct.c_uint32]
        native.CredDeleteW.restype = ct.c_int32

        windows.save_token(url, "synthetic-initial")
        try:
            self.assertEqual(windows.load_token(url), "synthetic-initial")
            windows.save_token(url, "synthetic-replacement")
            self.assertEqual(windows.load_token(url), "synthetic-replacement")
        finally:
            self.assertTrue(native.CredDeleteW(windows._target_name(url), 1, 0))
        self.assertIsNone(windows.load_token(url))

    def test_native_store_can_replace_and_isolates_api_urls(self) -> None:
        from edstem_mcp import credentials
        from edstem_mcp import windows_credentials as windows

        vault: dict[str, bytes] = {}
        native = Mock()

        def write(pointer, flags):
            record = ct.cast(pointer, ct.POINTER(windows._Credential)).contents
            self.assertEqual((record.type, record.persist, flags), (1, 2, 0))
            vault[record.target_name] = ct.string_at(record.blob, record.blob_size)
            return True

        # Keep allocations alive until the native read would have released them.
        allocations = []

        def read(target, credential_type, flags, output):
            self.assertEqual((credential_type, flags), (1, 0))
            if target not in vault:
                return False
            data = (ct.c_ubyte * len(vault[target])).from_buffer_copy(vault[target])
            record = windows._Credential(blob=data, blob_size=len(data))
            allocations.append((record, data))
            pointer = ct.POINTER(windows._Credential)
            ct.cast(output, ct.POINTER(pointer))[0] = ct.pointer(record)
            return True

        native.CredWriteW.side_effect = write
        native.CredReadW.side_effect = read
        with (
            patch("edstem_mcp.credentials.sys.platform", "win32"),
            patch.object(windows, "_native", return_value=native),
            patch.object(windows, "_last_error", return_value=1168),
        ):
            upper_url = "https://example.invalid/API"
            lower_url = "https://example.invalid/api"
            self.assertEqual(credentials.store_name(), "Windows Credential Manager")
            self.assertIsNone(credentials.load_token(upper_url))
            credentials.save_token(upper_url, "first-key")
            self.assertEqual(credentials.load_token(upper_url), "first-key")
            credentials.save_token(upper_url, "second-key")
            self.assertEqual(credentials.load_token(upper_url), "second-key")
            self.assertIsNone(credentials.load_token(lower_url))
        self.assertEqual(native.CredFree.call_count, 2)

    def test_storage_failure_has_safe_error(self) -> None:
        from edstem_mcp import windows_credentials as windows

        native = Mock()
        native.CredWriteW.return_value = False
        with (
            patch.object(windows, "_native", return_value=native),
            patch.object(windows, "_last_error", return_value=1312),
            self.assertRaisesRegex(AuthError, "Credential Manager.*1312") as caught,
        ):
            windows.save_token("https://example.invalid/api", "synthetic-key")
        self.assertNotIn("synthetic-key", str(caught.exception))
