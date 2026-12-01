"""Agent 理解层：大模型优先 + 本地规则降级。

设计原则（安全底线）：
- Agent 只输出「意图 + 数据」，绝不直接操作数据库。
- 写库必须经过 chat 路由的「用户确认 -> 事务写库」流程。
- 大模型不可用时自动降级到本地引擎，保证服务永远可用。
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

import httpx
from pydantic import BaseModel

from .config import settings

# ---------------- 结构化输出定义 ----------------


class AgentDecision(BaseModel):
    intent: str = "chat"
    reply: str = ""
    title: str | None = None
    remind_at: str | None = None
    needs_confirmation: bool = False
    engine: str = "local"  # llm / local


# ---------------- 本地时间解析（增强版） ----------------

_CN_DIGITS = {
    "零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11, "十二": 12,
}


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
    return (now + timedelta(days=1)).replace(
        hour=hour, minute=0, second=0, microsecond=0
    )


def _today_at(hour: int) -> datetime:
    now = datetime.now()
    target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target


def resolve_time(text: str) -> datetime | None:
    """从自然语言解析时间：今天/明天/后天 + 上午/下午/晚上 + 中文或数字小时。"""
    num = r"(\d{1,2}|[零一二两三四五六七八九十]+)"
    patterns = [
        (rf"后天下午{num}点", 2, 12), (rf"后天上午{num}点", 2, 0),
        (rf"后天晚上{num}点", 2, 12), (rf"后天{num}点", 2, 0),
        (rf"明天下午{num}点", 1, 12), (rf"明天上午{num}点", 1, 0),
        (rf"明晚{num}点", 1, 12), (rf"明早{num}点", 1, 0),
        (rf"明天晚上{num}点", 1, 12), (rf"明天{num}点", 1, 0),
        (rf"今天下午{num}点", 0, 12), (rf"今天上午{num}点", 0, 0),
        (rf"今天晚上{num}点", 0, 12), (rf"今晚{num}点", 0, 12),
        (rf"今天{num}点", 0, 0),
        (rf"下午{num}点", 0, 12), (rf"上午{num}点", 0, 0),
        (rf"晚上{num}点", 0, 12), (rf"{num}点(?:提醒|钟)", 0, 0),
    ]
    for pattern, day_offset, hour_offset in patterns:
        m = re.search(pattern, text)
        if m:
            hour = _hour_from(m.group(1))
            if hour is None:
                continue
            hour += hour_offset
            if hour > 23:
                hour -= 12
            hour = min(hour, 23)
            return (
                (datetime.now() + timedelta(days=day_offset)).replace(
                    hour=hour, minute=0, second=0, microsecond=0
                )
                if day_offset
                else _today_at(hour)
            )
    return None


def extract_title(text: str) -> str | None:
    for verb in ("提醒我", "记得", "叫我", "别忘了"):
        idx = text.find(verb)
        if idx == -1:
            continue
        rest = text[idx + len(verb):]
        # 先剥掉开头的时间词，再截到标点或句尾
        rest = re.sub(
            r"^(?:明天|今天|后天|明早|明晚|今晚|下午|上午|晚上|明早|"
            r"[零一二两三四五六七八九十\d]+点)+",
            "",
            rest,
        )
        title = re.split(r"[，。,；;]", rest, maxsplit=1)[0].strip()
        return title or None
    return None


def normalize_remind_at(value, text: str) -> str:
    """把模型返回的时间统一成可入库的 YYYY-MM-DD HH:MM:SS，异常输入全部兜底。"""
    if value:
        raw = str(value).strip().replace("Z", "+00:00")
        parsed = None
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y年%m月%d日 %H:%M"):
                try:
                    parsed = datetime.strptime(raw, fmt)
                    break
                except ValueError:
                    continue
        if parsed is None:
            parsed = resolve_time(raw) or resolve_time(text)
        if parsed is not None:
            if parsed.tzinfo is not None:
                parsed = parsed.replace(tzinfo=None)
            return parsed.strftime("%Y-%m-%dT%H:%M:%S")
    fallback = resolve_time(text) or (datetime.now() + timedelta(hours=1))
    return fallback.strftime("%Y-%m-%dT%H:%M:%S")


# ---------------- 本地规则引擎 ----------------

_CONFIRM_WORDS = ("确认", "好的", "是的", "确定", "对", "嗯", "行", "可以")
_EMOTION_WORDS = ("睡不好", "孤独", "难过", "闷", "不开心", "累", "想哭", "不舒服", "害怕")
_REMIND_HINTS = ("提醒", "记得", "叫我", "别忘了")


def local_decide(text: str) -> AgentDecision:
    """无大模型时的本地理解引擎：意图识别 + 提醒抽取。"""
    t = text.strip()
    if t in _CONFIRM_WORDS:
        return AgentDecision(
            intent="confirm",
            reply="好的，已经帮你记下并设置提醒了。",
            needs_confirmation=False,
            engine="local",
        )
    title = extract_title(t)
    if title and any(h in t for h in _REMIND_HINTS):
        when = resolve_time(t) or (datetime.now() + timedelta(hours=1))
        return AgentDecision(
            intent="create_reminder",
            reply=(
                f"我记下了：{title}，时间定在 {when.strftime('%Y-%m-%d %H:%M')}。"
                "需要我到点提醒你吗？回复“确认”就可以。"
            ),
            title=title,
            remind_at=when.strftime("%Y-%m-%d %H:%M:%S"),
            needs_confirmation=True,
            engine="local",
        )
    if any(w in t for w in _EMOTION_WORDS):
        return AgentDecision(
            intent="emotion_support",
            reply="我听到了，最近确实不容易。要不要我帮你把想做的事记成一件小事，到时候提醒你？",
            engine="local",
        )
    return AgentDecision(
        intent="chat",
        reply="我在呢，你想聊点什么？也可以直接说“明天下午三点提醒我买药”。",
        engine="local",
    )


# ---------------- 大模型引擎 ----------------

_SYSTEM_PROMPT = """你是「小伴」，一位为老年人设计的温和、耐心、说话简短清楚的智能助手。
今天是 {today}。请理解用户这句话，并且只输出一个 JSON 对象（不要输出任何多余文字、不要 Markdown 代码块）。

intent 只能是以下之一：
- create_reminder：用户想创建提醒（例如“提醒我买药”“明天三点记得复诊”）
- confirm：用户在确认之前提出的提醒（例如“确认”“好的”“是的”）
- emotion_support：用户表达孤独、难过、身体不适、睡不好等情绪
- chat：普通聊天

字段规则：
- create_reminder：title 填要提醒的事（简短，如“买药”）；remind_at 填 ISO 格式时间（如 “2026-12-02T15:00:00”），
  要把“明天/后天/下午/晚上/中文数字”结合今天日期换算成具体时间；如果实在判断不出时间，填 null；
  reply 用温和的口吻复述并反问“需要我到点提醒您吗？回复‘确认’就可以”；needs_confirmation 必须为 true。
- confirm：needs_confirmation 为 false，reply 简短确认。
- emotion_support / chat：title 和 remind_at 都为 null，needs_confirmation 为 false，reply 是一句温和简短的回应。

输出格式（严格 JSON）：
{{"intent":"...","reply":"...","title":"...或null","remind_at":"...或null","needs_confirmation":true或false}}"""


def llm_enabled() -> bool:
    return bool(settings.LLM_API_KEY and settings.LLM_BASE_URL and settings.LLM_MODEL)


def _extract_json(content: str) -> dict | None:
    """从模型输出里提取 JSON，容忍代码块包裹和前后多余文字。"""
    content = content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)
    start, end = content.find("{"), content.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(content[start:end + 1])
        return data if isinstance(data, dict) else None
    except (ValueError, TypeError):
        return None


def llm_decide(text: str, history: list[dict] | None = None) -> AgentDecision:
    """调用 OpenAI 兼容的 Chat Completions 接口。失败时抛出异常，由 decide 降级。"""
    base = settings.LLM_BASE_URL.rstrip("/")
    if not base.endswith("/v1"):
        base += "/v1"
    messages = [
        {
            "role": "system",
            "content": _SYSTEM_PROMPT.format(
                today=datetime.now().strftime("%Y-%m-%d")
            ),
        }
    ]
    for item in (history or [])[-6:]:
        messages.append(
            {"role": item.get("role", "user"), "content": item.get("content", "")}
        )
    messages.append({"role": "user", "content": text})

    timeout = getattr(settings, "LLM_TIMEOUT", 15)
    with httpx.Client(timeout=timeout) as client:
        response = client.post(
            f"{base}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.LLM_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.LLM_MODEL,
                "messages": messages,
                "temperature": 0.2,
                "max_tokens": 400,
            },
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]

    data = _extract_json(content)
    if not data:
        raise ValueError("模型输出不是合法 JSON")

    intent = str(data.get("intent", "chat"))
    if intent not in {"create_reminder", "confirm", "emotion_support", "chat"}:
        intent = "chat"

    remind_at = (
        normalize_remind_at(data.get("remind_at"), text)
        if intent == "create_reminder"
        else None
    )

    return AgentDecision(
        intent=intent,
        reply=str(data.get("reply") or "我在呢，你想聊点什么？"),
        title=(str(data["title"]) if data.get("title") else None),
        remind_at=remind_at,
        needs_confirmation=bool(
            data.get("needs_confirmation") and intent == "create_reminder"
        ),
        engine="llm",
    )


def decide(text: str, history: list[dict] | None = None) -> AgentDecision:
    """统一入口：大模型优先，失败自动降级到本地引擎。"""
    mode = getattr(settings, "AGENT_MODE", "auto")
    if mode == "local" or not llm_enabled():
        return local_decide(text)
    try:
        return llm_decide(text, history)
    except Exception:
        # 网络错误、额度不足、格式异常一律降级，保证服务可用
        return local_decide(text)
