import os
import unittest
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, tzinfo
from functools import partial
from unittest.mock import patch
from zoneinfo import ZoneInfo

import httpx2
from mcp.client import Client

from edstem_mcp.edstem.client import EdStemClient
from edstem_mcp.server import mcp


class NewYearClock(datetime):
    @classmethod
    def now(cls, tz: tzinfo | None = None) -> datetime:
        instant = datetime(2026, 12, 31, 13, tzinfo=UTC)
        return instant.astimezone(tz)


def enrolment(
    course_id: int,
    code: str,
    name: str,
    year: int | str | None,
    *,
    status: str = "active",
    session: str = "Semester 2",
    deleted_at: str | None = None,
) -> dict[str, object]:
    course = {
        "id": course_id,
        "code": code,
        "name": name,
        "session": session,
        "status": status,
    }
    if year is not None:
        course["year"] = year
    return {
        "course": course,
        "role": {"course_id": course_id, "role": "student", "deleted_at": deleted_at},
    }


@asynccontextmanager
async def connect(response: httpx2.Response) -> AsyncIterator[Client]:
    def respond(request: httpx2.Request) -> httpx2.Response:
        if (
            request.method != "GET"
            or str(request.url) != "https://au.edstem.org/api/user"
        ):
            raise AssertionError(
                f"Unexpected enrolment request: {request.method} {request.url}"
            )
        if request.headers["Authorization"] != "Bearer example-token":
            raise AssertionError("Expected the configured EdStem bearer token")
        return response

    open_client = partial(EdStemClient.open, transport=httpx2.MockTransport(respond))
    with (
        patch.dict(os.environ, {"EDSTEM_TOKEN": "example-token"}, clear=True),
        patch.object(EdStemClient, "open", open_client),
    ):
        async with Client(mcp, mode="legacy", read_timeout_seconds=5) as client:
            yield client


class CourseLookupTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_schema_exposes_only_optional_query(self) -> None:
        async with connect(httpx2.Response(200, json={"courses": []})) as client:
            listing = await client.list_tools()
        tool = next(
            (item for item in listing.tools if item.name == "edstem_list_courses"), None
        )
        assert tool is not None, "The course lookup tool was not registered"
        self.assertEqual(set(tool.input_schema["properties"]), {"query"})
        self.assertEqual(tool.input_schema.get("required", []), [])
        self.assertIn("current chat", tool.description or "")

    async def test_only_active_current_year_enrolments_are_returned(self) -> None:
        year = datetime.now(ZoneInfo("Australia/Sydney")).year
        response = httpx2.Response(
            200,
            json={
                "courses": [
                    enrolment(10, "INFO1113", "Object-Oriented Programming", str(year)),
                    enrolment(
                        11, "MATH1064", "Discrete Mathematics", year, status="archived"
                    ),
                    enrolment(12, "INFO1113", "Object-Oriented Programming", year - 1),
                    enrolment(13, "INFO1113", "Object-Oriented Programming", None),
                    enrolment(14, "INFO1113", "Object-Oriented Programming", ""),
                    enrolment(
                        15,
                        "INFO1113",
                        "Object-Oriented Programming",
                        year,
                        deleted_at="2026-07-01T00:00:00Z",
                    ),
                ]
            },
        )
        async with connect(response) as client:
            result = await client.call_tool("edstem_list_courses")
        self.assertFalse(result.is_error, result.content)
        self.assertEqual(
            result.structured_content,
            {
                "courses": [
                    {
                        "course_id": 10,
                        "code": "INFO1113",
                        "name": "Object-Oriented Programming",
                        "year": year,
                        "session": "Semester 2",
                        "status": "active",
                        "role": "student",
                    }
                ]
            },
        )

    async def test_query_matches_code_or_name_case_insensitively(self) -> None:
        year = datetime.now(ZoneInfo("Australia/Sydney")).year
        response = httpx2.Response(
            200,
            json={
                "courses": [
                    enrolment(10, "INFO1113", "Object-Oriented Programming", year),
                    enrolment(20, "DATA1001", "Foundations of Data Science", year),
                ]
            },
        )
        async with connect(response) as client:
            for query, expected_ids in (
                ("info111", [10]),
                ("DATA science", [20]),
                ("missing", []),
            ):
                with self.subTest(query=query):
                    result = await client.call_tool(
                        "edstem_list_courses", {"query": query}
                    )
                    self.assertFalse(result.is_error, result.content)
                    assert result.structured_content is not None
                    self.assertEqual(
                        [
                            course["course_id"]
                            for course in result.structured_content["courses"]
                        ],
                        expected_ids,
                    )

    async def test_calendar_year_rolls_over_at_sydney_midnight(self) -> None:
        response = httpx2.Response(
            200,
            json={
                "courses": [
                    enrolment(10, "INFO1113", "Programming", 2026),
                    enrolment(20, "INFO1113", "Programming", 2027),
                ]
            },
        )
        with patch("edstem_mcp.tools.courses.datetime", NewYearClock):
            async with connect(response) as client:
                result = await client.call_tool("edstem_list_courses")
        self.assertFalse(result.is_error, result.content)
        assert result.structured_content is not None
        self.assertEqual(
            [course["course_id"] for course in result.structured_content["courses"]],
            [20],
        )

    async def test_auth_and_malformed_api_payloads_are_explicit_errors(self) -> None:
        for response, message in (
            (httpx2.Response(401), "EDSTEM_TOKEN"),
            (httpx2.Response(400, json={"code": "bad_token"}), "EDSTEM_TOKEN"),
            (httpx2.Response(400, json={"code": "bad_request"}), "HTTP 400"),
            (
                httpx2.Response(302, headers={"Location": "https://edstem.org/"}),
                "EDSTEM_BASE_URL",
            ),
            (httpx2.Response(200, json={"unrelated": []}), "invalid enrolment data"),
        ):
            with self.subTest(status=response.status_code):
                async with connect(response) as client:
                    result = await client.call_tool("edstem_list_courses")
                self.assertTrue(result.is_error)
                self.assertIn(message, str(result.content))
                self.assertIsNone(result.structured_content)

    async def test_lookup_rejects_removed_status_argument(self) -> None:
        async with connect(httpx2.Response(200, json={"courses": []})) as client:
            result = await client.call_tool(
                "edstem_list_courses", {"status": "archived"}
            )
        self.assertTrue(result.is_error)
        self.assertIn("only accepts", str(result.content))
