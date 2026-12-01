import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx2


class StartupTests(unittest.TestCase):
    def run_server(
        self, token: str | None, request: str = "", *, base_url: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("EDSTEM_")
        }
        if token is not None:
            env["EDSTEM_TOKEN"] = token
        if base_url is not None:
            env["EDSTEM_BASE_URL"] = base_url
        launcher = "edstem-mcp.exe" if sys.platform == "win32" else "edstem-mcp"
        command = Path(sys.executable).with_name(launcher)
        return subprocess.run(
            [str(command)],
            check=False,
            input=request,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_import_does_not_require_a_token(self) -> None:
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("EDSTEM_")
        }
        result = subprocess.run(
            [sys.executable, "-c", "from edstem_mcp.server import mcp"],
            check=False,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_startup_rejects_missing_and_malformed_tokens_on_stderr(self) -> None:
        for token in (None, "", "invalid token"):
            with self.subTest(token=token):
                result = self.run_server(token, base_url="https://no-key.invalid/api")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("EDSTEM_TOKEN", result.stderr)
                self.assertNotIn("invalid token", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_console_answers_mcp_initialize_over_clean_stdio(self) -> None:
        initialize = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        }
        result = self.run_server("example-token", json.dumps(initialize) + "\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        response = json.loads(result.stdout)
        self.assertEqual(response["id"], 1)
        self.assertEqual(response["result"]["serverInfo"]["name"], "edstem-mcp")

    def test_startup_rejects_a_plain_http_api_url(self) -> None:
        result = self.run_server("example-token", base_url="http://example.com/api")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("EDSTEM_BASE_URL must use HTTPS", " ".join(result.stderr.split()))


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_lifespan_uses_defaults_and_closes_client(self) -> None:
        from edstem_mcp.server import lifespan, mcp

        with patch.dict(os.environ, {"EDSTEM_TOKEN": "example-token"}, clear=True):
            async with lifespan(mcp) as client:
                self.assertEqual(
                    str(client._http.base_url), "https://au.edstem.org/api/"
                )
                self.assertEqual(client._http.timeout.read, 15)
                self.assertFalse(client._http.is_closed)
            self.assertTrue(client._http.is_closed)

    async def test_client_sends_bearer_token_with_read_only_get(self) -> None:
        from edstem_mcp.config import Settings
        from edstem_mcp.edstem.client import EdStemClient

        def respond(request: httpx2.Request) -> httpx2.Response:
            self.assertEqual(request.method, "GET")
            self.assertEqual(str(request.url), "https://example.com/api/user?limit=2")
            self.assertEqual(request.headers["Authorization"], "Bearer example-token")
            return httpx2.Response(200, json={"courses": []})

        with patch.dict(
            os.environ,
            {
                "EDSTEM_TOKEN": "example-token",
                "EDSTEM_BASE_URL": "https://example.com/api",
            },
            clear=True,
        ):
            async with EdStemClient.open(
                Settings(), transport=httpx2.MockTransport(respond)
            ) as client:
                self.assertEqual(
                    await client.get_json("user", params={"limit": 2}), {"courses": []}
                )

    async def test_client_distinguishes_auth_not_found_and_upstream_errors(
        self,
    ) -> None:
        from edstem_mcp.config import Settings
        from edstem_mcp.edstem.client import EdStemClient
        from edstem_mcp.errors import AuthError, NotFoundError, UpstreamError

        cases = (
            (httpx2.Response(401), AuthError),
            (httpx2.Response(403), AuthError),
            (httpx2.Response(302, headers={"Location": "/au/login"}), AuthError),
            (
                httpx2.Response(200, text="<!doctype html><html>Sign in</html>"),
                AuthError,
            ),
            (httpx2.Response(404), NotFoundError),
            (httpx2.Response(500, text="<html>Server error</html>"), UpstreamError),
            (
                httpx2.Response(
                    200, text="<html>Service temporarily unavailable</html>"
                ),
                UpstreamError,
            ),
            (httpx2.Response(200, text="invalid JSON"), UpstreamError),
        )
        with patch.dict(os.environ, {"EDSTEM_TOKEN": "example-token"}, clear=True):
            for response, expected_error in cases:
                with self.subTest(
                    status=response.status_code, error=expected_error.__name__
                ):
                    transport = httpx2.MockTransport(
                        lambda request, response=response: response
                    )
                    async with EdStemClient.open(
                        Settings(), transport=transport
                    ) as client:
                        with self.assertRaises(expected_error):
                            await client.get_json("user")

    async def test_rate_limited_get_retries_and_returns_the_payload(self) -> None:
        from edstem_mcp.config import Settings
        from edstem_mcp.edstem.client import EdStemClient

        responses = iter(
            (
                httpx2.Response(429, headers={"Retry-After": "0"}),
                httpx2.Response(200, json={"courses": []}),
            )
        )
        transport = httpx2.MockTransport(lambda request: next(responses))
        with patch.dict(os.environ, {"EDSTEM_TOKEN": "example-token"}, clear=True):
            async with EdStemClient.open(Settings(), transport=transport) as client:
                self.assertEqual(await client.get_json("user"), {"courses": []})
