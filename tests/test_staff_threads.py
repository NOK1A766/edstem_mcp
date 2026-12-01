import os
import unittest
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from functools import partial
from unittest.mock import patch

import httpx2
from mcp.client import Client

from edstem_mcp.edstem.client import EdStemClient
from edstem_mcp.server import mcp

COURSE_PATH = "/api/courses/42/threads"
ORIGINAL_POST = "  First line\n\nUnicode: λ\tlast line  \n"


def thread(thread_id: int, number: int, **fields: object) -> dict[str, object]:
    return {
        "id": thread_id,
        "number": number,
        "course_id": 42,
        "user_id": thread_id + 1000,
        "is_pinned": False,
        **fields,
    }


def detail(thread_id: int, number: int, **fields: object) -> dict[str, object]:
    return {
        "title": f"Thread {number}",
        "document": ORIGINAL_POST,
        "star_count": 2,
        "vote_count": 9,
        "reply_count": 0,
        "answers": [],
        "comments": [],
        **thread(thread_id, number, **fields),
    }


@asynccontextmanager
async def connect(
    respond: Callable[[httpx2.Request], httpx2.Response],
) -> AsyncIterator[Client]:
    transport = httpx2.MockTransport(respond)
    with (
        patch.dict(os.environ, {"EDSTEM_TOKEN": "example-token"}, clear=True),
        patch.object(
            EdStemClient, "open", partial(EdStemClient.open, transport=transport)
        ),
    ):
        async with Client(mcp, mode="legacy", read_timeout_seconds=5) as client:
            yield client


class StaffThreadsTests(unittest.IsolatedAsyncioTestCase):
    async def test_staff_tool_schema_requires_one_positive_course_id(self) -> None:
        def respond(request: httpx2.Request) -> httpx2.Response:
            self.fail(f"Invalid input made a request: {request.url}")

        async with connect(respond) as client:
            tools = await client.list_tools()
            tool = next(
                (item for item in tools.tools if item.name == "edstem_staff_threads"),
                None,
            )
            assert tool is not None, "Staff tool is missing"
            self.assertEqual(set(tool.input_schema["properties"]), {"course_id"})
            self.assertEqual(tool.input_schema["required"], ["course_id"])
            self.assertIn("current chat", tool.description or "")
            for arguments in (
                {},
                {"course_id": 0},
                {"course_id": True},
                {"course_id": "42"},
                {"course_id": 42, "days": 7},
            ):
                with self.subTest(arguments=arguments):
                    invalid = await client.call_tool("edstem_staff_threads", arguments)
                    self.assertTrue(invalid.is_error)

    async def test_all_pages_and_nested_replies_preserve_ed_content(self) -> None:
        requests: list[tuple[str, str | None]] = []

        def respond(request: httpx2.Request) -> httpx2.Response:
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.headers["Authorization"], "Bearer example-token")
            path = request.url.path
            offset = request.url.params.get("offset")
            requests.append((path, offset))
            match path, offset:
                case ("/api/courses/42/threads", "0"):
                    return httpx2.Response(
                        200,
                        json={
                            "threads": [
                                thread(510, 10, user={"course_role": "tutor"}),
                                thread(
                                    511,
                                    11,
                                    user={"course_role": "lecturer"},
                                    is_pinned=True,
                                ),
                                thread(512, 12, user={"course_role": "student"}),
                            ],
                        },
                    )
                case ("/api/courses/42/threads", "3"):
                    return httpx2.Response(
                        200,
                        json={
                            "threads": [
                                thread(501, 1, created_at="2019-01-01T00:00:00Z"),
                                thread(502, 2, deleted_at="2020-01-01T00:00:00Z"),
                                thread(510, 10, user={"course_role": "tutor"}),
                            ],
                            "users": [{"id": 1501, "course_role": "admin"}],
                            "has_more": False,
                        },
                    )
                case ("/api/threads/510", None):
                    return httpx2.Response(
                        200,
                        json={
                            "thread": detail(
                                510,
                                10,
                                reply_count=4,
                                answers=[
                                    {
                                        "id": 81,
                                        "document": "Answer  ",
                                        "content": "<document><paragraph>Answer  </paragraph></document>",
                                        "comments": [
                                            {"id": 82, "document": "Nested reply\n"},
                                        ],
                                    }
                                ],
                            ),
                            "next_offset": 2,
                        },
                    )
                case ("/api/threads/510", "2"):
                    return httpx2.Response(
                        200,
                        json={
                            "thread": detail(
                                510,
                                10,
                                reply_count=4,
                                answers=[
                                    {
                                        "id": 81,
                                        "document": None,
                                        "comments": [
                                            {
                                                "id": 84,
                                                "document": "Second nested reply",
                                            },
                                        ],
                                    }
                                ],
                                comments=[{"id": 83, "document": "Last reply"}],
                            ),
                        },
                    )
                case ("/api/threads/501", None):
                    return httpx2.Response(200, json={"thread": detail(501, 1)})
                case _:
                    self.fail(f"Unexpected request: {request.url}")

        async with connect(respond) as client:
            result = await client.call_tool("edstem_staff_threads", {"course_id": 42})
        self.assertFalse(result.is_error, result.content)
        assert result.structured_content is not None
        threads = result.structured_content["threads"]
        self.assertEqual([item["thread_number"] for item in threads], [10, 1])
        self.assertEqual(
            [item["author_role"] for item in threads], ["tutor", "lecturer"]
        )
        self.assertEqual(threads[0]["original_post"], ORIGINAL_POST)
        self.assertEqual((threads[0]["star_count"], threads[0]["like_count"]), (2, 9))
        replies = threads[0]["replies"]
        self.assertEqual(
            [(item["kind"], item["document"]) for item in replies],
            [
                ("answer", "Answer  "),
                ("comment", "Last reply"),
            ],
        )
        self.assertEqual(
            [item["document"] for item in replies[0]["replies"]],
            ["Nested reply\n", "Second nested reply"],
        )
        self.assertEqual(
            replies[0]["content"],
            "<document><paragraph>Answer  </paragraph></document>",
        )
        self.assertIn(("/api/threads/510", "2"), requests)

    async def test_missing_list_role_is_resolved_from_thread_course_role(self) -> None:
        def respond(request: httpx2.Request) -> httpx2.Response:
            if request.url.path == COURSE_PATH:
                return httpx2.Response(
                    200,
                    json={
                        "threads": [
                            thread(501, 1, is_anonymous=True, user_id=None),
                            thread(502, 2),
                        ],
                        "has_more": False,
                    },
                )
            if request.url.path == "/api/threads/501":
                return httpx2.Response(
                    200,
                    json={
                        "thread": detail(501, 1),
                        "users": [
                            {"id": 1501, "role": "student", "course_role": "staff"}
                        ],
                    },
                )
            if request.url.path == "/api/threads/502":
                return httpx2.Response(
                    200,
                    json={
                        "thread": detail(502, 2),
                        "users": [
                            {"id": 1502, "role": "admin", "course_role": "student"}
                        ],
                    },
                )
            self.fail(f"Unexpected request: {request.url}")

        async with connect(respond) as client:
            result = await client.call_tool("edstem_staff_threads", {"course_id": 42})
        self.assertFalse(result.is_error, result.content)
        assert result.structured_content is not None
        threads = result.structured_content["threads"]
        self.assertEqual(
            [(item["thread_number"], item["author_role"]) for item in threads],
            [(1, "tutor")],
        )

    async def test_missing_reply_page_is_an_error(self) -> None:
        def respond(request: httpx2.Request) -> httpx2.Response:
            if request.url.path == COURSE_PATH:
                return httpx2.Response(
                    200,
                    json={
                        "threads": [thread(501, 1, user={"course_role": "lecturer"})],
                        "has_more": False,
                    },
                )
            if request.url.path == "/api/threads/501":
                return httpx2.Response(
                    200,
                    json={"thread": detail(501, 1, reply_count=3), "has_more": True},
                )
            self.fail(f"Unexpected request: {request.url}")

        async with connect(respond) as client:
            result = await client.call_tool("edstem_staff_threads", {"course_id": 42})
        self.assertTrue(result.is_error)
        self.assertIn("more replies without a next offset", str(result.content))

    async def test_visible_reply_tree_can_differ_from_the_reported_count(self) -> None:
        def respond(request: httpx2.Request) -> httpx2.Response:
            if request.url.path == COURSE_PATH:
                return httpx2.Response(
                    200,
                    json={
                        "threads": [
                            thread(501, 1, user={"course_role": "lecturer"}),
                        ],
                        "has_more": False,
                    },
                )
            if request.url.path == "/api/threads/501":
                return httpx2.Response(
                    200,
                    json={
                        "thread": detail(
                            501,
                            1,
                            reply_count=3,
                            answers=None,
                            comments=[{"id": 10, "document": "The only visible reply"}],
                        )
                    },
                )
            self.fail(f"Unexpected request: {request.url}")

        async with connect(respond) as client:
            result = await client.call_tool("edstem_staff_threads", {"course_id": 42})
        self.assertFalse(result.is_error, result.content)
        assert result.structured_content is not None
        replies = result.structured_content["threads"][0]["replies"]
        self.assertEqual(
            [reply["document"] for reply in replies], ["The only visible reply"]
        )

    async def test_missing_reply_collections_still_fail(self) -> None:
        def respond(request: httpx2.Request) -> httpx2.Response:
            if request.url.path == COURSE_PATH:
                return httpx2.Response(
                    200,
                    json={
                        "threads": [thread(501, 1, user={"course_role": "lecturer"})],
                        "has_more": False,
                    },
                )
            if request.url.path == "/api/threads/501":
                payload = detail(501, 1, reply_count=1)
                del payload["answers"], payload["comments"]
                return httpx2.Response(200, json={"thread": payload})
            self.fail(f"Unexpected request: {request.url}")

        async with connect(respond) as client:
            result = await client.call_tool("edstem_staff_threads", {"course_id": 42})
        self.assertTrue(result.is_error)
        self.assertIn("omitted reply data", str(result.content))

    async def test_empty_missing_auth_and_malformed_results_are_explicit_errors(
        self,
    ) -> None:
        cases = [
            (httpx2.Response(200, json={"threads": []}), "No visible unpinned"),
            (httpx2.Response(404), "resource was not found"),
            (
                httpx2.Response(403, json={"code": "unknown"}),
                "course was not found or is inaccessible",
            ),
            (httpx2.Response(401), "rejected EDSTEM_TOKEN"),
            (httpx2.Response(200, json={"threads": [{"id": 3}]}), "invalid thread"),
        ]
        for response, message in cases:
            with self.subTest(message=message):
                async with connect(lambda _, response=response: response) as client:
                    result = await client.call_tool(
                        "edstem_staff_threads", {"course_id": 42}
                    )
                self.assertTrue(result.is_error)
                self.assertIn(message, str(result.content))
                self.assertIsNone(result.structured_content)
