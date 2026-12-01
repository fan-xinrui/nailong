from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import AuditLog, PendingReminder, Reminder, User
from ..schemas import ReminderIn, ReminderOut, ReminderUpdate

router = APIRouter(prefix="/api/v1/reminders", tags=["提醒"])


def _to_out(r: Reminder) -> ReminderOut:
    return ReminderOut(
        id=r.id,
        title=r.title,
        remind_at=r.remind_at,
        repeat_rule=r.repeat_rule,
        status=r.status,
        note=r.note,
    )


@router.post("", response_model=ReminderOut, status_code=status.HTTP_201_CREATED)
def create_reminder(
    payload: ReminderIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    r = Reminder(
        user_id=user.id,
        title=payload.title,
        remind_at=payload.remind_at,
        repeat_rule=payload.repeat_rule,
        note=payload.note,
        status="confirmed",
    )
    db.add(r)
    db.add(AuditLog(user_id=user.id, action="reminder.create", target_type="reminder", target_id=r.id))
    db.commit()
    db.refresh(r)
    return _to_out(r)


@router.get("", response_model=list[ReminderOut])
def list_reminders(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = select(Reminder).where(Reminder.user_id == user.id)
    if status_filter:
        q = q.where(Reminder.status == status_filter)
    q = q.order_by(Reminder.remind_at).limit(limit)
    return [_to_out(r) for r in db.scalars(q).all()]


@router.patch("/{reminder_id}", response_model=ReminderOut)
def update_reminder(
    reminder_id: str,
    payload: ReminderUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    r = db.get(Reminder, reminder_id)
    if not r or r.user_id != user.id:
        raise HTTPException(status_code=404, detail="提醒不存在")
    if payload.title is not None:
        r.title = payload.title
    if payload.remind_at is not None:
        r.remind_at = payload.remind_at
    if payload.status is not None:
        if payload.status not in ("confirmed", "done", "cancelled"):
            raise HTTPException(status_code=400, detail="无效的状态")
        r.status = payload.status
    db.add(AuditLog(user_id=user.id, action="reminder.update", target_type="reminder", target_id=r.id))
    db.commit()
    db.refresh(r)
    return _to_out(r)


@router.delete("/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reminder(
    reminder_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    r = db.get(Reminder, reminder_id)
    if not r or r.user_id != user.id:
        raise HTTPException(status_code=404, detail="提醒不存在")
    db.add(AuditLog(user_id=user.id, action="reminder.delete", target_type="reminder", target_id=r.id))
    db.delete(r)
    db.commit()


@router.post("/confirm", response_model=ReminderOut)
def confirm_draft(
    draft_id: str = Query(description="待确认草案 ID"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """事务确认草案：校验未消费 -> 写提醒 -> 标记草案消费 + 审计，失败全回滚。"""
    draft = db.get(PendingReminder, draft_id)
    if not draft or draft.user_id != user.id:
        raise HTTPException(status_code=404, detail="草案不存在")
    if draft.consumed:
        raise HTTPException(status_code=409, detail="该草案已确认过")

    # 幂等：同标题+时间已存在则直接返回，不重复新增
    existing = db.scalar(
        select(Reminder).where(
            Reminder.user_id == user.id,
            Reminder.title == draft.title,
            Reminder.remind_at == draft.remind_at,
        )
    )
    if existing:
        draft.consumed = True
        db.commit()
        return _to_out(existing)

    r = Reminder(
        user_id=user.id,
        title=draft.title,
        remind_at=draft.remind_at,
        repeat_rule=draft.repeat_rule,
        status="confirmed",
    )
    db.add(r)
    db.flush()
    draft.consumed = True
    db.add(AuditLog(user_id=user.id, action="reminder.confirm", target_type="reminder", target_id=r.id))
    db.commit()
    db.refresh(r)
    return _to_out(r)
