"""TicketService — logjika e biznesit për SC-01 (UC1), SC-02 (UC2) dhe SC-03 (UC3).

Emrat e metodave përputhen me CRSS_Fjalori.txt, DS1_KO1–KO3 (Luri),
DS2_KO1–KO4 (Lind) dhe DS3_KO1–KO6 (Milot).
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    PRIORITY_LABELS,
    TICKET_STATUS_LABELS,
    VALID_PRIORITIES,
    Assignment,
    Category,
    Message,
    Notification,
    Ticket,
    TicketHistory,
    User,
    UserRole,
)
from app.schemas import ReviewChange, TicketInput
from app.security import AccessControlService, load_user_with_roles


def _generate_ticket_code(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    existing = db.scalars(select(Ticket.code).where(Ticket.code.like(f"CRSS-{year}-%"))).all()
    max_num = 0
    for code in existing:
        try:
            max_num = max(max_num, int(code.split("-")[-1]))
        except ValueError:
            continue
    return f"CRSS-{year}-{max_num + 1:04d}"


def _load_ticket_full(db: Session, ticket_id: str) -> Ticket | None:
    stmt = (
        select(Ticket)
        .options(
            joinedload(Ticket.category),
            joinedload(Ticket.reporter),
            joinedload(Ticket.assignments).joinedload(Assignment.assignee),
            joinedload(Ticket.assignments).joinedload(Assignment.assigner),
            joinedload(Ticket.messages).joinedload(Message.author),
            joinedload(Ticket.history).joinedload(TicketHistory.actor),
        )
        .where(Ticket.id == ticket_id)
    )
    return db.execute(stmt).unique().scalar_one_or_none()


class TicketService:
    """Shërbimi qendror për raportimin, shqyrtimin, caktimin, trajtimin dhe njoftimet."""

    # --- DS1 / SC-01 (Raportimi) ---
    @staticmethod
    def get_active_categories(db: Session) -> list[Category]:
        """DS1_KO1 — Kthen vetëm kategoritë aktive."""
        return list(db.scalars(select(Category).where(Category.is_active.is_(True)).order_by(Category.name)).all())

    @staticmethod
    def create_ticket(db: Session, actor: User, data: TicketInput) -> Ticket:
        """DS1_KO2 — Krijon tiketën në statusin 'Në pritje të shqyrtimit' dhe TicketHistory atomikisht."""
        AccessControlService.require_permission(
            actor,
            "TICKET_CREATE",
            "Vetëm raportuesit (student/profesor) mund të paraqesin tiketa të reja.",
        )

        errors: dict[str, str] = {}
        title = data.title.strip()
        description = data.description.strip()
        location = data.location.strip()
        category_id = data.category_id.strip()

        if not title:
            errors["title"] = "Plotësoni titullin e problemit."
        if not description:
            errors["description"] = "Plotësoni përshkrimin e problemit."
        if not location:
            errors["location"] = "Plotësoni vendndodhjen e problemit."
        category = None
        if not category_id:
            errors["category_id"] = "Zgjidhni një kategori aktive."
        else:
            category = db.get(Category, category_id)
            if category is None or not category.is_active:
                errors["category_id"] = "Kategoria e zgjedhur nuk ekziston ose është çaktivizuar."

        if errors:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"message": "Ju lutem korrigjoni fushat e shënuara.", "fields": errors},
            )

        now = datetime.now(timezone.utc)
        ticket = Ticket(
            code=_generate_ticket_code(db),
            title=title,
            description=description,
            location=location,
            category_id=category.id,  # type: ignore[union-attr]
            reporter_id=actor.id,
            status="PENDING_REVIEW",
            created_at=now,
            updated_at=now,
        )
        db.add(ticket)
        db.flush()

        db.add(
            TicketHistory(
                ticket_id=ticket.id,
                actor_id=actor.id,
                action="CREATED",
                field_name="status",
                old_value=None,
                new_value=TICKET_STATUS_LABELS["PENDING_REVIEW"],
                description=f"Tiketa {ticket.code} u krijua në kategorinë «{category.name}».",  # type: ignore[union-attr]
                created_at=now,
            )
        )
        db.commit()
        return _load_ticket_full(db, ticket.id)  # type: ignore[return-value]

    @staticmethod
    def get_my_tickets(db: Session, actor: User) -> list[Ticket]:
        """FR-10 — Kthen vetëm tiketat e krijuara nga raportuesi i autentikuar."""
        AccessControlService.require_permission(actor, "TICKET_VIEW_OWN")
        stmt = (
            select(Ticket)
            .options(
                joinedload(Ticket.category),
                joinedload(Ticket.reporter),
                joinedload(Ticket.assignments).joinedload(Assignment.assignee),
            )
            .where(Ticket.reporter_id == actor.id)
            .order_by(Ticket.created_at.desc())
        )
        return list(db.execute(stmt).unique().scalars().all())

    @staticmethod
    def get_ticket_details(db: Session, actor: User, ticket_id: str) -> Ticket:
        """DS1_KO3 — Kthen detajet e tiketës vetëm pas kontrollit të autorizimit (FR-04, FR-11, FR-28)."""
        ticket = _load_ticket_full(db, ticket_id)
        if ticket is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tiketa nuk u gjet.")
        if not AccessControlService.can_view_ticket(actor, ticket):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Nuk keni qasje në këtë tiketë.",
            )
        return ticket

    # --- DS2 / SC-02 (Shqyrtimi dhe caktimi) ---
    @staticmethod
    def get_pending_tickets(db: Session, actor: User) -> list[Ticket]:
        """DS2_KO1 — Kthen tiketat me status 'Në pritje të shqyrtimit' për administratën."""
        AccessControlService.require_permission(actor, "TICKET_REVIEW")
        stmt = (
            select(Ticket)
            .options(
                joinedload(Ticket.category),
                joinedload(Ticket.reporter),
                joinedload(Ticket.assignments).joinedload(Assignment.assignee),
            )
            .where(Ticket.status == "PENDING_REVIEW")
            .order_by(Ticket.created_at.desc())
        )
        return list(db.execute(stmt).unique().scalars().all())

    @staticmethod
    def get_all_review_tickets(db: Session, actor: User) -> list[Ticket]:
        """Kthen të gjitha tiketat për shqyrtim dhe ricaktim (përfshirë të pazgjidhurat me teknik joaktiv — FR-30)."""
        AccessControlService.require_permission(actor, "TICKET_REVIEW")
        stmt = (
            select(Ticket)
            .options(
                joinedload(Ticket.category),
                joinedload(Ticket.reporter),
                joinedload(Ticket.assignments).joinedload(Assignment.assignee),
            )
            .order_by(Ticket.created_at.desc())
        )
        return list(db.execute(stmt).unique().scalars().all())

    @staticmethod
    def get_active_technicians(db: Session, actor: User) -> list[User]:
        AccessControlService.require_permission(actor, "TICKET_REVIEW")
        stmt = (
            select(User)
            .join(UserRole, User.id == UserRole.user_id)
            .options(joinedload(User.role_links).joinedload(UserRole.role))
            .where(User.is_active.is_(True))
            .order_by(User.first_name, User.last_name)
        )
        users = db.execute(stmt).unique().scalars().all()
        return [u for u in users if "TECHNICIAN" in u.role_codes]

    @staticmethod
    def update_category_priority(db: Session, actor: User, ticket_id: str, change: ReviewChange) -> Ticket:
        """DS2_KO2 — Korrigjon kategorinë dhe/ose prioritetin dhe regjistron TicketHistory (FR-14, FR-15, FR-27)."""
        AccessControlService.require_permission(actor, "TICKET_REVIEW")
        ticket = _load_ticket_full(db, ticket_id)
        if ticket is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tiketa nuk u gjet.")
        if ticket.status == "RESOLVED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tiketa e zgjidhur nuk mund të rikategorizohet ose të ndryshohet.",
            )

        now = datetime.now(timezone.utc)
        changed = False

        if change.category_id is not None:
            new_cat = db.get(Category, change.category_id)
            if new_cat is None or not new_cat.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Kategoria e re nuk ekziston ose është çaktivizuar.",
                )
            if new_cat.id != ticket.category_id:
                old_name = ticket.category.name
                ticket.category_id = new_cat.id
                db.add(
                    TicketHistory(
                        ticket_id=ticket.id,
                        actor_id=actor.id,
                        action="CATEGORY_CHANGED",
                        field_name="category",
                        old_value=old_name,
                        new_value=new_cat.name,
                        description=f"Kategoria u ndryshua nga «{old_name}» në «{new_name_safe(new_cat.name)}».",
                        created_at=now,
                    )
                )
                changed = True

        if change.priority is not None:
            if change.priority not in VALID_PRIORITIES:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Prioriteti i zgjedhur nuk është i vlefshëm.",
                )
            if change.priority != ticket.priority:
                old_p = PRIORITY_LABELS.get(ticket.priority, "I pacaktuar") if ticket.priority else "I pacaktuar"
                new_p = PRIORITY_LABELS[change.priority]
                ticket.priority = change.priority
                db.add(
                    TicketHistory(
                        ticket_id=ticket.id,
                        actor_id=actor.id,
                        action="PRIORITY_CHANGED",
                        field_name="priority",
                        old_value=old_p,
                        new_value=new_p,
                        description=f"Prioriteti u ndryshua nga «{old_p}» në «{new_p}».",
                        created_at=now,
                    )
                )
                changed = True

        if changed:
            ticket.updated_at = now
            db.commit()
        return _load_ticket_full(db, ticket.id)  # type: ignore[return-value]

    @staticmethod
    def assign_ticket(db: Session, actor: User, ticket_id: str, technician_id: str) -> Assignment:
        """DS2_KO3 — Caktimi fillestar (PENDING_REVIEW -> ASSIGNED) ose ricaktimi (ruan statusin)."""
        AccessControlService.require_permission(actor, "TICKET_REVIEW")
        ticket = _load_ticket_full(db, ticket_id)
        if ticket is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tiketa nuk u gjet.")
        if ticket.status == "RESOLVED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tiketa me status «E zgjidhur» nuk mund të ricaktohet.",
            )

        tech = load_user_with_roles(db, technician_id)
        if tech is None or not tech.is_active or "TECHNICIAN" not in tech.role_codes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Personeli teknik i zgjedhur nuk është aktiv ose nuk ka rolin teknik.",
            )

        current = ticket.current_assignment
        if current is not None and current.assignee_id == tech.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tiketa i është caktuar tashmë këtij anëtari të personelit teknik.",
            )

        now = datetime.now(timezone.utc)
        old_assignee_name = current.assignee.full_name if current is not None else None
        is_initial = ticket.status == "PENDING_REVIEW" and current is None

        if current is not None:
            current.ended_at = now
            db.flush()

        assignment = Assignment(
            ticket_id=ticket.id,
            assignee_id=tech.id,
            assigned_by=actor.id,
            assigned_at=now,
            ended_at=None,
        )
        db.add(assignment)

        if is_initial:
            ticket.status = "ASSIGNED"
            db.add(
                TicketHistory(
                    ticket_id=ticket.id,
                    actor_id=actor.id,
                    action="ASSIGNED",
                    field_name="assignee",
                    old_value=None,
                    new_value=tech.full_name,
                    description=f"Tiketa u caktua te {tech.full_name}.",
                    created_at=now,
                )
            )
            db.add(
                TicketHistory(
                    ticket_id=ticket.id,
                    actor_id=actor.id,
                    action="STATUS_CHANGED",
                    field_name="status",
                    old_value=TICKET_STATUS_LABELS["PENDING_REVIEW"],
                    new_value=TICKET_STATUS_LABELS["ASSIGNED"],
                    description="Statusi u ndryshua nga «Në pritje të shqyrtimit» në «E caktuar».",
                    created_at=now,
                )
            )
            db.add(
                Notification(
                    recipient_id=ticket.reporter_id,
                    ticket_id=ticket.id,
                    event_type="STATUS_CHANGED",
                    message=f"Statusi i tiketës {ticket.code} ndryshoi në «E caktuar».",
                    created_at=now,
                )
            )
        else:
            db.add(
                TicketHistory(
                    ticket_id=ticket.id,
                    actor_id=actor.id,
                    action="REASSIGNED",
                    field_name="assignee",
                    old_value=old_assignee_name,
                    new_value=tech.full_name,
                    description=f"Tiketa u ricaktua nga {old_assignee_name} te {tech.full_name}. Statusi mbeti «{TICKET_STATUS_LABELS[ticket.status]}».",
                    created_at=now,
                )
            )

        db.add(
            Notification(
                recipient_id=tech.id,
                ticket_id=ticket.id,
                event_type="ASSIGNED",
                message=f"Ju është caktuar tiketa {ticket.code}: {ticket.title}.",
                created_at=now,
            )
        )
        ticket.updated_at = now
        db.commit()
        db.refresh(assignment)
        return assignment

    @staticmethod
    def request_clarification(db: Session, actor: User, ticket_id: str, content: str) -> Message:
        """DS2_KO4 — Kërkon sqarim përmes mesazhit pa ndryshuar statusin."""
        AccessControlService.require_permission(actor, "TICKET_REVIEW")
        return TicketService.send_message(db, actor, ticket_id, content)

    # --- DS3 / SC-03 (Trajtimi, mesazhet dhe njoftimet) ---
    @staticmethod
    def get_assigned_tickets(db: Session, actor: User) -> list[Ticket]:
        """DS3_KO1 — Kthen vetëm tiketat që i janë caktuar aktualisht teknikut."""
        AccessControlService.require_permission(actor, "TICKET_TREAT")
        stmt = (
            select(Ticket)
            .join(Assignment, Assignment.ticket_id == Ticket.id)
            .options(
                joinedload(Ticket.category),
                joinedload(Ticket.reporter),
                joinedload(Ticket.assignments).joinedload(Assignment.assignee),
            )
            .where(Assignment.assignee_id == actor.id, Assignment.ended_at.is_(None))
            .order_by(Ticket.updated_at.desc())
        )
        return list(db.execute(stmt).unique().scalars().all())

    @staticmethod
    def start_treatment(db: Session, actor: User, ticket_id: str) -> Ticket:
        """DS3_KO2 — ASSIGNED -> IN_PROGRESS vetëm nga personeli teknik përgjegjës aktual."""
        ticket = _load_ticket_full(db, ticket_id)
        if ticket is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tiketa nuk u gjet.")
        AccessControlService.require_current_assignee(actor, ticket)
        if ticket.status != "ASSIGNED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Fillimi i trajtimit lejohet vetëm nga statusi «E caktuar» (statusi aktual: «{TICKET_STATUS_LABELS[ticket.status]}»).",
            )
        now = datetime.now(timezone.utc)
        ticket.status = "IN_PROGRESS"
        ticket.updated_at = now
        db.add(
            TicketHistory(
                ticket_id=ticket.id,
                actor_id=actor.id,
                action="STATUS_CHANGED",
                field_name="status",
                old_value=TICKET_STATUS_LABELS["ASSIGNED"],
                new_value=TICKET_STATUS_LABELS["IN_PROGRESS"],
                description="Personeli teknik filloi trajtimin e tiketës.",
                created_at=now,
            )
        )
        db.add(
            Notification(
                recipient_id=ticket.reporter_id,
                ticket_id=ticket.id,
                event_type="STATUS_CHANGED",
                message=f"Statusi i tiketës {ticket.code} ndryshoi në «Në trajtim».",
                created_at=now,
            )
        )
        db.commit()
        return _load_ticket_full(db, ticket.id)  # type: ignore[return-value]

    @staticmethod
    def add_progress_update(db: Session, actor: User, ticket_id: str, description: str) -> TicketHistory:
        """DS3_KO3 — Shton përditësim trajtimi në TicketHistory (FR-19, FR-27)."""
        ticket = _load_ticket_full(db, ticket_id)
        if ticket is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tiketa nuk u gjet.")
        AccessControlService.require_current_assignee(actor, ticket)
        if ticket.status != "IN_PROGRESS":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Përditësimet e trajtimit lejohen vetëm kur tiketa është «Në trajtim».",
            )
        clean = description.strip()
        if not clean:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Shkruani përshkrimin e përditësimit të trajtimit.",
            )
        now = datetime.now(timezone.utc)
        entry = TicketHistory(
            ticket_id=ticket.id,
            actor_id=actor.id,
            action="PROGRESS_UPDATE",
            field_name="progress",
            old_value=None,
            new_value=None,
            description=clean,
            created_at=now,
        )
        ticket.updated_at = now
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return entry

    @staticmethod
    def send_message(db: Session, actor: User, ticket_id: str, content: str) -> Message:
        """DS3_KO4 — Dërgon mesazh dhe njofton palët e tjera (përveç autorit — FR-22, FR-25)."""
        ticket = _load_ticket_full(db, ticket_id)
        if ticket is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tiketa nuk u gjet.")
        if not AccessControlService.can_message_ticket(actor, ticket):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Nuk keni qasje për të dërguar mesazhe në këtë tiketë.",
            )
        clean = content.strip()
        if not clean:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Mesazhi nuk mund të jetë bosh.",
            )
        now = datetime.now(timezone.utc)
        msg = Message(ticket_id=ticket.id, author_id=actor.id, content=clean, created_at=now)
        db.add(msg)
        ticket.updated_at = now

        recipients: set[str] = {ticket.reporter_id}
        current = ticket.current_assignment
        if current is not None:
            recipients.add(current.assignee_id)
        recipients.discard(actor.id)

        for rid in recipients:
            db.add(
                Notification(
                    recipient_id=rid,
                    ticket_id=ticket.id,
                    event_type="MESSAGE",
                    message=f"Mesazh i ri në tiketën {ticket.code} nga {actor.full_name}.",
                    created_at=now,
                )
            )
        db.commit()
        db.refresh(msg)
        return msg

    @staticmethod
    def resolve_ticket(db: Session, actor: User, ticket_id: str, resolution_description: str) -> Ticket:
        """DS3_KO5 — IN_PROGRESS -> RESOLVED me përshkrim të detyrueshëm të zgjidhjes (FR-20, FR-21)."""
        ticket = _load_ticket_full(db, ticket_id)
        if ticket is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tiketa nuk u gjet.")
        AccessControlService.require_current_assignee(actor, ticket)
        if ticket.status != "IN_PROGRESS":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Zgjidhja lejohet vetëm nga statusi «Në trajtim» (statusi aktual: «{TICKET_STATUS_LABELS[ticket.status]}»).",
            )
        clean = resolution_description.strip()
        if not clean:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Plotësoni përshkrimin e zgjidhjes përpara mbylljes së tiketës.",
            )
        now = datetime.now(timezone.utc)
        ticket.status = "RESOLVED"
        ticket.resolution_description = clean
        ticket.resolved_at = now
        ticket.updated_at = now
        db.add(
            TicketHistory(
                ticket_id=ticket.id,
                actor_id=actor.id,
                action="STATUS_CHANGED",
                field_name="status",
                old_value=TICKET_STATUS_LABELS["IN_PROGRESS"],
                new_value=TICKET_STATUS_LABELS["RESOLVED"],
                description=f"Tiketa u shënua «E zgjidhur». Përshkrimi: {clean}",
                created_at=now,
            )
        )
        db.add(
            Notification(
                recipient_id=ticket.reporter_id,
                ticket_id=ticket.id,
                event_type="STATUS_CHANGED",
                message=f"Tiketa {ticket.code} është shënuar «E zgjidhur».",
                created_at=now,
            )
        )
        db.commit()
        return _load_ticket_full(db, ticket.id)  # type: ignore[return-value]

    @staticmethod
    def list_notifications(db: Session, actor: User) -> list[Notification]:
        stmt = (
            select(Notification)
            .options(joinedload(Notification.ticket))
            .where(Notification.recipient_id == actor.id)
            .order_by(Notification.created_at.desc())
        )
        return list(db.execute(stmt).unique().scalars().all())

    @staticmethod
    def mark_notification_as_read(db: Session, actor: User, notification_id: str) -> Notification:
        """DS3_KO6 — Shënon njoftimin personal si të lexuar pa ndryshuar tiketën (FR-26)."""
        notif = db.execute(
            select(Notification).options(joinedload(Notification.ticket)).where(Notification.id == notification_id)
        ).unique().scalar_one_or_none()
        if notif is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Njoftimi nuk u gjet.")
        if notif.recipient_id != actor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Nuk keni qasje në këtë njoftim.",
            )
        notif.is_read = True
        db.commit()
        db.refresh(notif)
        return notif


def new_name_safe(value: str) -> str:
    return value
