"""对话路由：调用 Agent 理解意图，模型只负责理解，不直接写库。

安全闭环：
1. 用户说提醒 -> Agent 判断为 create_reminder -> 只存 pending 草案
2. 用户回复确认 -> 走 confirm_draft 事务写库（写提醒 + 消费草案 + 审计日志）
"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent import decide, resolve_time
from ..database import get_db
from ..deps import get_current_user
from ..models import ChatSession, Message, PendingReminder, User
from ..schemas import ChatIn

router = APIRouter(prefix="/api/v1/chat", tags=["对话"])


def _parse_when(value: str | None, text: str) -> datetime:
    """模型/本地引擎给的时间统一兜底，避免异常字符串导致 500。"""
    if value:
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return parsed.replace(tzinfo=None)
        except ValueError:
            pass
    return resolve_time(text) or (datetime.now() + timedelta(hours=1))


@router.post("")
def chat(
    payload: ChatIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # 会话：复用或新建（严格按用户隔离）
    session = db.get(ChatSession, payload.session_id) if payload.session_id else None
    if not session or session.user_id != user.id:
        session = ChatSession(user_id=user.id, title=payload.text[:20])
        db.add(session)
        db.flush()

    db.add(Message(session_id=session.id, role="user", content=payload.text))
    db.commit()

    # 取最近历史给 Agent 做上下文（含角色和内容）
    history = [
        {"role": m.role, "content": m.content}
        for m in db.scalars(
            select(Message)
            .where(Message.session_id == session.id)
            .order_by(Message.created_at.desc())
            .limit(6)
        )
    ][::-1]

    decision = decide(payload.text.strip(), history)

    # 确认意图：只消费该用户未使用的草案，事务写库由 confirm_draft 负责
    if decision.intent == "confirm":
        draft = db.scalar(
            select(PendingReminder).where(
                PendingReminder.user_id == user.id,
                PendingReminder.consumed.is_(False),
            ).order_by(PendingReminder.created_at.desc())
        )
        if draft:
            from .reminders import confirm_draft

            result = confirm_draft(draft_id=draft.id, db=db, user=user)
            db.add(Message(
                session_id=session.id, role="assistant",
                content=decision.reply, intent="confirm",
                action_status="completed",
            ))
            db.commit()
            return {
                "intent": "confirm_reminder",
                "reply": decision.reply,
                "action_status": "completed",
                "confirmation_required": False,
                "data": {"reminder": result.model_dump(mode="json")},
                "session_id": session.id,
                "engine": decision.engine,
            }
        decision.reply = "当前没有待确认的提醒哦。你也可以直接说“明天下午三点提醒我买药”。"

    # 创建提醒意图：只存草案，绝不直接写正式提醒表
    if decision.intent == "create_reminder" and decision.title:
        when = _parse_when(decision.remind_at, payload.text)
        draft = PendingReminder(
            user_id=user.id,
            session_id=session.id,
            title=decision.title,
            remind_at=when,
        )
        db.add(draft)
        db.commit()
        # 若模型给的回复没带草案提示，补一句引导确认
        reply = decision.reply
        if "确认" not in reply:
            reply += " 回复“确认”就可以。"
        db.add(Message(
            session_id=session.id, role="assistant", content=reply,
            intent="create_reminder", action_status="needs_confirmation",
        ))
        db.commit()
        return {
            "intent": "create_reminder",
            "reply": reply,
            "action_status": "needs_confirmation",
            "confirmation_required": True,
            "data": {
                "title": decision.title,
                "remind_at": when.strftime("%Y-%m-%d %H:%M:%S"),
                "draft_id": draft.id,
            },
            "session_id": session.id,
            "engine": decision.engine,
        }

    # 情绪陪伴 / 普通聊天
    db.add(Message(
        session_id=session.id, role="assistant", content=decision.reply,
        intent=decision.intent, action_status="no_action",
    ))
    db.commit()
    return {
        "intent": decision.intent,
        "reply": decision.reply,
        "action_status": "no_action",
        "confirmation_required": False,
        "data": {},
        "session_id": session.id,
        "engine": decision.engine,
    }
