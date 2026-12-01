from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_family
from ..models import AuditLog, Memory, MemoryGrant, Reminder, User
from ..schemas import MemoryOut, ReminderOut

router = APIRouter(prefix="/api/v1/family", tags=["家属协同"])


def _require_linked_elder(elder_phone: str, family_id: str, db: Session) -> str:
    """家属必须持有对目标老人的有效授权，否则拒绝（防越权）。"""
    elder = db.scalar(select(User).where(User.phone == elder_phone, User.role == "elder"))
    if not elder:
        raise HTTPException(status_code=404, detail="老人账号不存在")
    has_grant = db.scalar(
        select(MemoryGrant).where(
            MemoryGrant.elder_user_id == elder.id,
            MemoryGrant.family_user_id == family_id,
            MemoryGrant.enabled.is_(True),
        )
    )
    if not has_grant:
        raise HTTPException(status_code=403, detail="未获该老人授权，无法查看")
    return elder.id


@router.get("/elders/{elder_phone}/memories", response_model=list[MemoryOut])
def view_authorized_memories(
    elder_phone: str,
    db: Session = Depends(get_db),
    family: User = Depends(require_family),
):
    elder_id = _require_linked_elder(elder_phone, family.id, db)
    # 取该家属被授权的单条记忆 + 授权类别下的记忆
    grants = db.scalars(
        select(MemoryGrant).where(
            MemoryGrant.elder_user_id == elder_id,
            MemoryGrant.family_user_id == family.id,
            MemoryGrant.enabled.is_(True),
        )
    ).all()
    mem_ids = {g.memory_id for g in grants if g.memory_id}
    categories = {g.category for g in grants if g.category}

    q = select(Memory).where(Memory.user_id == elder_id, Memory.deleted_at.is_(None))
    conditions = []
    if mem_ids:
        conditions.append(Memory.id.in_(mem_ids))
    if categories:
        conditions.append(Memory.category.in_(categories))
    from sqlalchemy import or_

    if conditions:
        q = q.where(or_(*conditions))
    else:
        return []  # 只有授权关系但无具体范围 -> 看不到内容
    rows = db.scalars(q).all()
    db.add(AuditLog(user_id=family.id, action="family.view_memories", detail=f"elder={elder_id}"))
    db.commit()
    return [
        MemoryOut(id=m.id, content=m.content, category=m.category, created_at=m.created_at)
        for m in rows
    ]


@router.get("/elders/{elder_phone}/reminders", response_model=list[ReminderOut])
def view_reminders(
    elder_phone: str,
    db: Session = Depends(get_db),
    family: User = Depends(require_family),
):
    """家属在被授权范围内可查看老人提醒（用于'家人知道你平安'）。"""
    elder_id = _require_linked_elder(elder_phone, family.id, db)
    rows = db.scalars(
        select(Reminder).where(Reminder.user_id == elder_id).order_by(Reminder.remind_at)
    ).all()
    db.add(AuditLog(user_id=family.id, action="family.view_reminders", detail=f"elder={elder_id}"))
    db.commit()
    return [
        ReminderOut(
            id=r.id,
            title=r.title,
            remind_at=r.remind_at,
            repeat_rule=r.repeat_rule,
            status=r.status,
            note=r.note,
        )
        for r in rows
    ]
