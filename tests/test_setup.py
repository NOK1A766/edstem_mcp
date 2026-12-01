import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx2
from pydantic import AnyHttpUrl, SecretStr, ValidationError

from edstem_mcp.config import Settings
from edstem_mcp.errors import AuthError

API_URL = "https://edstem.org/api"


class CredentialSettingsTests(unittest.TestCase):
    def test_distinct_api_routes_get_distinct_credential_urls(self) -> None:
        token = SecretStr("env-key")
        base = Settings(token=token, base_url=AnyHttpUrl(API_URL))
        distinct = Settings(token=token, base_url=AnyHttpUrl(f"{API_URL}//"))
        self.assertNotEqual(base.credential_url, distinct.credential_url)

    def test_url_cannot_supply_basic_auth_in_place_of_the_token(self) -> None:
        with self.assertRaisesRegex(ValidationError, "must not contain credentials"):
            Settings(
                token=SecretStr("env-key"),
                base_url=AnyHttpUrl("https://example:password@edstem.org/api"),
            )

    def test_explicit_environment_token_takes_precedence(self) -> None:
        with (
            patch.dict(os.environ, {"EDSTEM_TOKEN": "env-key"}, clear=True),
            patch("edstem_mcp.credentials.load_token") as load_token,
        ):
            self.assertEqual(Settings().token.get_secret_value(), "env-key")
            os.environ["EDSTEM_TOKEN"] = ""
            with self.assertRaises(AuthError):
                Settings()
        load_token.assert_not_called()

    def test_missing_environment_token_reads_only_the_configured_url(self) -> None:
        with (
            patch.dict(os.environ, {"EDSTEM_BASE_URL": f"{API_URL}/"}, clear=True),
            patch(
                "edstem_mcp.credentials.load_token", return_value="saved-key"
            ) as load,
        ):
            self.assertEqual(Settings().token.get_secret_value(), "saved-key")
        load.assert_called_once_with(API_URL)


class SetupTests(unittest.TestCase):
    def test_installed_setup_launches_with_the_installed_python(self) -> None:
        from edstem_mcp.setup import setup

        with TemporaryDirectory() as temporary:
            module = Path(temporary) / "site-packages" / "edstem_mcp" / "setup.py"
            with (
                patch("edstem_mcp.setup.__file__", str(module)),
                patch("edstem_mcp.setup.sys.stdin.isatty", return_value=True),
                patch("edstem_mcp.setup.getpass", return_value="entered-key"),
                patch("edstem_mcp.setup._verify"),
                patch("edstem_mcp.credentials.store_name", return_value="Test store"),
                patch("edstem_mcp.credentials.save_token"),
                patch("edstem_mcp.credentials.load_token", return_value="entered-key"),
                patch("edstem_mcp.setup.sys.stderr") as stderr,
            ):
                setup(base_url=API_URL)

        output = stderr.write.call_args.args[0]
        self.assertEqual(
            json.loads(output.splitlines()[-1]),
            {
                "command": sys.executable,
                "args": ["-m", "edstem_mcp"],
                "env": {"EDSTEM_BASE_URL": API_URL},
            },
        )

    def test_setup_command_rejects_piped_input(self) -> None:
        launcher = "edstem-mcp.exe" if sys.platform == "win32" else "edstem-mcp"
        command = Path(sys.executable).with_name(launcher)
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
                    patch(
                        "edstem_mcp.credentials.store_name",
                        return_value="Windows Credential Manager",
                    ),
                    patch("edstem_mcp.setup.getpass", return_value="entered-key") as ask,
                    patch(
                        "edstem_mcp.setup.sys.stdin.readline",
                        side_effect=AssertionError("Unexpected confirmation"),
                    ),
                    patch(
                        "edstem_mcp.credentials.save_token",
                        side_effect=lambda *_, events=events: events.append("save"),
                    ) as save,
                    patch(
                        "edstem_mcp.credentials.load_token", return_value=saved_token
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
                        setup(base_url=API_URL)
                        save.assert_called_once_with(API_URL, "entered-key")
                        load.assert_called_once_with(API_URL)
                        ask.assert_called_once_with("EdStem API key: ")
                        self.assertEqual(events, ["verify", "save"])
                        output = "".join(
                            call.args[0] for call in stderr.write.call_args_list
                        )
                        launch = json.loads(output.splitlines()[-1])
                        self.assertEqual(launch["env"], {"EDSTEM_BASE_URL": API_URL})
                        project = Path(__file__).resolve().parents[1]
                        self.assertEqual(
                            launch["args"][:3], ["--directory", project.as_posix(), "run"]
                        )
                        self.assertEqual(launch["args"][-1], "edstem-mcp")
                        self.assertNotIn("entered-key", output)

    def test_windows_launch_arguments_include_timezone_data(self) -> None:
        from edstem_mcp.setup import _launch_arguments

        folder = Path("folder with spaces / 🚀")
        self.assertEqual(
            _launch_arguments(folder, platform="win32"),
            ["--directory", folder.as_posix(), "run", "--with", "tzdata", "edstem-mcp"],
        )
