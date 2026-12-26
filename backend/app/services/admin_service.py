"""AdminService — logjika e biznesit për SC-04 / UC4 (FR-04, FR-29–FR-34, NFR-08).

Kontratat operacionale:
- DS4_KO1: updateUser(userId, data)
- DS4_KO2: assignRole(userId, roleCodes)
- DS4_KO3: deactivateUser(userId, confirmed) / setUserActive
- DS4_KO4: createCategory(data)
- DS4_KO5: updateCategory(categoryId, data)
- DS4_KO6: deactivateCategory(categoryId, confirmed)
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    Assignment,
    AuditLog,
    Category,
    Role,
    RolePermission,
    Ticket,
    User,
    UserRole,
)
from app.schemas import CategoryInput, CategoryUpdateInput, UserUpdateInput
from app.security import AccessControlService, load_user_with_roles, revoke_user_sessions


def _unresolved_tickets_for_user(db: Session, user_id: str) -> list[Ticket]:
    stmt = (
        select(Ticket)
        .join(Assignment, Assignment.ticket_id == Ticket.id)
        .where(
            Assignment.assignee_id == user_id,
            Assignment.ended_at.is_(None),
            Ticket.status != "RESOLVED",
        )
        .order_by(Ticket.created_at.desc())
    )
    return list(db.scalars(stmt).all())


def _count_active_admins(db: Session) -> int:
    stmt = (
        select(func.count(func.distinct(User.id)))
        .join(UserRole, User.id == UserRole.user_id)
        .join(Role, Role.id == UserRole.role_id)
        .where(User.is_active.is_(True), Role.code == "ADMIN")
    )
    return int(db.scalar(stmt) or 0)


class AdminService:
    """Shërbimi i administrimit të platformës (UI-06 / SC-04 / UC4)."""

    @staticmethod
    def list_roles(db: Session, actor: User) -> list[Role]:
        AccessControlService.require_permission(actor, "ROLE_MANAGE")
        stmt = select(Role).options(joinedload(Role.permission_links).joinedload(RolePermission.permission)).order_by(Role.code)
        return list(db.execute(stmt).unique().scalars().all())

    @staticmethod
    def list_users(db: Session, actor: User) -> list[tuple[User, int]]:
        """FR-29 — Liston llogaritë pa ekspozuar fjalëkalimet, plus numrin e tiketave të pazgjidhura."""
        AccessControlService.require_permission(actor, "USER_MANAGE")
        stmt = (
            select(User)
            .options(
                joinedload(User.role_links)
                .joinedload(UserRole.role)
                .joinedload(Role.permission_links)
                .joinedload(RolePermission.permission)
            )
            .order_by(User.created_at.asc())
        )
        users = list(db.execute(stmt).unique().scalars().all())
        counts: dict[str, int] = dict(
            db.execute(
                select(Assignment.assignee_id, func.count(Ticket.id))
                .join(Ticket, Ticket.id == Assignment.ticket_id)
                .where(Assignment.ended_at.is_(None), Ticket.status != "RESOLVED")
                .group_by(Assignment.assignee_id)
            ).all()
        )
        return [(u, int(counts.get(u.id, 0))) for u in users]

    @staticmethod
    def update_user(db: Session, actor: User, user_id: str, data: UserUpdateInput) -> User:
        """DS4_KO1 — Përditëson të dhënat identifikuese duke ruajtur unikësinë e login_id dhe AuditLog."""
        AccessControlService.require_permission(actor, "USER_MANAGE")
        target = load_user_with_roles(db, user_id)
        if target is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Llogaria nuk u gjet.")

        old_snapshot = {
            "login_id": target.login_id,
            "first_name": target.first_name,
            "last_name": target.last_name,
            "email": target.email,
        }

        if data.login_id is not None:
            new_login = data.login_id.strip().lower()
            if len(new_login) < 3:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Identifikuesi i hyrjes duhet të ketë të paktën 3 karaktere.",
                )
            dup = db.scalar(select(User).where(User.login_id == new_login, User.id != target.id))
            if dup is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Identifikuesi «{new_login}» është në përdorim nga një llogari tjetër.",
                )
            target.login_id = new_login

        if data.first_name is not None:
            fn = data.first_name.strip()
            if not fn:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Emri nuk mund të jetë bosh.")
            target.first_name = fn

        if data.last_name is not None:
            ln = data.last_name.strip()
            if not ln:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Mbiemri nuk mund të jetë bosh.")
            target.last_name = ln

        if data.email is not None:
            em = data.email.strip().lower() or None
            if em is not None:
                dup_em = db.scalar(select(User).where(User.email == em, User.id != target.id))
                if dup_em is not None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Email-i «{em}» është në përdorim nga një llogari tjetër.",
                    )
            target.email = em

        new_snapshot = {
            "login_id": target.login_id,
            "first_name": target.first_name,
            "last_name": target.last_name,
            "email": target.email,
        }
        if new_snapshot == old_snapshot:
            return target

        now = datetime.now(timezone.utc)
        target.updated_at = now
        db.add(
            AuditLog(
                actor_id=actor.id,
                entity_type="User",
                entity_id=target.id,
                action="USER_UPDATED",
                old_value=json.dumps(old_snapshot, ensure_ascii=False),
                new_value=json.dumps(new_snapshot, ensure_ascii=False),
                description=f"U përditësuan të dhënat e llogarisë «{target.login_id}».",
                created_at=now,
            )
        )
        db.commit()
        return load_user_with_roles(db, target.id)  # type: ignore[return-value]

    @staticmethod
    def assign_role(db: Session, actor: User, user_id: str, role_codes: list[str]) -> User:
        """DS4_KO2 — Ndryshon rolet e përdoruesit; zbatohet menjëherë në kërkesat pasuese (FR-31)."""
        AccessControlService.require_permission(actor, "ROLE_MANAGE")
        target = load_user_with_roles(db, user_id)
        if target is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Llogaria nuk u gjet.")

        cleaned = sorted({code.strip().upper() for code in role_codes if code.strip()})
        if not cleaned:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Përdoruesi duhet të ketë të paktën një rol të vlefshëm.",
            )

        roles = list(db.scalars(select(Role).where(Role.code.in_(cleaned))).all())
        found_codes = {r.code for r in roles}
        unknown = [c for c in cleaned if c not in found_codes]
        if unknown:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Role të panjohura: {', '.join(unknown)}.",
            )

        old_codes = target.role_codes
        if target.id == actor.id and "ADMIN" in old_codes and "ADMIN" not in cleaned:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Nuk mund t'ia hiqni vetes rolin e administratorit të platformës.",
            )
        if "ADMIN" in old_codes and "ADMIN" not in cleaned and target.is_active and _count_active_admins(db) <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Duhet të mbetet të paktën një administrator aktiv i platformës.",
            )

        if old_codes == cleaned:
            return target

        now = datetime.now(timezone.utc)
        for existing in list(target.role_links):
            db.delete(existing)
        db.flush()
        for role in roles:
            db.add(UserRole(user_id=target.id, role_id=role.id, assigned_at=now))

        db.add(
            AuditLog(
                actor_id=actor.id,
                entity_type="User",
                entity_id=target.id,
                action="ROLE_ASSIGNED",
                old_value=json.dumps(old_codes, ensure_ascii=False),
                new_value=json.dumps(cleaned, ensure_ascii=False),
                description=f"Rolet e «{target.login_id}» u ndryshuan nga {old_codes} në {cleaned}.",
                created_at=now,
            )
        )
        db.commit()
        return load_user_with_roles(db, target.id)  # type: ignore[return-value]

    @staticmethod
    def set_user_active(
        db: Session,
        actor: User,
        user_id: str,
        is_active: bool,
        confirmed: bool,
    ) -> tuple[User, int, list[Ticket]]:
        """DS4_KO3 — Aktivizon ose çaktivizon llogarinë me konfirmim të detyrueshëm (FR-30, NFR-08)."""
        AccessControlService.require_permission(actor, "USER_MANAGE")
        target = load_user_with_roles(db, user_id)
        if target is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Llogaria nuk u gjet.")

        if not is_active:
            if not confirmed:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Çaktivizimi i llogarisë kërkon konfirmim të shprehur (NFR-08).",
                )
            if target.id == actor.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Nuk mund ta çaktivizoni llogarinë tuaj aktive.",
                )
            if target.is_active and "ADMIN" in target.role_codes and _count_active_admins(db) <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Nuk mund të çaktivizohet administratori i fundit aktiv i platformës.",
                )

        if target.is_active == is_active:
            return target, 0, _unresolved_tickets_for_user(db, target.id)

        now = datetime.now(timezone.utc)
        old_state = "ACTIVE" if target.is_active else "INACTIVE"
        new_state = "ACTIVE" if is_active else "INACTIVE"
        target.is_active = is_active
        target.updated_at = now

        revoked = 0
        if not is_active:
            revoked = revoke_user_sessions(db, target.id)

        unresolved = _unresolved_tickets_for_user(db, target.id)
        action_code = "USER_ACTIVATED" if is_active else "USER_DEACTIVATED"
        note = ""
        if not is_active and unresolved:
            codes = ", ".join(t.code for t in unresolved)
            note = f" Tiketat e pazgjidhura për ricaktim: {codes}."

        db.add(
            AuditLog(
                actor_id=actor.id,
                entity_type="User",
                entity_id=target.id,
                action=action_code,
                old_value=old_state,
                new_value=new_state,
                description=f"Gjendja e llogarisë «{target.login_id}» u ndryshua në {new_state}.{note}",
                created_at=now,
            )
        )
        db.commit()
        refreshed = load_user_with_roles(db, target.id)
        return refreshed, revoked, unresolved  # type: ignore[return-value]

    @staticmethod
    def deactivate_user(db: Session, actor: User, user_id: str, confirmed: bool) -> tuple[User, int, list[Ticket]]:
        """Alias eksplicit i kontratës DS4_KO3."""
        return AdminService.set_user_active(db, actor, user_id, is_active=False, confirmed=confirmed)

    # --- Kategoritë (FR-32, FR-33, NFR-08) ---
    @staticmethod
    def list_categories(db: Session, actor: User) -> list[tuple[Category, int]]:
        AccessControlService.require_permission(actor, "CATEGORY_MANAGE")
        categories = list(db.scalars(select(Category).order_by(Category.is_active.desc(), Category.name)).all())
        counts: dict[str, int] = dict(
            db.execute(select(Ticket.category_id, func.count(Ticket.id)).group_by(Ticket.category_id)).all()
        )
        return [(c, int(counts.get(c.id, 0))) for c in categories]

    @staticmethod
    def create_category(db: Session, actor: User, data: CategoryInput) -> Category:
        """DS4_KO4 — Krijon kategori të re unike dhe regjistron AuditLog."""
        AccessControlService.require_permission(actor, "CATEGORY_MANAGE")
        name = data.name.strip()
        if not name:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Emërtimi i kategorisë është i detyrueshëm.",
            )
        dup = db.scalar(select(Category).where(func.lower(Category.name) == name.lower()))
        if dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Kategoria «{name}» ekziston tashmë.",
            )
        now = datetime.now(timezone.utc)
        cat = Category(name=name, description=data.description.strip(), is_active=True, created_at=now, updated_at=now)
        db.add(cat)
        db.flush()
        db.add(
            AuditLog(
                actor_id=actor.id,
                entity_type="Category",
                entity_id=cat.id,
                action="CATEGORY_CREATED",
                old_value=None,
                new_value=json.dumps({"name": cat.name, "description": cat.description, "is_active": True}, ensure_ascii=False),
                description=f"U krijua kategoria «{cat.name}».",
                created_at=now,
            )
        )
        db.commit()
        db.refresh(cat)
        return cat

    @staticmethod
    def update_category(db: Session, actor: User, category_id: str, data: CategoryUpdateInput) -> Category:
        """DS4_KO5 — Ndryshon emërtimin ose përshkrimin e kategorisë dhe regjistron AuditLog."""
        AccessControlService.require_permission(actor, "CATEGORY_MANAGE")
        cat = db.get(Category, category_id)
        if cat is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kategoria nuk u gjet.")

        old_snapshot = {"name": cat.name, "description": cat.description}
        if data.name is not None:
            new_name = data.name.strip()
            if not new_name:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Emërtimi i kategorisë nuk mund të jetë bosh.",
                )
            dup = db.scalar(select(Category).where(func.lower(Category.name) == new_name.lower(), Category.id != cat.id))
            if dup is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Kategoria «{new_name}» ekziston tashmë.",
                )
            cat.name = new_name

        if data.description is not None:
            cat.description = data.description.strip()

        new_snapshot = {"name": cat.name, "description": cat.description}
        if new_snapshot == old_snapshot:
            return cat

        now = datetime.now(timezone.utc)
        cat.updated_at = now
        db.add(
            AuditLog(
                actor_id=actor.id,
                entity_type="Category",
                entity_id=cat.id,
                action="CATEGORY_UPDATED",
                old_value=json.dumps(old_snapshot, ensure_ascii=False),
                new_value=json.dumps(new_snapshot, ensure_ascii=False),
                description=f"U përditësua kategoria «{cat.name}».",
                created_at=now,
            )
        )
        db.commit()
        db.refresh(cat)
        return cat

    @staticmethod
    def deactivate_category(db: Session, actor: User, category_id: str, confirmed: bool) -> Category:
        """DS4_KO6 — Çaktivizon kategorinë me konfirmim; tiketat/historiku/statistikat ruhen (FR-33, NFR-08)."""
        AccessControlService.require_permission(actor, "CATEGORY_MANAGE")
        if not confirmed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Çaktivizimi i kategorisë kërkon konfirmim të shprehur (NFR-08).",
            )
        cat = db.get(Category, category_id)
        if cat is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kategoria nuk u gjet.")
        if not cat.is_active:
            return cat

        now = datetime.now(timezone.utc)
        cat.is_active = False
        cat.updated_at = now
        db.add(
            AuditLog(
                actor_id=actor.id,
                entity_type="Category",
                entity_id=cat.id,
                action="CATEGORY_DEACTIVATED",
                old_value="ACTIVE",
                new_value="INACTIVE",
                description=f"U çaktivizua kategoria «{cat.name}». Tiketat ekzistuese dhe historiku ruhen.",
                created_at=now,
            )
        )
        db.commit()
        db.refresh(cat)
        return cat

    @staticmethod
    def list_audit_logs(db: Session, actor: User) -> list[AuditLog]:
        """FR-34 — Kthen regjistrin e pandryshueshëm të auditimit."""
        AccessControlService.require_permission(actor, "AUDIT_VIEW")
        stmt = select(AuditLog).options(joinedload(AuditLog.actor)).order_by(AuditLog.created_at.desc())
        return list(db.execute(stmt).unique().scalars().all())
