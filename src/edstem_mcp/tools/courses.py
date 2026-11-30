from datetime import datetime
from zoneinfo import ZoneInfo

from mcp import CallToolRequest
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from edstem_mcp.domain.courses import select_courses
from edstem_mcp.edstem.client import EdStemClient
from edstem_mcp.edstem.courses import list_enrolments
from edstem_mcp.errors import AuthError, NotFoundError, UpstreamError
from edstem_mcp.schemas import CourseList

_SYDNEY = ZoneInfo("Australia/Sydney")


def register_courses(mcp: MCPServer[EdStemClient]) -> None:
    @mcp.tool()
    async def edstem_list_courses(
        ctx: Context[EdStemClient, CallToolRequest], query: str | None = None
    ) -> CourseList:
        """List active enrolments from the current Sydney calendar year and their course IDs.

        Use query to match a course code or name by case-insensitive substring. If the
        user names a course or gives its code without a known ID, ask them to confirm
        the course ID before calling a thread tool. Show the matching offerings if
        they need help identifying the ID. Reuse confirmed mappings in the current chat.
        """
        arguments = (ctx.request_context.params or {}).get("arguments")
        if isinstance(arguments, dict) and arguments.keys() - {"query"}:
            raise ToolError(
                "edstem_list_courses only accepts the optional query argument."
            )
        year = datetime.now(_SYDNEY).year
        try:
            enrolments = await list_enrolments(ctx.request_context.lifespan_context)
        except (AuthError, NotFoundError, UpstreamError) as exc:
            raise ToolError(str(exc)) from exc
        return select_courses(enrolments, year=year, query=query)
