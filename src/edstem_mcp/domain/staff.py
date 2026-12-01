from typing import Literal

StaffRole = Literal["lecturer", "tutor"]

_STAFF_ROLES: dict[str, StaffRole] = {
    "admin": "lecturer",
    "instructor": "lecturer",
    "lecturer": "lecturer",
    "staff": "tutor",
    "tutor": "tutor",
    "ta": "tutor",
}


def staff_role(course_role: str | None) -> StaffRole | None:
    return _STAFF_ROLES.get(course_role.strip().casefold()) if course_role else None
