from datetime import UTC, datetime
from typing import Annotated, Literal

from mcp import CallToolRequest
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from edstem_mcp.domain.rank import rank_by_count
from edstem_mcp.domain.staff import staff_role
from edstem_mcp.domain.window import in_rolling_window
from edstem_mcp.edstem.client import EdStemClient
from edstem_mcp.edstem.threads import get_thread, iter_course_threads
from edstem_mcp.errors import AuthError, NoResults, NotFoundError, UpstreamError
from edstem_mcp.formatting import format_ranked_thread, format_thread
from edstem_mcp.schemas import (
    RankedThreadList,
    RankedThreadResult,
    RankMetric,
    ThreadList,
)

CourseId = Annotated[int, Field(gt=0, strict=True)]
ThreadContext = Context[EdStemClient, CallToolRequest]


def _validate_arguments(ctx: ThreadContext, *, windowed: bool = False) -> None:
    arguments = (ctx.request_context.params or {}).get("arguments")
    allowed = {"course_id", "days"} if windowed else {"course_id"}
    if isinstance(arguments, dict) and arguments.keys() - allowed:
        names = "course_id and days" if windowed else "course_id"
        raise ToolError(f"This tool only accepts {names}.")


async def _staff_threads(client: EdStemClient, course_id: int) -> ThreadList:
    results = []
    async for header, listed_role in iter_course_threads(client, course_id):
        if header.is_pinned or header.deleted_at is not None:
            continue
        if listed_role and not staff_role(listed_role):
            continue
        detail, detail_role = await get_thread(client, header)
        role = staff_role(detail_role or listed_role)
        if role and not detail.is_pinned and detail.deleted_at is None:
            results.append(format_thread(detail, role))
    if not results:
        raise NoResults(
            "No visible unpinned lecturer or tutor threads matched this course."
        )
    return ThreadList(threads=results)


def _inside_window(created_at: str | None, now: datetime, days: int) -> bool:
    if created_at is None:
        raise UpstreamError("EdStem returned a thread without its creation time.")
    try:
        return in_rolling_window(created_at, now=now, days=days)
    except ValueError as exc:
        raise UpstreamError("EdStem returned an invalid thread creation time.") from exc


async def _ranked_threads(
    ctx: ThreadContext, course_id: int, metric: RankMetric, *, days: int | None = None
) -> RankedThreadList:
    now = datetime.now(UTC)
    _validate_arguments(ctx, windowed=days is not None)
    client = ctx.request_context.lifespan_context
    results: list[tuple[int, RankedThreadResult]] = []
    try:
        async for header, listed_role in iter_course_threads(client, course_id):
            if header.deleted_at is not None:
                continue
            if (
                days is not None
                and header.created_at is not None
                and not _inside_window(header.created_at, now, days)
            ):
                continue

            detail, detail_role = await get_thread(client, header)
            if detail.deleted_at is not None:
                continue
            if days is not None and not _inside_window(
                detail.created_at or header.created_at, now, days
            ):
                continue

            role = detail_role or listed_role
            result = format_ranked_thread(detail, header, staff_role(role) or role)
            count: int | None = getattr(result, metric)
            if count is None:
                label = metric.replace("_", " ")
                raise UpstreamError(f"EdStem returned a thread with a missing {label}.")
            results.append((count, result))

        if not results:
            scope = f" in the last {days} days" if days is not None else ""
            raise NoResults(f"No visible threads matched this course{scope}.")
    except (AuthError, NoResults, NotFoundError, UpstreamError) as exc:
        raise ToolError(str(exc)) from exc

    ordered = rank_by_count(
        results, count_and_number=lambda entry: (entry[0], entry[1].thread_number)
    )
    return RankedThreadList(threads=[thread for _, thread in ordered])


def register_threads(mcp: MCPServer[EdStemClient]) -> None:
    @mcp.tool()
    async def edstem_staff_threads(
        ctx: ThreadContext,
        course_id: CourseId,
    ) -> ThreadList:
        """Return all visible unpinned lecturer and tutor threads across a course's history.

        Includes the displayed thread number, author role, verbatim original post,
        full replies, and separate counts for stars and likes. Present the original
        post and a short, clearly labelled summary based on the post and replies.

        Supply one confirmed course ID. If the user names a course or gives a code
        with no known ID, use edstem_list_courses to help find it and ask the user
        to confirm the ID before calling this tool. Reuse it within the current chat.
        """
        _validate_arguments(ctx)
        try:
            return await _staff_threads(ctx.request_context.lifespan_context, course_id)
        except (AuthError, NoResults, NotFoundError, UpstreamError) as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool()
    async def edstem_top_viewed_threads(
        ctx: ThreadContext, course_id: CourseId, days: Literal[7, 14, 30]
    ) -> RankedThreadList:
        """Rank threads created in the last 7, 14, or 30 rolling days by lifetime views.

        Return each thread's displayed number, author role when available, verbatim
        original post, full replies, and counts for views, stars, and likes.
        When presenting each result, show the original post and a clearly labelled
        summary based on the post and replies. Bold tutor-authored thread headings
        and include a **Tutor** label in each such heading. Preserve rank order.

        Supply one confirmed course ID. Use edstem_list_courses to help find an
        unknown ID by course name or code, then ask the user to confirm it before
        calling this tool. Reuse the confirmed ID within the current chat.
        """
        return await _ranked_threads(ctx, course_id, "view_count", days=days)

    @mcp.tool()
    async def edstem_top_replied_threads(
        ctx: ThreadContext, course_id: CourseId, days: Literal[3, 7, 14]
    ) -> RankedThreadList:
        """Rank threads created in the last 3, 7, or 14 rolling days by lifetime replies.

        Return each thread's displayed number, verbatim original post, full replies,
        and separate reply, star, and like counts. Present the original post and a
        clearly labelled summary based on the post and replies.

        Supply one confirmed course ID. Use edstem_list_courses to help find an
        unknown ID by course name or code, then ask the user to confirm it before
        calling this tool. Reuse the confirmed ID within the current chat.
        """
        return await _ranked_threads(ctx, course_id, "reply_count", days=days)

    @mcp.tool()
    async def edstem_top_rated_threads(
        ctx: ThreadContext, course_id: CourseId
    ) -> RankedThreadList:
        """Rank all visible threads across the course's full history by likes.

        Return each thread's displayed number, verbatim original post, full replies,
        and separate star and like counts. Present the original post and a clearly
        labelled summary based on the post and replies.

        Supply one confirmed course ID. Use edstem_list_courses to help find an
        unknown ID by course name or code, then ask the user to confirm it before
        calling this tool. Reuse the confirmed ID within the current chat.
        """
        return await _ranked_threads(ctx, course_id, "like_count")
