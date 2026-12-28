from datetime import date, datetime
from typing import Annotated, Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, computed_field

from .models import utcnow
from .permissions import Role

TaskStatus = Literal["todo", "in_progress", "done"]
TaskPriority = Literal["high", "medium", "low"]
SprintState = Literal["planned", "active", "finished"]


# ------------------------------------------------------------------ teams
TeamName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class TeamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


class TeamAdminOut(TeamOut):
    created_at: datetime
    members: int = 0
    meetings: int = 0
    tasks: int = 0
    code: Optional[str] = None  # only for the team's leads and for admins (permission team.manage_own)


class TeamIn(BaseModel):
    name: TeamName


class JoinIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)  # digits; spaces and dashes are ignored


# ------------------------------------------------------------------ auth / users
class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class RegisterIn(BaseModel):
    """Self-registration. Any address is accepted; the form warns if it is not a university one (@kbtu.kz)."""

    name: PersonName
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    consent: bool = False  # must be true: consent to the processing of personal data (Law 94-V, Art. 7-8)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    """Public profile: what every team member may see about a colleague."""

    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    role: str
    is_active: bool = True
    team_id: Optional[int] = None


class UserAdminOut(UserOut):
    email: Optional[str]
    created_at: Optional[datetime]


class MeOut(UserAdminOut):
    permissions: list[str]
    # The team whose data this session works with: one's own team, or for an admin the one picked in the header.
    team: Optional[TeamOut] = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: MeOut


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: Role = "member"
    team_id: Optional[int] = None  # not sent = the team the admin is looking at; null = no team yet


class UserUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    email: Optional[EmailStr] = None
    role: Optional[Role] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)
    team_id: Optional[int] = None  # move to another team; null = out of every team (they can join one by code)


class SegmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    start_sec: float
    speaker: Optional[str]
    text: str


class DraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    meeting_id: int
    title: str
    description: str
    acceptance_criteria: list[str]
    assignee_id: Optional[int]
    due_text: Optional[str]
    due_date: Optional[date] = None
    priority: str = "medium"
    source_quote: str
    status: str
    reviewer_id: Optional[int]
    meeting_title: str = ""
    meeting_date: Optional[datetime] = None
    meeting_skipped_note: str = ""


class DraftPatch(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    acceptance_criteria: Optional[list[str]] = None
    assignee_id: Optional[int] = None
    due_text: Optional[str] = None
    due_date: Optional[date] = None
    priority: Optional[TaskPriority] = None


class AuditChange(BaseModel):
    field: str
    old: Any = None
    new: Any = None


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    action: Literal["edit", "approve", "reject"]
    actor_id: int
    created_at: datetime
    draft_id: int
    draft_title: str
    meeting_id: int
    meeting_title: str = ""
    task_id: Optional[int]
    changes: list[AuditChange]


class MeetingCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class MeetingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    created_at: datetime
    status: str
    created_by_id: Optional[int] = None
    summary: str
    skipped_note: str
    error: str
    duration_sec: Optional[int]
    room_name: str
    recording: bool = False
    pending_drafts: int = 0


class MeetingDetail(MeetingOut):
    segments: list[SegmentOut] = []
    drafts: list[DraftOut] = []


class TranscriptIn(BaseModel):
    text: str = Field(min_length=1)


# ------------------------------------------------------------------ sprints
SprintName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
SprintGoal = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class SprintCreate(BaseModel):
    name: SprintName
    goal: SprintGoal = ""
    start_date: date
    end_date: date


class SprintPatch(BaseModel):
    name: Optional[SprintName] = None
    goal: Optional[SprintGoal] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class SprintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    goal: str
    start_date: date
    end_date: date

    @computed_field
    @property
    def state(self) -> SprintState:
        today = utcnow().date()
        if today < self.start_date:
            return "planned"
        return "active" if today <= self.end_date else "finished"


# ------------------------------------------------------------------ tasks
class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = ""
    assignee_id: Optional[int] = None
    due_text: Optional[str] = None
    sprint_id: Optional[int] = None
    priority: TaskPriority = "medium"  # anything else needs tasks.prioritize


class TaskPatch(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[TaskStatus] = None
    assignee_id: Optional[int] = None
    due_text: Optional[str] = None
    sprint_id: Optional[int] = None  # null = take the task out of its sprint
    priority: Optional[TaskPriority] = None
    deliverable_url: Optional[str] = None  # "" or null = no link


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    actor_id: Optional[int]
    text: str
    created_at: datetime


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    number: int
    title: str
    description: str
    acceptance_criteria: list[str]
    assignee_id: Optional[int]
    due_text: Optional[str]
    due_date: Optional[date] = None
    status: str
    priority: str = "medium"
    origin_meeting_id: Optional[int]
    origin_quote: str
    deliverable_url: Optional[str] = None
    created_by_id: Optional[int] = None
    created_at: datetime
    origin_meeting_title: Optional[str] = None
    origin_meeting_date: Optional[datetime] = None
    sprint_id: Optional[int] = None
    sprint_name: Optional[str] = None
    # Only a proposal (services/sprints.py): the task joins the sprint when a person accepts it.
    suggested_sprint_id: Optional[int] = None
    suggested_sprint_name: Optional[str] = None

    @computed_field
    @property
    def key(self) -> str:
        return f"QAD-{self.number}"


class TaskDetail(TaskOut):
    events: list[EventOut] = []
