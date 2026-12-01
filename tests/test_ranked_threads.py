import unittest
from datetime import UTC, datetime, timedelta, tzinfo
from unittest.mock import patch

import httpx2
from test_staff_threads import COURSE_PATH, ORIGINAL_POST, connect, detail, thread

from edstem_mcp.domain.window import in_rolling_window

NOW = datetime(2026, 12, 1, 2, tzinfo=UTC)
VIEWED = "edstem_top_viewed_threads"
REPLIED = "edstem_top_replied_threads"
RATED = "edstem_top_rated_threads"


class FixedClock(datetime):
    @classmethod
    def now(cls, tz: tzinfo | None = None) -> datetime:
        return NOW.astimezone(tz)


class RollingWindowTests(unittest.TestCase):
    def test_supported_windows_count_elapsed_hours_across_offsets(self) -> None:
        end = datetime.fromisoformat("2026-10-04T14:00:00+11:00")
        prior_offset = datetime.fromisoformat("2026-10-01T13:00:00+10:00").tzinfo
        for days in (3, 7, 14, 30):
            with self.subTest(days=days):
                start = (end.astimezone(UTC) - timedelta(days=days)).astimezone(
                    prior_offset
                )
                self.assertTrue(
                    in_rolling_window(start.isoformat(), now=end, days=days)
                )
                self.assertFalse(
                    in_rolling_window(
                        (start - timedelta(microseconds=1)).isoformat(),
                        now=end,
                        days=days,
                    )
                )
                self.assertTrue(in_rolling_window(end.isoformat(), now=end, days=days))
                self.assertFalse(
                    in_rolling_window(
                        (end + timedelta(microseconds=1)).isoformat(),
                        now=end,
                        days=days,
                    )
                )


class RankedThreadsTests(unittest.IsolatedAsyncioTestCase):
    async def test_tool_schemas_and_rejected_arguments(self) -> None:
        def respond(request: httpx2.Request) -> httpx2.Response:
            self.fail(f"Invalid input contacted EdStem: {request.url}")

        async with connect(respond) as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            for name, days in (
                (VIEWED, [7, 14, 30]),
                (REPLIED, [3, 7, 14]),
                (RATED, []),
            ):
                with self.subTest(name=name):
                    tool = tools[name]
                    props = tool.input_schema["properties"]
                    expected = {"course_id", "days"} if days else {"course_id"}
                    self.assertEqual(set(props), expected)
                    self.assertEqual(set(tool.input_schema["required"]), expected)
                    if days:
                        self.assertEqual(props["days"]["enum"], days)
                    self.assertIn("current chat", tool.description or "")
            self.assertIn("**Tutor**", tools[VIEWED].description or "")
            self.assertIn("rank order", tools[VIEWED].description or "")
            for name, arguments in (
                (VIEWED, {"course_id": 42, "days": 3}),
                (VIEWED, {"course_id": 42}),
                (REPLIED, {"course_id": 42, "days": 30}),
                (RATED, {"course_id": 42, "days": 7}),
                (RATED, {"course_id": 42, "metric": "stars"}),
                (RATED, {"course_id": True}),
            ):
                with self.subTest(name=name, arguments=arguments):
                    self.assertTrue((await client.call_tool(name, arguments)).is_error)

    async def test_lifetime_counts_windows_ties_and_full_history(self) -> None:
        def created(days: int, *, before: int = 0) -> str:
            return (NOW - timedelta(days=days, microseconds=before)).isoformat()

        fixtures = {
            701: {
                "number": 10,
                "created_at": created(7),
                "view_count": 100,
                "reply_count": 2,
                "vote_count": 2,
            },
            702: {
                "number": 8,
                "created_at": created(3),
                "view_count": 100,
                "reply_count": 3,
                "vote_count": 1,
            },
            703: {
                "number": 12,
                "created_at": created(0),
                "view_count": 200,
                "reply_count": 1,
                "vote_count": 4,
            },
            704: {
                "number": 9,
                "created_at": created(7, before=1),
                "view_count": 999,
                "reply_count": 4,
                "vote_count": 3,
            },
            705: {
                "number": 2,
                "created_at": created(90),
                "view_count": 2000,
                "reply_count": 0,
                "vote_count": 50,
            },
            706: {
                "number": 13,
                "created_at": created(0, before=-1),
                "view_count": 3000,
                "reply_count": 0,
                "vote_count": 10,
            },
            707: {
                "number": 1,
                "created_at": created(0),
                "view_count": 3000,
                "reply_count": 0,
                "vote_count": 60,
                "deleted_at": created(0),
            },
        }
        detail_calls: list[int] = []

        def respond(request: httpx2.Request) -> httpx2.Response:
            self.assertEqual(request.method, "GET")
            if request.url.path == COURSE_PATH:
                offset = int(request.url.params["offset"])
                batch = list(fixtures.items())[offset : offset + 3]
                return httpx2.Response(
                    200,
                    json={
                        "threads": [
                            thread(thread_id, **fields, is_pinned=(thread_id == 702))
                            for thread_id, fields in batch
                        ]
                    },
                )
            thread_id = int(request.url.path.rsplit("/", 1)[-1])
            self.assertNotEqual(thread_id, 707)
            detail_calls.append(thread_id)
            fields = fixtures[thread_id]
            thread_detail = detail(
                thread_id,
                **fields,
                star_count=80 if thread_id == 702 else 0,
                comments=[
                    {"id": reply + 100, "document": "Reply\n"}
                    for reply in range(fields["reply_count"])
                ],
            )
            if thread_id == 701:
                # Ed can supply view counts and creation time on the list only.
                for key in ("view_count", "created_at"):
                    thread_detail.pop(key)
            if thread_id == 702:
                thread_detail.pop("reply_count")
            return httpx2.Response(
                200,
                json={
                    "thread": thread_detail,
                    "users": [
                        {
                            "id": thread_id + 1000,
                            "course_role": "tutor" if thread_id == 701 else "student",
                        }
                    ],
                },
            )

        with patch("edstem_mcp.tools.threads.datetime", FixedClock):
            async with connect(respond) as client:
                for tool, args, expected, detail_ids in (
                    (VIEWED, {"days": 7}, [12, 8, 10], [701, 702, 703]),
                    (REPLIED, {"days": 3}, [8, 12], [702, 703]),
                    (RATED, {}, [2, 13, 12, 9, 10, 8], list(range(701, 707))),
                ):
                    with self.subTest(tool=tool):
                        detail_calls.clear()
                        result = await client.call_tool(tool, {"course_id": 42, **args})
                        self.assertFalse(result.is_error, result.content)
                        assert result.structured_content is not None
                        threads = result.structured_content["threads"]
                        self.assertEqual(
                            [row["thread_number"] for row in threads], expected
                        )
                        self.assertCountEqual(detail_calls, detail_ids)
                        self.assertEqual(threads[0]["original_post"], ORIGINAL_POST)
                        if tool == VIEWED:
                            self.assertEqual(
                                [row["view_count"] for row in threads], [200, 100, 100]
                            )
                            self.assertEqual(threads[2]["author_role"], "tutor")
                            self.assertEqual(threads[2]["title"], "Thread 10")
                        if tool == REPLIED:
                            self.assertEqual(
                                [row["reply_count"] for row in threads], [3, 1]
                            )
                            self.assertEqual(
                                threads[0]["replies"][0]["document"], "Reply\n"
                            )
                        if tool == RATED:
                            self.assertEqual(threads[0]["like_count"], 50)
                            self.assertEqual(threads[-1]["star_count"], 80)

    async def test_no_matches_and_missing_metrics_are_explicit_errors(self) -> None:
        for records, message in (
            ([], "No visible threads"),
            ([thread(701, 10, created_at=NOW.isoformat())], "missing view count"),
        ):

            def respond(request: httpx2.Request, records=records) -> httpx2.Response:
                if request.url.path == COURSE_PATH:
                    return httpx2.Response(
                        200, json={"threads": records, "has_more": False}
                    )
                return httpx2.Response(
                    200, json={"thread": detail(701, 10, created_at=NOW.isoformat())}
                )

            with (
                self.subTest(message=message),
                patch("edstem_mcp.tools.threads.datetime", FixedClock),
            ):
                async with connect(respond) as client:
                    result = await client.call_tool(
                        VIEWED, {"course_id": 42, "days": 7}
                    )
                self.assertTrue(result.is_error)
                self.assertIn(message, str(result.content))

    async def test_ranking_uses_metadata_from_later_reply_pages(self) -> None:
        def respond(request: httpx2.Request) -> httpx2.Response:
            if request.url.path == COURSE_PATH:
                return httpx2.Response(
                    200, json={"threads": [thread(701, 10)], "has_more": False}
                )
            if request.url.params.get("offset") is None:
                initial = detail(701, 10)
                initial.pop("reply_count")
                return httpx2.Response(200, json={"thread": initial, "next_offset": 1})
            complete = detail(
                701,
                10,
                created_at=NOW.isoformat(),
                view_count=42,
                reply_count=1,
                comments=[{"id": 100, "document": "Complete reply"}],
            )
            return httpx2.Response(200, json={"thread": complete})

        with patch("edstem_mcp.tools.threads.datetime", FixedClock):
            async with connect(respond) as client:
                for tool, metric, count in (
                    (VIEWED, "view_count", 42),
                    (REPLIED, "reply_count", 1),
                ):
                    with self.subTest(tool=tool):
                        result = await client.call_tool(
                            tool, {"course_id": 42, "days": 7}
                        )
                        self.assertFalse(result.is_error, result.content)
                        assert result.structured_content is not None
                        self.assertEqual(
                            result.structured_content["threads"][0][metric], count
                        )
