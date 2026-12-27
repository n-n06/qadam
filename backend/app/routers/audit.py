"""Review log for approvers (US14). Read-only on purpose: no endpoint changes or deletes an entry."""
from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..db import get_session
from ..models import DraftAudit, Meeting, User
from ..schemas import AuditOut
from ..scope import current_team_id
from ..security import require
from ..serializers import audit_out

router = APIRouter(prefix="/api/audit", tags=["review"])


@router.get("", response_model=list[AuditOut])
def list_audit(
    session: Session = Depends(get_session),
    _: User = Depends(require("audit.read")),
    team_id: int = Depends(current_team_id),
):
    entries = session.exec(
        select(DraftAudit)
        .join(Meeting, Meeting.id == DraftAudit.meeting_id)
        .where(Meeting.team_id == team_id)
        .order_by(DraftAudit.id.desc())
    ).all()
    return [audit_out(session, e) for e in entries]
