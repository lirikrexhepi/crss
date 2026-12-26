"""FastAPI aplikacioni kryesor CRSS (AuthController, TicketController, AdminController, StatsController)."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db, init_db
from app.models import (
    PRIORITY_LABELS,
    TICKET_STATUS_LABELS,
    AuditLog,
    Category,
    Notification,
    Role,
    Ticket,
    User,
    UserRole,
    UserSession,
)
from app.schemas import (
    AssignInput,
    AssignmentSummary,
    AuditLogSummary,
    AuthResponse,
    CategoryInput,
    CategorySummary,
    CategoryUpdateInput,
    ConfirmActionInput,
    DeactivationResult,
    HistorySummary,
    LoginInput,
    MessageInput,
    MessageSummary,
    NotificationSummary,
    ProgressUpdateInput,
    RegisterInput,
    ResolveInput,
    ReviewChange,
    RoleAssignInput,
    RoleSummary,
    StatsResponse,
    TicketDetails,
    TicketInput,
    TicketSummary,
    UserStatusInput,
    UserSummary,
    UserUpdateInput,
)
from app.security import (
    create_user_session,
    get_current_token,
    get_current_user,
    hash_password,
    hash_token,
    load_user_with_roles,
    verify_password,
)
from app.seed import seed_database
from app.services.admin_service import AdminService
from app.services.stats_service import StatsService
from app.services.ticket_service import TicketService


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if os.getenv("CRSS_AUTO_SEED", "true").lower() == "true":
        with SessionLocal() as db:
            seed_database(db)
    yield


app = FastAPI(
    title="CRSS API — Campus Report & Support System",
    description="API REST e pavarur për raportimin, shqyrtimin, trajtimin dhe administrimin e tiketave në FIEK (UP).",
    version="0.5.0",
    lifespan=lifespan,
)

raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in raw_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _to_user_summary(u: User, unresolved_count: int = 0) -> UserSummary:
    return UserSummary(
        id=u.id,
        login_id=u.login_id,
        first_name=u.first_name,
        last_name=u.last_name,
        full_name=u.full_name,
        email=u.email,
        is_active=u.is_active,
        roles=u.role_codes,
        permissions=sorted(u.permission_codes),
        unresolved_assigned_count=unresolved_count,
        created_at=u.created_at,
    )


def _to_ticket_summary(t: Ticket) -> TicketSummary:
    current = t.current_assignment
    assignee_active = current.assignee.is_active if current is not None else None
    needs_reassign = bool(current is not None and not current.assignee.is_active and t.status != "RESOLVED")
    return TicketSummary(
        id=t.id,
        code=t.code,
        title=t.title,
        location=t.location,
        category_id=t.category_id,
        category_name=t.category.name,
        category_active=t.category.is_active,
        reporter_id=t.reporter_id,
        reporter_name=t.reporter.full_name,
        priority=t.priority,
        priority_label=PRIORITY_LABELS.get(t.priority) if t.priority else None,
        status=t.status,
        status_label=TICKET_STATUS_LABELS[t.status],
        assignee_id=current.assignee_id if current is not None else None,
        assignee_name=current.assignee.full_name if current is not None else None,
        assignee_active=assignee_active,
        needs_reassignment=needs_reassign,
        created_at=t.created_at,
        updated_at=t.updated_at,
        resolved_at=t.resolved_at,
    )


def _to_ticket_details(t: Ticket) -> TicketDetails:
    base = _to_ticket_summary(t)
    return TicketDetails(
        **base.model_dump(),
        description=t.description,
        resolution_description=t.resolution_description,
        assignments=[
            AssignmentSummary(
                id=a.id,
                assignee_id=a.assignee_id,
                assignee_name=a.assignee.full_name,
                assignee_active=a.assignee.is_active,
                assigned_by_id=a.assigned_by,
                assigned_by_name=a.assigner.full_name,
                assigned_at=a.assigned_at,
                ended_at=a.ended_at,
            )
            for a in t.assignments
        ],
        messages=[
            MessageSummary(
                id=m.id,
                ticket_id=m.ticket_id,
                author_id=m.author_id,
                author_name=m.author.full_name,
                content=m.content,
                created_at=m.created_at,
            )
            for m in t.messages
        ],
        history=[
            HistorySummary(
                id=h.id,
                ticket_id=h.ticket_id,
                actor_id=h.actor_id,
                actor_name=h.actor.full_name,
                action=h.action,
                field_name=h.field_name,
                old_value=h.old_value,
                new_value=h.new_value,
                description=h.description,
                created_at=h.created_at,
            )
            for h in t.history
        ],
    )


def _to_category_summary(c: Category, count: int = 0) -> CategorySummary:
    return CategorySummary(
        id=c.id,
        name=c.name,
        description=c.description,
        is_active=c.is_active,
        ticket_count=count,
        created_at=c.created_at,
    )


def _to_notification_summary(n: Notification) -> NotificationSummary:
    return NotificationSummary(
        id=n.id,
        ticket_id=n.ticket_id,
        ticket_code=n.ticket.code,
        event_type=n.event_type,
        message=n.message,
        is_read=n.is_read,
        created_at=n.created_at,
    )


def _to_audit_summary(a: AuditLog) -> AuditLogSummary:
    return AuditLogSummary(
        id=a.id,
        actor_id=a.actor_id,
        actor_name=a.actor.full_name,
        entity_type=a.entity_type,
        entity_id=a.entity_id,
        action=a.action,
        old_value=a.old_value,
        new_value=a.new_value,
        description=a.description,
        created_at=a.created_at,
    )


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "CRSS API", "version": "0.5.0"}


# --- AuthController (UI-01, FR-01–FR-04) ---
@app.post("/api/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterInput, db: Session = Depends(get_db)) -> AuthResponse:
    login_id = payload.login_id.strip().lower()
    email = payload.email.strip().lower() if payload.email and payload.email.strip() else None
    if db.scalar(select(User).where(User.login_id == login_id)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ky identifikues hyrjeje është tashmë në përdorim.",
        )
    if email is not None and db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ky email është tashmë në përdorim.",
        )
    reporter_role = db.scalar(select(Role).where(Role.code == "REPORTER"))
    if reporter_role is None:
        raise HTTPException(status_code=500, detail="Roli i paracaktuar REPORTER nuk u gjet.")

    # Regjistrimi publik jep vetëm rolin REPORTER (FR-01).
    user = User(
        login_id=login_id,
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=reporter_role.id))
    db.flush()
    token, sess = create_user_session(db, user)
    db.commit()
    full_user = load_user_with_roles(db, user.id)
    return AuthResponse(access_token=token, expires_at=sess.expires_at, user=_to_user_summary(full_user))  # type: ignore[arg-type]


@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginInput, db: Session = Depends(get_db)) -> AuthResponse:
    login_id = payload.login_id.strip().lower()
    user = db.scalar(select(User).where(User.login_id == login_id))
    # Mesazh i përgjithshëm që nuk zbulon nëse llogaria ekziston (FR-02).
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kredencialet nuk janë të sakta ose llogaria nuk është aktive.",
        )
    token, sess = create_user_session(db, user)
    db.commit()
    full_user = load_user_with_roles(db, user.id)
    return AuthResponse(access_token=token, expires_at=sess.expires_at, user=_to_user_summary(full_user))  # type: ignore[arg-type]


@app.post("/api/auth/logout")
def logout(token: str | None = Depends(get_current_token), db: Session = Depends(get_db)) -> dict[str, str]:
    if token:
        sess = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
        if sess is not None:
            sess.revoked_at = datetime.now(timezone.utc)
            db.commit()
    return {"message": "U çkyçët me sukses."}


@app.get("/api/auth/me", response_model=UserSummary)
def me(user: User = Depends(get_current_user)) -> UserSummary:
    return _to_user_summary(user)


# --- TicketController (UI-02, UI-03, UI-04, UI-05, UI-07, UI-09) ---
@app.get("/api/categories/active", response_model=list[CategorySummary])
def active_categories(_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[CategorySummary]:
    return [_to_category_summary(c) for c in TicketService.get_active_categories(db)]


@app.post("/api/tickets", response_model=TicketDetails, status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetails:
    ticket = TicketService.create_ticket(db, user, payload)
    return _to_ticket_details(ticket)


@app.get("/api/tickets/my", response_model=list[TicketSummary])
def my_tickets(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[TicketSummary]:
    return [_to_ticket_summary(t) for t in TicketService.get_my_tickets(db, user)]


@app.get("/api/tickets/pending", response_model=list[TicketSummary])
def pending_tickets(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[TicketSummary]:
    return [_to_ticket_summary(t) for t in TicketService.get_pending_tickets(db, user)]


@app.get("/api/tickets/review", response_model=list[TicketSummary])
def review_tickets(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[TicketSummary]:
    return [_to_ticket_summary(t) for t in TicketService.get_all_review_tickets(db, user)]


@app.get("/api/tickets/assigned", response_model=list[TicketSummary])
def assigned_tickets(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[TicketSummary]:
    return [_to_ticket_summary(t) for t in TicketService.get_assigned_tickets(db, user)]


@app.get("/api/technicians", response_model=list[UserSummary])
def active_technicians(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[UserSummary]:
    return [_to_user_summary(t) for t in TicketService.get_active_technicians(db, user)]


@app.get("/api/tickets/{ticket_id}", response_model=TicketDetails)
def ticket_details(
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetails:
    return _to_ticket_details(TicketService.get_ticket_details(db, user, ticket_id))


@app.patch("/api/tickets/{ticket_id}/review", response_model=TicketDetails)
def update_ticket_review(
    ticket_id: str,
    payload: ReviewChange,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetails:
    return _to_ticket_details(TicketService.update_category_priority(db, user, ticket_id, payload))


@app.post("/api/tickets/{ticket_id}/assign", response_model=TicketDetails)
def assign_ticket(
    ticket_id: str,
    payload: AssignInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetails:
    TicketService.assign_ticket(db, user, ticket_id, payload.technician_id)
    return _to_ticket_details(TicketService.get_ticket_details(db, user, ticket_id))


@app.post("/api/tickets/{ticket_id}/start", response_model=TicketDetails)
def start_treatment(
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetails:
    return _to_ticket_details(TicketService.start_treatment(db, user, ticket_id))


@app.post("/api/tickets/{ticket_id}/progress", response_model=TicketDetails)
def add_progress(
    ticket_id: str,
    payload: ProgressUpdateInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetails:
    TicketService.add_progress_update(db, user, ticket_id, payload.description)
    return _to_ticket_details(TicketService.get_ticket_details(db, user, ticket_id))


@app.post("/api/tickets/{ticket_id}/messages", response_model=TicketDetails)
def add_message(
    ticket_id: str,
    payload: MessageInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetails:
    TicketService.send_message(db, user, ticket_id, payload.content)
    return _to_ticket_details(TicketService.get_ticket_details(db, user, ticket_id))


@app.post("/api/tickets/{ticket_id}/resolve", response_model=TicketDetails)
def resolve_ticket(
    ticket_id: str,
    payload: ResolveInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetails:
    return _to_ticket_details(TicketService.resolve_ticket(db, user, ticket_id, payload.resolution_description))


@app.get("/api/notifications", response_model=list[NotificationSummary])
def list_notifications(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationSummary]:
    return [_to_notification_summary(n) for n in TicketService.list_notifications(db, user)]


@app.post("/api/notifications/{notification_id}/read", response_model=NotificationSummary)
def mark_read(
    notification_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationSummary:
    return _to_notification_summary(TicketService.mark_notification_as_read(db, user, notification_id))


# --- AdminController (UI-06 / SC-04 / UC4) ---
@app.get("/api/admin/roles", response_model=list[RoleSummary])
def admin_roles(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[RoleSummary]:
    return [
        RoleSummary(
            id=r.id,
            code=r.code,
            name=r.name,
            description=r.description,
            permissions=sorted(pl.permission.code for pl in r.permission_links),
        )
        for r in AdminService.list_roles(db, user)
    ]


@app.get("/api/admin/users", response_model=list[UserSummary])
def admin_users(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[UserSummary]:
    return [_to_user_summary(u, cnt) for u, cnt in AdminService.list_users(db, user)]


@app.patch("/api/admin/users/{user_id}", response_model=UserSummary)
def admin_update_user(
    user_id: str,
    payload: UserUpdateInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserSummary:
    updated = AdminService.update_user(db, user, user_id, payload)
    return _to_user_summary(updated)


@app.put("/api/admin/users/{user_id}/roles", response_model=UserSummary)
def admin_assign_role(
    user_id: str,
    payload: RoleAssignInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserSummary:
    updated = AdminService.assign_role(db, user, user_id, payload.role_codes)
    return _to_user_summary(updated)


@app.patch("/api/admin/users/{user_id}/status", response_model=DeactivationResult)
def admin_set_user_status(
    user_id: str,
    payload: UserStatusInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeactivationResult:
    updated, revoked, unresolved = AdminService.set_user_active(
        db, user, user_id, is_active=payload.is_active, confirmed=payload.confirmed
    )
    warning = None
    if not payload.is_active and unresolved:
        warning = (
            f"Llogaria ka {len(unresolved)} tiketë të pazgjidhura të caktuara ({', '.join(t.code for t in unresolved)}). "
            "Ato ruhen dhe duhet të ricaktohen nga administrata."
        )
    return DeactivationResult(
        user=_to_user_summary(updated, len(unresolved)),
        revoked_sessions=revoked,
        unresolved_ticket_ids=[t.id for t in unresolved],
        unresolved_ticket_codes=[t.code for t in unresolved],
        warning=warning,
    )


@app.get("/api/admin/categories", response_model=list[CategorySummary])
def admin_categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[CategorySummary]:
    return [_to_category_summary(c, cnt) for c, cnt in AdminService.list_categories(db, user)]


@app.post("/api/admin/categories", response_model=CategorySummary, status_code=status.HTTP_201_CREATED)
def admin_create_category(
    payload: CategoryInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CategorySummary:
    return _to_category_summary(AdminService.create_category(db, user, payload), 0)


@app.patch("/api/admin/categories/{category_id}", response_model=CategorySummary)
def admin_update_category(
    category_id: str,
    payload: CategoryUpdateInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CategorySummary:
    return _to_category_summary(AdminService.update_category(db, user, category_id, payload))


@app.post("/api/admin/categories/{category_id}/deactivate", response_model=CategorySummary)
def admin_deactivate_category(
    category_id: str,
    payload: ConfirmActionInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CategorySummary:
    return _to_category_summary(AdminService.deactivate_category(db, user, category_id, payload.confirmed))


@app.get("/api/admin/audit-logs", response_model=list[AuditLogSummary])
def admin_audit_logs(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[AuditLogSummary]:
    return [_to_audit_summary(a) for a in AdminService.list_audit_logs(db, user)]


# --- StatsController (UI-08 / SC-05 / UC5) ---
@app.get("/api/stats", response_model=StatsResponse)
def get_stats(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StatsResponse:
    return StatsService.get_statistics(db, user, start_date, end_date)
