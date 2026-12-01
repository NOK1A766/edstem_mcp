import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx2

from edstem_mcp.config import Settings
from edstem_mcp.errors import AuthError

API_URL = "https://edstem.org/api"


class CredentialSettingsTests(unittest.TestCase):
    def test_explicit_environment_token_takes_precedence(self) -> None:
        with (
            patch.dict(os.environ, {"EDSTEM_TOKEN": "env-key"}, clear=True),
            patch("edstem_mcp.keychain.load_token") as load_token,
        ):
            self.assertEqual(Settings().token.get_secret_value(), "env-key")
            os.environ["EDSTEM_TOKEN"] = ""
            with self.assertRaises(AuthError):
                Settings()
        load_token.assert_not_called()

    def test_missing_environment_token_reads_only_the_configured_url(self) -> None:
        with (
            patch.dict(os.environ, {"EDSTEM_BASE_URL": f"{API_URL}/"}, clear=True),
            patch("edstem_mcp.keychain.load_token", return_value="saved-key") as load,
        ):
            self.assertEqual(Settings().token.get_secret_value(), "saved-key")
        load.assert_called_once_with(API_URL)


class SetupTests(unittest.TestCase):
    def test_setup_command_rejects_piped_input(self) -> None:
        command = Path(sys.executable).with_name("edstem-mcp")
        result = subprocess.run(
            [str(command), "setup"],
            input="piped-secret\n",
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("interactive terminal", result.stderr)
        self.assertNotIn("piped-secret", result.stderr)

    def test_setup_verifies_entered_key_before_saving(self) -> None:
        from edstem_mcp.edstem.client import EdStemClient
        from edstem_mcp.setup import setup

        open_client = EdStemClient.open
        for response, saved_token in (
            (httpx2.Response(401), None),
            (httpx2.Response(200, json={"courses": []}), "entered-key"),
            (httpx2.Response(200, json={"courses": []}), None),
        ):
            with self.subTest(
                status=response.status_code, readable=saved_token is not None
            ):
                events: list[str] = []

                def respond(
                    request: httpx2.Request,
                    response: httpx2.Response = response,
                    events: list[str] = events,
                ) -> httpx2.Response:
                    events.append("verify")
                    self.assertEqual(request.method, "GET")
                    self.assertEqual(str(request.url), f"{API_URL}/user")
                    self.assertEqual(
                        request.headers["Authorization"], "Bearer entered-key"
                    )
                    return response

                with (
                    patch.dict(
                        os.environ,
                        {"EDSTEM_TOKEN": "old-key", "EDSTEM_BASE_URL": API_URL},
                        clear=True,
                    ),
                    patch("edstem_mcp.setup.sys.stdin.isatty", return_value=True),
                    patch("edstem_mcp.keychain.is_supported", return_value=True),
                    patch("edstem_mcp.setup.getpass", return_value="entered-key"),
                    patch(
                        "edstem_mcp.keychain.save_token",
                        side_effect=lambda *_, events=events: events.append("save"),
                    ) as save,
                    patch(
                        "edstem_mcp.keychain.load_token", return_value=saved_token
                    ) as load,
                    patch.object(
                        EdStemClient,
                        "open",
                        side_effect=lambda settings: open_client(
                            settings, transport=httpx2.MockTransport(respond)
                        ),
                    ),
                    patch("edstem_mcp.setup.sys.stderr") as stderr,
                ):
                    if response.status_code == 401:
                        with self.assertRaises(AuthError):
                            setup()
                        save.assert_not_called()
                        load.assert_not_called()
                        self.assertEqual(events, ["verify"])
                    elif saved_token is None:
                        with self.assertRaisesRegex(AuthError, "could not read it"):
                            setup()
                        stderr.write.assert_not_called()
                    else:
                        setup()
                        save.assert_called_once_with(API_URL, "entered-key")
                        load.assert_called_once_with(API_URL)
                        self.assertEqual(events, ["verify", "save"])
