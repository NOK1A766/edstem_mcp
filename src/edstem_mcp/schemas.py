from typing import Literal

from pydantic import BaseModel, NonNegativeInt, PositiveInt


class CourseSummary(BaseModel):
    course_id: PositiveInt
    code: str
    name: str
    year: int
    session: str | None
    status: Literal["active"]
    role: str


class CourseList(BaseModel):
    courses: list[CourseSummary]


class ThreadReply(BaseModel):
    id: PositiveInt
    kind: Literal["answer", "comment"]
    document: str | None
    content: str | None
    replies: list["ThreadReply"]


class ThreadResult(BaseModel):
    thread_number: PositiveInt
    title: str
    author_role: str | None
    original_post: str
    star_count: NonNegativeInt
    like_count: NonNegativeInt
    replies: list[ThreadReply]


class ThreadList(BaseModel):
    threads: list[ThreadResult]


RankMetric = Literal["view_count", "reply_count", "like_count"]


class RankedThreadResult(ThreadResult):
    view_count: NonNegativeInt | None
    reply_count: NonNegativeInt | None


class RankedThreadList(BaseModel):
    threads: list[RankedThreadResult]
