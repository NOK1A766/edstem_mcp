from typing import Annotated

from mcp import CallToolRequest
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from edstem_mcp.domain.staff import staff_role
from edstem_mcp.edstem.client import EdStemClient
from edstem_mcp.edstem.threads import get_thread, iter_course_threads
from edstem_mcp.errors import AuthError, NoResults, NotFoundError, UpstreamError
from edstem_mcp.formatting import format_thread
from edstem_mcp.schemas import ThreadList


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


def register_threads(mcp: MCPServer[EdStemClient]) -> None:
    @mcp.tool()
    async def edstem_staff_threads(
        ctx: Context[EdStemClient, CallToolRequest],
        course_id: Annotated[int, Field(gt=0, strict=True)],
    ) -> ThreadList:
        """Return all visible unpinned lecturer and tutor threads across a course's history.

        Includes the displayed thread number, author role, verbatim original post,
        full replies, and separate counts for stars and likes. Present the original
        post and a short, clearly labelled summary based on the post and replies.

        Supply one confirmed course ID. If the user names a course or gives a code
        with no known ID, use edstem_list_courses to help find it and ask the user
        to confirm the ID before calling this tool. Reuse it within the current chat.
        """
        arguments = (ctx.request_context.params or {}).get("arguments")
        if isinstance(arguments, dict) and arguments.keys() - {"course_id"}:
            raise ToolError("edstem_staff_threads only accepts course_id.")
        try:
            return await _staff_threads(ctx.request_context.lifespan_context, course_id)
        except (AuthError, NoResults, NotFoundError, UpstreamError) as exc:
            raise ToolError(str(exc)) from exc
