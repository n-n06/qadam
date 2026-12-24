"""Review log for approvers (US14). Read-only on purpose: no endpoint changes or deletes an entry."""
from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..db import get_session
from ..models import DraftAudit, User
from ..schemas import AuditOut
from ..security import require
from ..serializers import audit_out

router = APIRouter(prefix="/api/audit", tags=["review"])


@router.get("", response_model=list[AuditOut])
def list_audit(session: Session = Depends(get_session), _: User = Depends(require("audit.read"))):
    entries = session.exec(select(DraftAudit).order_by(DraftAudit.id.desc())).all()
    return [audit_out(session, e) for e in entries]
