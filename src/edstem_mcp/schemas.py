from typing import Literal

from pydantic import BaseModel, PositiveInt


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
