from pydantic import BaseModel, PositiveInt, ValidationError

from edstem_mcp.edstem.client import EdStemClient
from edstem_mcp.errors import UpstreamError


class _Course(BaseModel):
    id: PositiveInt
    code: str
    name: str
    year: int | str | None = None
    session: str | None = None
    status: str


class _CourseRole(BaseModel):
    role: str
    deleted_at: str | None = None


class CourseEnrolment(BaseModel):
    course: _Course
    role: _CourseRole


class _UserResponse(BaseModel):
    courses: list[CourseEnrolment]


async def list_enrolments(client: EdStemClient) -> list[CourseEnrolment]:
    payload = await client.get_json("user")
    try:
        return _UserResponse.model_validate(payload, strict=True).courses
    except ValidationError as exc:
        raise UpstreamError("EdStem returned invalid enrolment data.") from exc
