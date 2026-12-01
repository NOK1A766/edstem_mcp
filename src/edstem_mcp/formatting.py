from typing import Literal

from edstem_mcp.edstem.threads import Reply, ThreadDetail, ThreadHeader
from edstem_mcp.schemas import RankedThreadResult, ThreadReply, ThreadResult


def _format_reply(reply: Reply, kind: Literal["answer", "comment"]) -> ThreadReply:
    return ThreadReply(
        id=reply.id,
        kind=kind,
        document=reply.document,
        content=reply.content,
        replies=[_format_reply(child, "comment") for child in reply.comments or []],
    )


def format_thread(thread: ThreadDetail, author_role: str | None) -> ThreadResult:
    return ThreadResult(
        thread_number=thread.number,
        title=thread.title,
        author_role=author_role,
        original_post=thread.document,
        star_count=thread.star_count,
        like_count=thread.vote_count,
        replies=[
            *(_format_reply(reply, "answer") for reply in thread.answers or []),
            *(_format_reply(reply, "comment") for reply in thread.comments or []),
        ],
    )


def format_ranked_thread(
    thread: ThreadDetail, header: ThreadHeader, author_role: str | None
) -> RankedThreadResult:
    return RankedThreadResult(
        **format_thread(thread, author_role).model_dump(),
        view_count=thread.view_count
        if thread.view_count is not None
        else header.view_count,
        reply_count=thread.reply_count
        if thread.reply_count is not None
        else header.reply_count,
    )
