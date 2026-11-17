"""Reminder title normalization and duplicate/conflict detection for the MVP.

This is deterministic local logic, not an AI decision. It deliberately detects only
same-activity reminders; different activities are never silently merged.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
from typing import Any, Iterable

TITLE_ALIASES = {
    "吃药": ("吃药", "服药", "吃药片", "用药"),
    "散步": ("散步", "遛弯", "走走", "出去走走"),
    "跑步": ("跑步", "慢跑"),
    "喝水": ("喝水", "喝口水"),
    "量血压": ("量血压", "测血压"),
    "测血糖": ("测血糖", "量血糖"),
    "锻炼": ("锻炼", "做操", "运动"),
    "复诊": ("复诊", "看医生", "去医院"),
    "吃饭": ("吃饭", "吃早餐", "吃午饭", "吃晚饭"),
}


def normalize_title(title: Any) -> str:
    """Canonicalize common activity titles while avoiding fuzzy merging of different tasks."""
    raw = str(title or "").strip().lower()
    compact = re.sub(r"[\s，。！？、：:；;,.!?（）()【】\[\]{}]+", "", raw)
    # Use longest aliases first, then return the known canonical activity.
    aliases = sorted(
        ((alias, canonical) for canonical, words in TITLE_ALIASES.items() for alias in words),
        key=lambda item: len(item[0]),
        reverse=True,
    )
    for alias, canonical in aliases:
        if alias in compact:
            return canonical
    for prefix in ("请提醒我", "提醒一下我", "帮我提醒", "提醒我", "提醒一下", "提醒", "帮我", "安排", "记得", "去"):
        if compact.startswith(prefix):
            compact = compact[len(prefix):]
    for suffix in ("提醒", "一下", "的事情", "的事"):
        if compact.endswith(suffix):
            compact = compact[:-len(suffix)]
    return compact[:120]


def _parse_dt(value: Any) -> datetime | None:
    try:
        return datetime.strptime(str(value), "%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return None


def reminder_occurs_on(reminder: dict[str, Any], target_day: date) -> bool:
    """Whether a reminder occurs on a calendar day, expanding repeat rules.

    Read-only helper for date-filtered task queries. It never writes to the DB.
    """
    start = _parse_dt(reminder.get("remind_at"))
    if not start or target_day < start.date():
        return False
    rule = str(reminder.get("repeat_rule", "none"))
    if rule == "daily":
        return True
    if rule == "weekly":
        return target_day.weekday() == start.weekday()
    return target_day == start.date()


def _occurs(reminder: dict[str, Any], moment: datetime) -> bool:
    start = _parse_dt(reminder.get("remind_at"))
    if not start or moment < start or moment.strftime("%H:%M") != start.strftime("%H:%M"):
        return False
    return reminder_occurs_on(reminder, moment.date())


def schedules_overlap(
    a_at: str, a_rule: str, b_at: str, b_rule: str
) -> bool:
    """Return whether two reminders have at least one same-time occurrence.

    Checks one-time reminders directly and recurring schedules over a bounded window
    after their start dates (weekly schedules repeat within 7 days).
    """
    a = _parse_dt(a_at)
    b = _parse_dt(b_at)
    if not a or not b:
        return False
    a_row = {"remind_at": a_at, "repeat_rule": a_rule}
    b_row = {"remind_at": b_at, "repeat_rule": b_rule}
    if a_rule == "none" and b_rule == "none":
        return a == b
    if a_rule == "none":
        return _occurs(b_row, a)
    if b_rule == "none":
        return _occurs(a_row, b)
    if a.strftime("%H:%M") != b.strftime("%H:%M"):
        return False
    start_day = max(a.date(), b.date())
    # Daily/weekly combinations share a slot within 14 days if they ever overlap.
    for offset in range(15):
        probe_day = start_day + timedelta(days=offset)
        probe = datetime.combine(probe_day, a.time())
        if _occurs(a_row, probe) and _occurs(b_row, probe):
            return True
    return False


def find_reminder_conflicts(
    title: str,
    remind_at: str,
    repeat_rule: str,
    reminders: Iterable[dict[str, Any]],
    exclude_ids: set[int] | None = None,
) -> list[dict[str, Any]]:
    """Find active reminders for the same activity that overlap or may be duplicates.

    kind='same_schedule' means the schedules overlap at a same-time occurrence.
    kind='same_task_different_schedule' means the activity exists but schedule differs.
    """
    candidate_title = normalize_title(title)
    candidate_dt = _parse_dt(remind_at)
    if not candidate_title or not candidate_dt:
        return []
    excluded = {int(x) for x in (exclude_ids or set())}
    conflicts: list[dict[str, Any]] = []
    for reminder in reminders:
        try:
            rid = int(reminder.get("id"))
        except (TypeError, ValueError):
            continue
        if rid in excluded or reminder.get("status", "待执行") != "待执行":
            continue
        current_title = normalize_title(reminder.get("title", ""))
        if not current_title:
            continue
        # Known activities use canonical exact matching. Generic custom titles use a
        # conservative similarity threshold to catch tiny edits, not semantic guesses.
        same_task = current_title == candidate_title
        if not same_task and candidate_title not in {v for v in TITLE_ALIASES}:
            same_task = SequenceMatcher(None, current_title, candidate_title).ratio() >= 0.92
        if not same_task:
            continue
        overlap = schedules_overlap(
            remind_at,
            repeat_rule,
            str(reminder.get("remind_at", "")),
            str(reminder.get("repeat_rule", "none")),
        )
        conflicts.append({
            "reminder": dict(reminder),
            "kind": "same_schedule" if overlap else "same_task_different_schedule",
            "same_schedule": overlap,
        })
    conflicts.sort(key=lambda item: (not item["same_schedule"], int(item["reminder"].get("id", 0))))
    return conflicts


_MODIFY_VERBS = re.compile(r"改到|改成|调整到|调整成|挪到|改为|修改为|更改为|更改到|调整为")
_TIME_EXPRESSION = re.compile(
    r"(?<!\d)(?:[01]?\d|2[0-3]):[0-5]\d(?!\d)|"
    r"(?:(?:凌晨|早上|上午|中午|下午|傍晚|晚上)\s*)?"
    r"[零〇一二两三四五六七八九十\d]{1,3}点(?:半|\s*[零〇一二两三四五六七八九十\d]{1,2}分?)?"
)


def _time_expression_to_24h(expression: str) -> str | None:
    """Parse one Chinese or numeric time expression into HH:MM."""
    try:
        from agent import _parse_time_from_chinese
        result = _parse_time_from_chinese(expression)
        return result or None
    except Exception:
        return None


def infer_source_reminder_id(
    source_text: str,
    target_remind_at: str,
    conflicts: Iterable[dict[str, Any]],
) -> int | None:
    """Infer which existing reminder the user referred to before a change verb.

    Example: “把明天上午九点的散步提醒改到下午四点” should preselect
    the 09:00 reminder, not the earliest record ID. This is a UI suggestion only;
    the user must still verify the chosen record and explicitly confirm.
    Returns None when the text does not give one unambiguous source time.
    """
    text = str(source_text or "").strip()
    verb = _MODIFY_VERBS.search(text)
    if not verb:
        return None
    source_phrase = text[:verb.start()]
    time_expressions = list(_TIME_EXPRESSION.finditer(source_phrase))
    if not time_expressions:
        return None
    source_time = _time_expression_to_24h(time_expressions[-1].group(0))
    if not source_time:
        return None

    # Prefer candidates whose start time is explicitly named by the user.
    matches = []
    for item in conflicts:
        reminder = item.get("reminder", {})
        reminder_at = _parse_dt(reminder.get("remind_at"))
        if reminder_at and reminder_at.strftime("%H:%M") == source_time:
            matches.append(reminder)
    if len(matches) != 1:
        return None
    try:
        return int(matches[0]["id"])
    except (KeyError, TypeError, ValueError):
        return None
