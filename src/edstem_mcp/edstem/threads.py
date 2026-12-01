from collections.abc import AsyncIterator, Iterator
from typing import TypeVar

from pydantic import BaseModel, NonNegativeInt, PositiveInt, ValidationError

from edstem_mcp.edstem.client import EdStemClient
from edstem_mcp.errors import UpstreamError

_PAGE_SIZE = 100
_Model = TypeVar("_Model", bound=BaseModel)


class _Author(BaseModel):
    course_role: str | None = None


class _CourseUser(_Author):
    id: PositiveInt


class ThreadHeader(BaseModel):
    id: PositiveInt
    course_id: PositiveInt
    number: PositiveInt
    user_id: NonNegativeInt | None = None
    user: _Author | None = None
    is_pinned: bool
    deleted_at: str | None = None
    created_at: str | None = None
    view_count: NonNegativeInt | None = None
    reply_count: NonNegativeInt | None = None


class Reply(BaseModel):
    id: PositiveInt
    document: str | None
    content: str | None = None
    comments: list["Reply"] | None = None


class ThreadDetail(ThreadHeader):
    title: str
    document: str
    star_count: NonNegativeInt
    vote_count: NonNegativeInt
    answers: list[Reply] | None = None
    comments: list[Reply] | None = None


class _ThreadPage(BaseModel):
    threads: list[ThreadHeader]
    users: list[_CourseUser] | None = None
    next_offset: NonNegativeInt | None = None
    has_more: bool | None = None


class _DetailPage(BaseModel):
    thread: ThreadDetail
    users: list[_CourseUser] | None = None
    next_offset: NonNegativeInt | None = None
    has_more: bool | None = None


def _parse(model: type[_Model], payload: object, description: str) -> _Model:
    try:
        return model.model_validate(payload, strict=True)
    except ValidationError as exc:
        raise UpstreamError(f"EdStem returned invalid {description} data.") from exc


def _roles(users: list[_CourseUser] | None) -> dict[int, str]:
    return {user.id: user.course_role for user in users or [] if user.course_role}


def _role(thread: ThreadHeader, roles: dict[int, str]) -> str | None:
    if thread.user_id is not None and thread.user_id in roles:
        return roles[thread.user_id]
    return thread.user.course_role if thread.user else None


async def iter_course_threads(
    client: EdStemClient, course_id: int
) -> AsyncIterator[tuple[ThreadHeader, str | None]]:
    offset = 0
    seen_ids: set[int] = set()
    seen_pages: set[tuple[int, ...]] = set()
    while True:
        payload = await client.get_json(
            f"courses/{course_id}/threads",
            params={"limit": _PAGE_SIZE, "offset": offset, "sort": "new"},
        )
        if isinstance(payload, list):
            payload = {"threads": payload}
        page = _parse(_ThreadPage, payload, "thread list")
        page_ids = tuple(item.id for item in page.threads)
        if page_ids in seen_pages:
            raise UpstreamError(
                "EdStem repeated a thread page before the end of the course."
            )
        seen_pages.add(page_ids)

        roles = _roles(page.users)
        for thread in page.threads:
            if thread.course_id != course_id:
                raise UpstreamError("EdStem returned a thread from a different course.")
            if thread.id not in seen_ids:
                seen_ids.add(thread.id)
                yield thread, _role(thread, roles)

        if page.next_offset is not None:
            if page.next_offset <= offset:
                raise UpstreamError("EdStem returned a non-advancing thread offset.")
            offset = page.next_offset
        elif not page.threads or page.has_more is False:
            if page.has_more:
                raise UpstreamError("EdStem reported more threads without a next page.")
            return
        else:
            offset += len(page.threads)


def _merge_replies(first: list[Reply], next_page: list[Reply]) -> list[Reply]:
    merged = {reply.id: reply for reply in first}
    for reply in next_page:
        previous = merged.get(reply.id)
        if previous is not None:
            reply = reply.model_copy(
                update={
                    "document": previous.document
                    if reply.document is None
                    else reply.document,
                    "content": previous.content
                    if reply.content is None
                    else reply.content,
                    "comments": _merge_replies(
                        previous.comments or [], reply.comments or []
                    ),
                }
            )
        merged[reply.id] = reply
    return list(merged.values())


def _reply_ids(replies: list[Reply]) -> Iterator[int]:
    for reply in replies:
        yield reply.id
        yield from _reply_ids(reply.comments or [])


async def get_thread(
    client: EdStemClient, header: ThreadHeader
) -> tuple[ThreadDetail, str | None]:
    path = f"threads/{header.id}"
    offset: int | None = None
    detail: ThreadDetail | None = None
    role = None
    answers: list[Reply] = []
    comments: list[Reply] = []
    while True:
        params = {"offset": offset} if offset is not None else None
        payload = await client.get_json(path, params=params)
        if isinstance(payload, dict) and "thread" not in payload and "id" in payload:
            payload = {**payload, "thread": payload}
        page = _parse(_DetailPage, payload, "thread detail")
        thread = page.thread
        if (thread.id, thread.course_id, thread.number) != (
            header.id,
            header.course_id,
            header.number,
        ):
            raise UpstreamError("EdStem returned details for a different thread.")
        if detail is None:
            detail = thread
        else:
            supplemental = {}
            for name in ("created_at", "view_count", "reply_count"):
                value = getattr(thread, name)
                if getattr(detail, name) is None and value is not None:
                    supplemental[name] = value
            if supplemental:
                detail = detail.model_copy(update=supplemental)
        role = role or _role(thread, _roles(page.users))
        answers = _merge_replies(answers, thread.answers or [])
        comments = _merge_replies(comments, thread.comments or [])
        if page.next_offset is None:
            if page.has_more:
                raise UpstreamError(
                    "EdStem reported more replies without a next offset."
                )
            expected_count = detail.reply_count
            if expected_count is None:
                expected_count = header.reply_count
            if (
                expected_count
                and len(set(_reply_ids(answers + comments))) < expected_count
            ):
                raise UpstreamError(
                    "EdStem returned fewer replies than its reported reply count."
                )
            return detail.model_copy(
                update={"answers": answers, "comments": comments}
            ), role
        if page.next_offset <= (offset or 0):
            raise UpstreamError("EdStem returned a non-advancing reply offset.")
        offset = page.next_offset
