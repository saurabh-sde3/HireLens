from sqlalchemy.orm import Session

from app.models import AuditLog


def audit(db: Session, action: str, *, workspace_id=None, user_id=None, entity_type: str = "",
          entity_id="", meta: dict | None = None) -> None:
    db.add(AuditLog(action=action, workspace_id=workspace_id, user_id=user_id,
                    entity_type=entity_type, entity_id=str(entity_id or ""), meta=meta or {}))
