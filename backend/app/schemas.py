"""Skemat DTO (Pydantic v2) për komunikimin Frontend <-> Backend API.
Fjalëkalimi (password_hash) nuk ekspozohet asnjëherë në përgjigje (FR-29, NFR-05).
"""

from __future__ import annotations

from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field


class RegisterInput(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    login_id: str = Field(min_length=3, max_length=80)
    email: str | None = Field(default=None, max_length=160)
    password: str = Field(min_length=8, max_length=128)


class LoginInput(BaseModel):
    login_id: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=128)


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    login_id: str
    first_name: str
    last_name: str
    full_name: str
    email: str | None = None
    is_active: bool
    roles: list[str]
    permissions: list[str] = []
    unresolved_assigned_count: int = 0
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserSummary


class RoleSummary(BaseModel):
    id: str
    code: str
    name: str
    description: str
    permissions: list[str] = []


class CategorySummary(BaseModel):
    id: str
    name: str
    description: str
    is_active: bool
    ticket_count: int = 0
    created_at: datetime


class CategoryInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)


class CategoryUpdateInput(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=500)


class ConfirmActionInput(BaseModel):
    confirmed: bool = False


class UserUpdateInput(BaseModel):
    login_id: str | None = Field(default=None, max_length=80)
    first_name: str | None = Field(default=None, max_length=80)
    last_name: str | None = Field(default=None, max_length=80)
    email: str | None = Field(default=None, max_length=160)


class RoleAssignInput(BaseModel):
    role_codes: list[str]


class UserStatusInput(BaseModel):
    is_active: bool
    confirmed: bool = False


class TicketInput(BaseModel):
    title: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=4000)
    category_id: str = Field(default="")
    location: str = Field(default="", max_length=200)


class ReviewChange(BaseModel):
    category_id: str | None = None
    priority: str | None = None


class AssignInput(BaseModel):
    technician_id: str


class MessageInput(BaseModel):
    content: str = Field(default="", max_length=2000)


class ProgressUpdateInput(BaseModel):
    description: str = Field(default="", max_length=2000)


class ResolveInput(BaseModel):
    resolution_description: str = Field(default="", max_length=4000)


class AssignmentSummary(BaseModel):
    id: str
    assignee_id: str
    assignee_name: str
    assignee_active: bool
    assigned_by_id: str
    assigned_by_name: str
    assigned_at: datetime
    ended_at: datetime | None = None


class MessageSummary(BaseModel):
    id: str
    ticket_id: str
    author_id: str
    author_name: str
    content: str
    created_at: datetime


class HistorySummary(BaseModel):
    id: str
    ticket_id: str
    actor_id: str
    actor_name: str
    action: str
    field_name: str | None = None
    old_value: str | None = None
    new_value: str | None = None
    description: str
    created_at: datetime


class TicketSummary(BaseModel):
    id: str
    code: str
    title: str
    location: str
    category_id: str
    category_name: str
    category_active: bool
    reporter_id: str
    reporter_name: str
    priority: str | None = None
    priority_label: str | None = None
    status: str
    status_label: str
    assignee_id: str | None = None
    assignee_name: str | None = None
    assignee_active: bool | None = None
    needs_reassignment: bool = False
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None


class TicketDetails(TicketSummary):
    description: str
    resolution_description: str | None = None
    assignments: list[AssignmentSummary] = []
    messages: list[MessageSummary] = []
    history: list[HistorySummary] = []


class NotificationSummary(BaseModel):
    id: str
    ticket_id: str
    ticket_code: str
    event_type: str
    message: str
    is_read: bool
    created_at: datetime


class AuditLogSummary(BaseModel):
    id: str
    actor_id: str
    actor_name: str
    entity_type: str
    entity_id: str
    action: str
    old_value: str | None = None
    new_value: str | None = None
    description: str
    created_at: datetime


class DeactivationResult(BaseModel):
    user: UserSummary
    revoked_sessions: int
    unresolved_ticket_ids: list[str]
    unresolved_ticket_codes: list[str]
    warning: str | None = None


class StatBucket(BaseModel):
    key: str
    label: str
    count: int
    is_active: bool = True


class StatsResponse(BaseModel):
    start_date: date
    end_date: date
    total: int
    by_status: list[StatBucket]
    by_category: list[StatBucket]
    message: str | None = None
