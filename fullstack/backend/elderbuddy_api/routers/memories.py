from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_elder
from ..models import AuditLog, Memory, MemoryGrant, Role, User
from ..schemas import GrantIn, GrantOut, MemoryIn, MemoryOut

router = APIRouter(prefix="/api/v1/memories", tags=["记忆与授权"])


def _mem_out(m: Memory) -> MemoryOut:
    return MemoryOut(id=m.id, content=m.content, category=m.category, created_at=m.created_at)


@router.post("", response_model=MemoryOut, status_code=status.HTTP_201_CREATED)
def create_memory(
    payload: MemoryIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    m = Memory(user_id=user.id, content=payload.content, category=payload.category)
    db.add(m)
    db.add(AuditLog(user_id=user.id, action="memory.create", target_type="memory", target_id=m.id))
    db.commit()
    db.refresh(m)
    return _mem_out(m)


@router.get("", response_model=list[MemoryOut])
def list_my_memories(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = db.scalars(
        select(Memory).where(Memory.user_id == user.id, Memory.deleted_at.is_(None)).order_by(Memory.created_at.desc())
    ).all()
    # 查看记忆写审计（需求5：老人要知道系统记了什么）
    if rows:
        db.add(AuditLog(user_id=user.id, action="memory.view", detail=f"viewed {len(rows)} memories"))
        db.commit()
    return [_mem_out(m) for m in rows]


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(
    memory_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    m = db.get(Memory, memory_id)
    if not m or m.user_id != user.id:
        raise HTTPException(status_code=404, detail="记忆不存在")
    from datetime import datetime, timezone

    m.deleted_at = datetime.now(timezone.utc)
    db.add(AuditLog(user_id=user.id, action="memory.delete", target_type="memory", target_id=m.id))
    db.commit()


# ---------- 授权（仅老人可操作） ----------
@router.post("/grants", response_model=GrantOut, status_code=status.HTTP_201_CREATED)
def create_grant(
    payload: GrantIn,
    db: Session = Depends(get_db),
    elder: User = Depends(require_elder),
):
    if not payload.category and not payload.memory_id:
        raise HTTPException(status_code=400, detail="category 与 memory_id 至少提供一个")
    family = db.scalar(select(User).where(User.phone == payload.family_phone, User.role == Role.FAMILY))
    if not family:
        raise HTTPException(status_code=404, detail="家属账号不存在（请先让家属注册家属角色）")
    if payload.memory_id:
        m = db.get(Memory, payload.memory_id)
        if not m or m.user_id != elder.id:
            raise HTTPException(status_code=404, detail="记忆不存在")
    grant = MemoryGrant(
        elder_user_id=elder.id,
        family_user_id=family.id,
        category=payload.category,
        memory_id=payload.memory_id,
        enabled=payload.enabled,
    )
    db.add(grant)
    db.add(AuditLog(user_id=elder.id, action="grant.create", target_type="grant", detail=f"to {family.display_name}"))
    db.commit()
    db.refresh(grant)
    return GrantOut(
        id=grant.id,
        family_user_id=grant.family_user_id,
        category=grant.category,
        memory_id=grant.memory_id,
        enabled=grant.enabled,
    )


@router.get("/grants", response_model=list[GrantOut])
def list_grants(
    db: Session = Depends(get_db),
    elder: User = Depends(require_elder),
):
    rows = db.scalars(select(MemoryGrant).where(MemoryGrant.elder_user_id == elder.id)).all()
    return [
        GrantOut(
            id=g.id,
            family_user_id=g.family_user_id,
            category=g.category,
            memory_id=g.memory_id,
            enabled=g.enabled,
        )
        for g in rows
    ]


@router.delete("/grants/{grant_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_grant(
    grant_id: str,
    db: Session = Depends(get_db),
    elder: User = Depends(require_elder),
):
    g = db.get(MemoryGrant, grant_id)
    if not g or g.elder_user_id != elder.id:
        raise HTTPException(status_code=404, detail="授权不存在")
    db.add(AuditLog(user_id=elder.id, action="grant.revoke", target_type="grant", target_id=g.id))
    db.delete(g)
    db.commit()
