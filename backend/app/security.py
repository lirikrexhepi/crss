"""Siguria dhe kontrolli i qasjes (AccessControlService).

- Hash i fjalëkalimeve me scrypt të kripëzuar nga biblioteka standarde e Python (NFR-05).
- Sesione server-side me skadim pas 30 minutash pa aktivitet (NFR-07).
- Kontroll i drejtpërdrejtë i llogarisë aktive dhe roleve nga DB në çdo kërkesë (FR-04, FR-30, FR-31).
- Ndarje strikte ndërmjet administratorit të platformës (ADMIN) dhe administratës/teknikut.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Role, RolePermission, Ticket, User, UserRole, UserSession

SESSION_TIMEOUT_MINUTES = int(os.getenv("CRSS_SESSION_TIMEOUT_MINUTES", "30"))
SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, n_s, r_s, p_s, salt_hex, digest_hex = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(bytes.fromhex(digest_hex)),
        )
        return hmac.compare_digest(derived.hex(), digest_hex)
    except Exception:
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def create_user_session(db: Session, user: User) -> tuple[str, UserSession]:
    now = datetime.now(timezone.utc)
    raw_token = secrets.token_urlsafe(32)
    session = UserSession(
        token_hash=hash_token(raw_token),
        user_id=user.id,
        created_at=now,
        last_activity_at=now,
        expires_at=now + timedelta(minutes=SESSION_TIMEOUT_MINUTES),
    )
    db.add(session)
    db.flush()
    return raw_token, session


def revoke_user_sessions(db: Session, user_id: str) -> int:
    now = datetime.now(timezone.utc)
    active_sessions = db.scalars(
        select(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
    ).all()
    for sess in active_sessions:
        sess.revoked_at = now
    return len(active_sessions)


def load_user_with_roles(db: Session, user_id: str) -> User | None:
    stmt = (
        select(User)
        .options(
            joinedload(User.role_links)
            .joinedload(UserRole.role)
            .joinedload(Role.permission_links)
            .joinedload(RolePermission.permission)
        )
        .where(User.id == user_id)
    )
    return db.execute(stmt).unique().scalar_one_or_none()


class AccessControlService:
    """Kontrolli i centralizuar i autorizimit RBAC dhe i qasjes në tiketa (FR-04, NFR-06)."""

    @staticmethod
    def authenticate_session(db: Session, raw_token: str | None) -> tuple[User, UserSession]:
        if not raw_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Ju duhet të kyçeni për ta përdorur këtë funksion.",
            )
        token_digest = hash_token(raw_token)
        sess = db.scalar(select(UserSession).where(UserSession.token_hash == token_digest))
        if sess is None or sess.revoked_at is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sesioni nuk është i vlefshëm ose ka përfunduar. Ju lutem kyçuni sërish.",
            )
        now = datetime.now(timezone.utc)
        if _as_utc(sess.expires_at) <= now:
            sess.revoked_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sesioni ka skaduar pas 30 minutash pa aktivitet. Ju lutem kyçuni sërish.",
            )
        user = load_user_with_roles(db, sess.user_id)
        if user is None or not user.is_active:
            # Zbatohet menjëherë edhe për sesionet ekzistuese (FR-30).
            sess.revoked_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Llogaria është çaktivizuar. Qasja nuk lejohet.",
            )
        sess.last_activity_at = now
        sess.expires_at = now + timedelta(minutes=SESSION_TIMEOUT_MINUTES)
        db.commit()
        return user, sess

    @staticmethod
    def has_role(user: User, role_code: str) -> bool:
        return role_code in user.role_codes

    @staticmethod
    def has_permission(user: User, permission_code: str) -> bool:
        return permission_code in user.permission_codes

    @staticmethod
    def require_permission(user: User, permission_code: str, message: str | None = None) -> None:
        if not user.is_active or permission_code not in user.permission_codes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=message or "Nuk keni leje për të kryer këtë veprim.",
            )

    @staticmethod
    def require_role(user: User, role_code: str, message: str | None = None) -> None:
        if not user.is_active or role_code not in user.role_codes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=message or "Nuk keni rolin e nevojshëm për këtë veprim.",
            )

    @staticmethod
    def can_view_ticket(user: User, ticket: Ticket) -> bool:
        if not user.is_active:
            return False
        if ticket.reporter_id == user.id and "TICKET_VIEW_OWN" in user.permission_codes:
            return True
        if "TICKET_REVIEW" in user.permission_codes:
            return True
        if "TICKET_TREAT" in user.permission_codes:
            current = ticket.current_assignment
            if current is not None and current.assignee_id == user.id:
                return True
        return False

    @staticmethod
    def can_message_ticket(user: User, ticket: Ticket) -> bool:
        return AccessControlService.can_view_ticket(user, ticket)

    @staticmethod
    def require_current_assignee(user: User, ticket: Ticket) -> None:
        AccessControlService.require_permission(
            user,
            "TICKET_TREAT",
            "Vetëm personeli teknik përgjegjës mund ta trajtojë këtë tiketë.",
        )
        current = ticket.current_assignment
        if current is None or current.assignee_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Ju nuk jeni personeli teknik përgjegjës aktual për këtë tiketë.",
            )


def _extract_bearer(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = _extract_bearer(request)
    user, _ = AccessControlService.authenticate_session(db, token)
    return user


def get_current_token(request: Request) -> str | None:
    return _extract_bearer(request)
