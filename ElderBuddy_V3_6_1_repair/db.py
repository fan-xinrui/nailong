"""SQLite persistence for the home-care agent prototype.

Schema changes are additive: existing memories/events/reminders tables and rows
are preserved. V3.6.1 adds only a small key/value ``settings`` table so that the
user's explicit LLM authorization survives an application restart. API keys are
never written here; they stay in the local ``.env`` file (or OS environment).
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from reminder_logic import find_reminder_conflicts

DB_PATH = Path(__file__).with_name("eldercare_demo.db")


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with connect() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT NOT NULL,
            value TEXT NOT NULL,
            category TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            input_text TEXT NOT NULL,
            risk_level TEXT NOT NULL,
            category TEXT NOT NULL,
            evidence TEXT,
            advice TEXT NOT NULL,
            action TEXT NOT NULL,
            status TEXT NOT NULL
        )""")
        # V3 addition. CREATE TABLE IF NOT EXISTS leaves all existing user data untouched.
        conn.execute("""CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            remind_at TEXT NOT NULL,
            repeat_rule TEXT NOT NULL DEFAULT 'none',
            status TEXT NOT NULL DEFAULT '待执行',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )""")
        # V3.6.1 addition: additive key/value table. It stores only the user's
        # explicit preferences (for example the LLM switch), never API keys.
        conn.execute("""CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")


# Only these keys may be persisted from the UI. This is a privacy guard: a
# caller cannot accidentally write secrets into the settings table.
ALLOWED_SETTING_KEYS = {"use_llm", "elder_name", "dialect", "family_authorized"}


def get_setting(key, default=None):
    """Read one persisted setting without creating or modifying any table."""
    with connect() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (str(key),)).fetchone()
    return row["value"] if row is not None else default


def set_setting(key, value):
    """Insert or update one allow-listed setting. Returns the stored string."""
    key = str(key)
    if key not in ALLOWED_SETTING_KEYS:
        raise ValueError("该设置项不允许持久化")
    text = str(value)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with connect() as conn:
        conn.execute(
            """INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at""",
            (key, text, now),
        )
    return text


def get_bool_setting(key, default=False):
    value = get_setting(key)
    if value is None:
        return bool(default)
    return str(value).strip().lower() in {"1", "true", "yes", "on", "开启", "是"}


def set_bool_setting(key, value):
    return set_setting(key, "1" if value else "0")


def add_memory(key, value, category):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with connect() as conn:
        existing = conn.execute("SELECT id FROM memories WHERE key = ?", (key,)).fetchone()
        if existing:
            conn.execute(
                "UPDATE memories SET value=?, category=?, updated_at=? WHERE id=?",
                (value, category, now, existing["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO memories (key, value, category, updated_at) VALUES (?, ?, ?, ?)",
                (key, value, category, now),
            )


def get_memories():
    with connect() as conn:
        rows = conn.execute("SELECT * FROM memories ORDER BY updated_at DESC").fetchall()
    return [dict(r) for r in rows]


def delete_memory(memory_id):
    with connect() as conn:
        conn.execute("DELETE FROM memories WHERE id = ?", (int(memory_id),))


def add_event(input_text, risk_level, category, evidence, advice, action, status):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO events (created_at, input_text, risk_level, category, evidence, advice, action, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (now, input_text, risk_level, category, evidence, advice, action, status),
        )
        return cur.lastrowid


def get_events(limit=100):
    with connect() as conn:
        rows = conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
    return [dict(r) for r in rows]


def update_event_status(event_id, status):
    with connect() as conn:
        conn.execute("UPDATE events SET status = ? WHERE id = ?", (status, int(event_id)))


def add_reminder(title, remind_at, repeat_rule="none", notes="", *, allow_duplicate=False):
    """Insert a reminder only after confirmation and duplicate-conflict checks."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    allowed_repeat = {"none", "daily", "weekly"}
    if repeat_rule not in allowed_repeat:
        raise ValueError("不支持的重复规则")
    # Validate and normalize local datetime format to avoid storing arbitrary model output.
    parsed = datetime.strptime(remind_at, "%Y-%m-%d %H:%M")
    normalized = parsed.strftime("%Y-%m-%d %H:%M")
    title = str(title).strip()[:120]
    if not title:
        raise ValueError("提醒事项不能为空")
    if not allow_duplicate:
        conflicts = find_reminder_conflicts(title, normalized, repeat_rule, get_reminders(status="待执行"))
        if conflicts:
            labels = "、".join(f"#{c['reminder']['id']} {c['reminder']['title']}" for c in conflicts[:3])
            raise ValueError(f"检测到可能重复的提醒：{labels}。请先选择修改已有提醒，或明确确认新增独立提醒。")
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO reminders (title, remind_at, repeat_rule, status, notes, created_at) VALUES (?, ?, ?, '待执行', ?, ?)",
            (title, normalized, repeat_rule, str(notes).strip()[:500], now),
        )
        return cur.lastrowid


def get_reminders(status=None, limit=200):
    with connect() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM reminders WHERE status = ? ORDER BY remind_at ASC LIMIT ?",
                (status, int(limit)),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM reminders ORDER BY remind_at ASC LIMIT ?", (int(limit),)).fetchall()
    return [dict(r) for r in rows]


def get_reminder(reminder_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM reminders WHERE id = ?", (int(reminder_id),)).fetchone()
    return dict(row) if row else None


def update_reminder_status(reminder_id, status):
    allowed = {"待执行", "已完成", "已取消"}
    if status not in allowed:
        raise ValueError("不支持的提醒状态")
    with connect() as conn:
        cur = conn.execute("UPDATE reminders SET status = ? WHERE id = ?", (status, int(reminder_id)))
        if cur.rowcount == 0:
            raise ValueError("没有找到这条提醒")



def update_reminder(reminder_id, title, remind_at, repeat_rule="none", notes="", *, allow_duplicate=False):
    """Update one pending reminder after explicit UI confirmation, guarding against duplicates."""
    rid = int(reminder_id)
    allowed_repeat = {"none", "daily", "weekly"}
    if repeat_rule not in allowed_repeat:
        raise ValueError("不支持的重复规则")
    parsed = datetime.strptime(remind_at, "%Y-%m-%d %H:%M")
    normalized = parsed.strftime("%Y-%m-%d %H:%M")
    title = str(title).strip()[:120]
    if not title:
        raise ValueError("提醒事项不能为空")
    current = get_reminder(rid)
    if current is None:
        raise ValueError("没有找到这条提醒")
    if current.get("status") != "待执行":
        raise ValueError("只能修改待执行的提醒")
    if not allow_duplicate:
        conflicts = find_reminder_conflicts(
            title, normalized, repeat_rule, get_reminders(status="待执行"), exclude_ids={rid}
        )
        overlapping = [item for item in conflicts if item["same_schedule"]]
        if overlapping:
            labels = "、".join(f"#{c['reminder']['id']} {c['reminder']['title']}" for c in overlapping[:3])
            raise ValueError(f"修改后会与其他提醒在执行时间上重叠：{labels}。请先处理这些重叠提醒，再修改。")
    with connect() as conn:
        cur = conn.execute(
            "UPDATE reminders SET title=?, remind_at=?, repeat_rule=?, notes=? WHERE id=? AND status='待执行'",
            (title, normalized, repeat_rule, str(notes).strip()[:500], rid),
        )
        if cur.rowcount == 0:
            raise ValueError("提醒状态已变化，请刷新后重试")
