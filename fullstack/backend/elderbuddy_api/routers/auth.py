from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import RefreshToken, Role, User
from ..schemas import LoginIn, MessageOut, RefreshIn, RegisterIn, TokenPair, UserOut
from ..security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["认证"])


def _issue_tokens(db: Session, user: User) -> TokenPair:
    access, expires_in = create_access_token(user.id, user.role.value)
    refresh, expires_at = create_refresh_token(user.id)
    db.add(RefreshToken(token=refresh, user_id=user.id, expires_at=expires_at))
    db.commit()
    return TokenPair(
        access_token=access,
        refresh_token=refresh,
        expires_in=expires_in,
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    exists = db.scalar(select(User).where(User.phone == payload.phone))
    if exists:
        raise HTTPException(status_code=409, detail="该手机号已注册")
    user = User(
        phone=payload.phone,
        display_name=payload.display_name,
        hashed_password=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenPair)
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.phone == payload.phone))
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="手机号或密码错误")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="用户已禁用")
    return _issue_tokens(db, user)


@router.post("/refresh", response_model=TokenPair)
def refresh(payload: RefreshIn, db: Session = Depends(get_db)):
    token_payload = decode_token(payload.refresh_token, "refresh")
    if not token_payload:
        raise HTTPException(status_code=401, detail="刷新令牌无效或已过期")
    record = db.scalar(select(RefreshToken).where(RefreshToken.token == payload.refresh_token))
    if not record or record.revoked:
        raise HTTPException(status_code=401, detail="刷新令牌已撤销")
    if record.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="刷新令牌已过期")
    user = db.get(User, token_payload.get("sub"))
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="用户不存在或已禁用")
    record.revoked = True  # 轮换：旧刷新令牌作废
    db.commit()
    return _issue_tokens(db, user)


@router.post("/logout", response_model=MessageOut)
def logout(
    payload: RefreshIn,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    record = db.scalar(select(RefreshToken).where(RefreshToken.token == payload.refresh_token))
    if record:
        record.revoked = True
        db.commit()
    return MessageOut(message="已退出登录")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
