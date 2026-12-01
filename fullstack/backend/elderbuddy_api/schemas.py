from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from .models import Role


# ---------- 认证 ----------
class RegisterIn(BaseModel):
    phone: str = Field(min_length=6, max_length=20, description="手机号/账号")
    password: str = Field(min_length=6, max_length=128, description="密码至少6位")
    display_name: str = Field(min_length=1, max_length=64)
    role: Role = Role.ELDER


class LoginIn(BaseModel):
    phone: str
    password: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshIn(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    phone: str
    display_name: str
    role: Role
    is_active: bool
    created_at: datetime


class MessageOut(BaseModel):
    message: str


# ---------- 提醒 ----------
class ReminderIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    remind_at: datetime
    repeat_rule: str = "none"
    note: str | None = None


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    remind_at: datetime
    repeat_rule: str
    status: str
    note: str | None


class ReminderUpdate(BaseModel):
    title: str | None = None
    remind_at: datetime | None = None
    status: str | None = None


# ---------- 记忆与授权 ----------
class MemoryIn(BaseModel):
    content: str = Field(min_length=1)
    category: str = "general"


class MemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    content: str
    category: str
    created_at: datetime


class GrantIn(BaseModel):
    family_phone: str = Field(description="家属的手机号（需已注册）")
    category: str | None = Field(default=None, description="授权类别，如 health；与 memory_id 二选一")
    memory_id: str | None = Field(default=None, description="授权单条记忆；与 category 二选一")
    enabled: bool = True


class GrantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    family_user_id: str
    category: str | None
    memory_id: str | None
    enabled: bool


# ---------- 对话 ----------
class ChatIn(BaseModel):
    session_id: str | None = None
    text: str = Field(min_length=1)
