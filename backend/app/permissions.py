"""Role-based access control (F7). The only place that says which role may do what.

Roles are cumulative: lead can do everything a member can, admin everything a lead can.
Ownership rules ("a member may edit tasks assigned to them") live next to the endpoints that need them
and are expressed with the `*_own` permissions below.
"""
from typing import Literal

Role = Literal["admin", "lead", "member"]
ROLES: tuple[Role, ...] = ("admin", "lead", "member")
ROLE_LABEL = {"admin": "Администратор", "lead": "Руководитель", "member": "Участник"}

_MEMBER = {
    "users.read",
    "meetings.read",
    "meetings.create",
    "meetings.manage_own",  # upload audio / transcript, reprocess, end the call - for meetings you created
    "calls.join",
    "drafts.read",
    "tasks.read",
    "tasks.create",
    "tasks.update_own",  # tasks assigned to you or created by you (including which sprint they are in)
    "sprints.read",
}
_LEAD = _MEMBER | {
    "meetings.manage",  # same as above, for any meeting
    "drafts.review",  # edit / approve / reject AI drafts (F6)
    "audit.read",  # the log of those decisions (US14)
    "tasks.update",  # any task
    "tasks.prioritize",  # set a task's priority, i.e. the order of the backlog (F1)
    "sprints.manage",  # create, edit, delete sprints
    "team.manage_own",  # see the join code of their own team, issue a new one, remove people from it
}
_ADMIN = _LEAD | {
    "users.manage",  # create users, change roles, deactivate, reset passwords
    "teams.manage",  # create, rename and delete teams; look at any team's data (scope.py)
}

PERMISSIONS: dict[str, frozenset[str]] = {
    "member": frozenset(_MEMBER),
    "lead": frozenset(_LEAD),
    "admin": frozenset(_ADMIN),
}


def permissions_for(role: str) -> frozenset[str]:
    return PERMISSIONS.get(role, frozenset())


def has_permission(role: str, permission: str) -> bool:
    return permission in permissions_for(role)
