import re
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user
from ..models import AuditLog, ChatSession, Message, PendingReminder, User
from ..schemas import ChatIn

router = APIRouter(prefix="/api/v1/chat", tags=["对话"])

# 简单的中文时间解析（演示用，生产可替换为 LLM 抽取）
_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
              "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11, "十二": 12}


def _hour_from(token: str) -> int | None:
    if token.isdigit():
        return int(token)
    if token in _CN_DIGITS:
        return _CN_DIGITS[token]
    if token.startswith("十"):
        return 10 + _CN_DIGITS.get(token[1:], 0)
    return None


def _next_day_at(hour: int) -> datetime:
    now = datetime.now()
    return (now + timedelta(days=1)).replace(hour=hour, minute=0, second=0, microsecond=0)


def _today_at(hour: int) -> datetime:
    now = datetime.now()
    target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target


def _resolve_time(text: str) -> datetime | None:
    """从文本中解析出具体时间，支持中文/阿拉伯数字、今天/明天、上午/下午。"""
    num = r"(\d{1,2}|[零一二两三四五六七八九十]+)"
    # 顺序：更具体的在前
    patterns = [
        (rf"明天下午{num}点", "next", 12),
        (rf"明天上午{num}点", "next", 0),
        (rf"明早{num}点", "next", 0),
        (rf"明天{num}点", "next", 0),
        (rf"今天下午{num}点", "today", 12),
        (rf"今天上午{num}点", "today", 0),
        (rf"今天{num}点", "today", 0),
        (rf"下午{num}点", "today", 12),
        (rf"上午{num}点", "today", 0),
        (rf"{num}点(?:提醒|钟)", "today", 0),
    ]
    for pattern, day, offset in patterns:
        m = re.search(pattern, text)
        if m:
            hour = _hour_from(m.group(1))
            if hour is None:
                continue
            hour = hour + offset
            if hour > 23:
                hour -= 12  # 例如 下午三点 -> 15
            hour = min(hour, 23)
            return _next_day_at(hour) if day == "next" else _today_at(hour)
    return None


def _extract_title(text: str) -> str | None:
    for verb in ("提醒我", "记得", "叫我"):
        m = re.search(rf"{verb}(.+?)(?:[，。,]|明天|今天|明早|下午|上午|[零一二两三四五六七八九十\d]+点|$)", text)
        if m and m.group(1).strip():
            title = m.group(1).strip()
            # 去掉开头残留的时间词
            title = re.sub(r"^(明天|今天|明早|下午|上午)+", "", title).strip()
            return title or None
    return None


def _parse_reminder(text: str) -> tuple[str, datetime] | None:
    """从自然语言中抽取标题与时间，返回 (title, remind_at)。"""
    title = _extract_title(text)
    if not title:
        return None
    when = _resolve_time(text) or (datetime.now() + timedelta(hours=1))
    return title, when


@router.post("")
def chat(
    payload: ChatIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # 会话：复用或新建
    session = db.get(ChatSession, payload.session_id) if payload.session_id else None
    if not session or session.user_id != user.id:
        session = ChatSession(user_id=user.id, title=payload.text[:20])
        db.add(session)
        db.flush()

    db.add(Message(session_id=session.id, role="user", content=payload.text))
    db.commit()

    text = payload.text.strip()
    # 确认意图
    if re.match(r"^(确认|好的|是的|确定|对)$", text):
        draft = db.scalar(
            select(PendingReminder).where(
                PendingReminder.user_id == user.id,
                PendingReminder.consumed.is_(False),
            ).order_by(PendingReminder.created_at.desc())
        )
        if draft:
            from .reminders import confirm_draft

            result = confirm_draft(draft_id=draft.id, db=db, user=user)
            db.add(Message(session_id=session.id, role="assistant", content="好的，已经帮你记下并设置提醒了。", intent="confirm", action_status="completed"))
            db.commit()
            return {
                "intent": "confirm_reminder",
                "reply": "好的，已经帮你记下并设置提醒了。",
                "action_status": "completed",
                "confirmation_required": False,
                "data": {"reminder": result.model_dump(mode="json")},
                "session_id": session.id,
            }

    # 提醒意图
    parsed = _parse_reminder(text)
    if parsed:
        title, when = parsed
        draft = PendingReminder(
            user_id=user.id,
            session_id=session.id,
            title=title,
            remind_at=when,
        )
        db.add(draft)
        db.commit()
        reply = f"我记下了：{title}，时间定在 {when.strftime('%Y-%m-%d %H:%M')}。需要我到点提醒你吗？回复“确认”就可以。"
        db.add(Message(session_id=session.id, role="assistant", content=reply, intent="create_reminder", action_status="needs_confirmation"))
        db.commit()
        return {
            "intent": "create_reminder",
            "reply": reply,
            "action_status": "needs_confirmation",
            "confirmation_required": True,
            "data": {
                "title": title,
                "remind_at": when.strftime("%Y-%m-%d %H:%M:%S"),
                "draft_id": draft.id,
            },
            "session_id": session.id,
        }

    # 情绪/普通陪伴
    if re.search(r"睡不好|孤独|难过|闷|不开心|累|想哭", text):
        reply = "我听到了，最近确实不容易。要不要我帮你把想做的事记成一件小事，到时候提醒你？"
        intent = "emotion_support"
    else:
        reply = "我在呢，你想聊点什么？也可以直接说'明天下午三点提醒我买药'。"
        intent = "chat"
    db.add(Message(session_id=session.id, role="assistant", content=reply, intent=intent, action_status="no_action"))
    db.commit()
    return {
        "intent": intent,
        "reply": reply,
        "action_status": "no_action",
        "confirmation_required": False,
        "data": {},
        "session_id": session.id,
    }
