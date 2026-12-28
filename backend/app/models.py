from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    """Naive UTC (SQLite drops tzinfo anyway); the UI treats API datetimes as UTC."""
    return datetime.now(timezone.utc)


class Team(SQLModel, table=True):
    """A team and its own meetings, drafts, tasks, sprints and review log. Teams never see each other's data."""

    __tablename__ = "teams"
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    # 12 random digits. Whoever has it joins the team (POST /api/teams/join); leads can issue a new one.
    code: Optional[str] = Field(default=None, index=True, unique=True)
    created_at: datetime = Field(default_factory=utcnow)


class User(SQLModel, table=True):
    __tablename__ = "users"
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    role: str = "member"  # admin | lead | member, see permissions.py (F7)
    # The team the person works in. Every lead and member has one; an admin may have none (scope.py).
    team_id: Optional[int] = Field(default=None, foreign_key="teams.id", index=True)
    # Admins only: the team whose data they are looking at, chosen in the header. None = their own team.
    viewing_team_id: Optional[int] = Field(default=None, foreign_key="teams.id")
    email: Optional[str] = Field(default=None, index=True, unique=True)  # stored lower-cased
    password_hash: Optional[str] = None  # None = cannot log in
    is_active: bool = True
    created_at: Optional[datetime] = Field(default_factory=utcnow)
    # When the person agreed to the processing of their data while registering (Law 94-V, Art. 7-8).
    # None for accounts an admin created: their consent is collected on paper (docs/DATA_PROTECTION.md).
    consented_at: Optional[datetime] = None


class RefreshToken(SQLModel, table=True):
    """Server side of the refresh cookie: only the SHA-256 of the token is stored. Rotated on every use."""

    __tablename__ = "refresh_tokens"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    token_hash: str = Field(index=True, unique=True)
    created_at: datetime = Field(default_factory=utcnow)
    expires_at: datetime
    revoked_at: Optional[datetime] = None


class Meeting(SQLModel, table=True):
    __tablename__ = "meetings"
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    team_id: Optional[int] = Field(default=None, foreign_key="teams.id", index=True)  # set on create, see scope.py
    created_at: datetime = Field(default_factory=utcnow)
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    # scheduled -> live -> processing -> ready | failed
    status: str = "scheduled"
    created_by_id: Optional[int] = Field(default=None, foreign_key="users.id")
    room_name: str = ""
    egress_id: Optional[str] = None
    audio_path: Optional[str] = None
    transcribed_at: Optional[datetime] = None  # the audio is deleted some days after this, see services/retention.py
    duration_sec: Optional[int] = None
    summary: str = ""
    skipped_note: str = ""
    error: str = ""


class Segment(SQLModel, table=True):
    __tablename__ = "segments"
    id: Optional[int] = Field(default=None, primary_key=True)
    meeting_id: int = Field(foreign_key="meetings.id", index=True)
    start_sec: float = 0
    speaker: Optional[str] = None
    text: str


class DraftTask(SQLModel, table=True):
    """AI proposal. Lives only in the review queue until a human approves it (F6)."""

    __tablename__ = "draft_tasks"
    id: Optional[int] = Field(default=None, primary_key=True)
    meeting_id: int = Field(foreign_key="meetings.id", index=True)
    title: str
    description: str = ""
    acceptance_criteria: list = Field(default_factory=list, sa_column=Column(JSON))
    assignee_id: Optional[int] = Field(default=None, foreign_key="users.id")  # None = "not specified" (F5 AC2)
    due_text: Optional[str] = None  # None = "not specified"
    due_date: Optional[date] = None  # resolved calendar date, None if the wording was vague
    # Never set by the AI: the reviewer may change it before approving, the task inherits it.
    priority: str = "medium"  # high | medium | low
    source_quote: str = ""
    status: str = "pending"  # pending | approved | rejected
    reviewer_id: Optional[int] = Field(default=None, foreign_key="users.id")
    reviewed_by_id: Optional[int] = Field(default=None, foreign_key="users.id")
    reviewed_at: Optional[datetime] = None
    task_id: Optional[int] = None


class DraftAudit(SQLModel, table=True):
    """Who edited, approved or rejected an AI proposal, and what changed (US14). Rows are only ever added."""

    __tablename__ = "draft_audit"
    id: Optional[int] = Field(default=None, primary_key=True)
    # Not a foreign key: reprocessing a meeting deletes its pending drafts, the log has to outlive them.
    # For the same reason the title is copied here.
    draft_id: int
    draft_title: str
    meeting_id: int = Field(foreign_key="meetings.id")
    task_id: Optional[int] = Field(default=None, foreign_key="tasks.id")  # the task an approval created
    actor_id: int = Field(foreign_key="users.id")
    action: str  # edit | approve | reject
    changes: list = Field(default_factory=list, sa_column=Column(JSON))  # [{"field", "old", "new"}]
    created_at: datetime = Field(default_factory=utcnow)


class Sprint(SQLModel, table=True):
    """A planning period (F2). Sprints never overlap, so a date belongs to at most one of them."""

    __tablename__ = "sprints"
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    team_id: Optional[int] = Field(default=None, foreign_key="teams.id", index=True)  # sprints never overlap within a team
    goal: str = ""
    start_date: date
    end_date: date  # inclusive
    created_by_id: Optional[int] = Field(default=None, foreign_key="users.id")
    created_at: datetime = Field(default_factory=utcnow)


class Task(SQLModel, table=True):
    """Backlog / board task. Only created by an approved draft or by hand."""

    __tablename__ = "tasks"
    id: Optional[int] = Field(default=None, primary_key=True)
    number: int = Field(index=True, unique=True)  # shown as QAD-<number>; one numbering for all teams
    team_id: Optional[int] = Field(default=None, foreign_key="teams.id", index=True)
    title: str
    description: str = ""
    acceptance_criteria: list = Field(default_factory=list, sa_column=Column(JSON))
    assignee_id: Optional[int] = Field(default=None, foreign_key="users.id")
    due_text: Optional[str] = None
    due_date: Optional[date] = None
    status: str = "todo"  # todo | in_progress | done
    # The backlog is ordered high -> medium -> low, then newest first. Only a lead or admin changes it (F1).
    priority: str = "medium"  # high | medium | low
    sprint_id: Optional[int] = Field(default=None, foreign_key="sprints.id", index=True)  # None = unplanned
    origin_meeting_id: Optional[int] = Field(default=None, foreign_key="meetings.id")
    origin_quote: str = ""
    # The result of the work: a Google Doc, a GitHub pull request, a Figma file. http(s) only (routers/tasks.py).
    deliverable_url: Optional[str] = None
    created_by_id: Optional[int] = Field(default=None, foreign_key="users.id")
    created_at: datetime = Field(default_factory=utcnow)


class TaskEvent(SQLModel, table=True):
    """Activity history (F3)."""

    __tablename__ = "task_events"
    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: int = Field(foreign_key="tasks.id", index=True)
    actor_id: Optional[int] = Field(default=None, foreign_key="users.id")
    text: str
    created_at: datetime = Field(default_factory=utcnow)
