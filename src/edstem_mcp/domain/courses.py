from collections.abc import Iterable

from edstem_mcp.edstem.courses import CourseEnrolment
from edstem_mcp.schemas import CourseList, CourseSummary


def select_courses(
    enrolments: Iterable[CourseEnrolment], *, year: int, query: str | None = None
) -> CourseList:
    search = (query or "").casefold()
    year_text = str(year)
    courses = []
    for enrolment in enrolments:
        course = enrolment.course
        if course.status != "active" or str(course.year) != year_text:
            continue
        if enrolment.role.deleted_at is not None:
            continue
        if (
            search not in course.code.casefold()
            and search not in course.name.casefold()
        ):
            continue
        courses.append(
            CourseSummary(
                course_id=course.id,
                code=course.code,
                name=course.name,
                year=year,
                session=course.session,
                status="active",
                role=enrolment.role.role,
            )
        )
    return CourseList(courses=courses)
