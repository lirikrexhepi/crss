"""StatsService — përmbledhjet statistikore për SC-05 / UC5 (FR-04, FR-35, FR-36)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import TICKET_STATUS_LABELS, VALID_STATUSES, Category, Ticket, User
from app.schemas import StatBucket, StatsResponse
from app.security import AccessControlService


class StatsService:
    """Shërbimi i statistikave (DS5_KO1 dhe DS5_KO2)."""

    @staticmethod
    def validate_date_range(actor: User, start_date: date | None, end_date: date | None) -> tuple[date, date]:
        """DS5_KO1 — Kontrollon autorizimin dhe vlefshmërinë e periudhës."""
        AccessControlService.require_permission(actor, "STATS_VIEW")
        if start_date is None or end_date is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Përcaktoni të dyja datat: datën e fillimit dhe datën e përfundimit.",
            )
        if start_date > end_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Data e fillimit nuk mund të jetë pas datës së përfundimit. Korrigjoni periudhën.",
            )
        return start_date, end_date

    @staticmethod
    def get_statistics(db: Session, actor: User, start_date: date | None, end_date: date | None) -> StatsResponse:
        """DS5_KO2 — Numëron tiketat sipas statusit dhe kategorisë (përfshirë të çaktivizuarat)."""
        start_d, end_d = StatsService.validate_date_range(actor, start_date, end_date)
        lower_dt = datetime.combine(start_d, time.min, tzinfo=timezone.utc)
        upper_dt = datetime.combine(end_d + timedelta(days=1), time.min, tzinfo=timezone.utc)

        stmt = (
            select(Ticket)
            .options(joinedload(Ticket.category))
            .where(Ticket.created_at >= lower_dt, Ticket.created_at < upper_dt)
        )
        tickets = list(db.execute(stmt).unique().scalars().all())

        status_counts: dict[str, int] = {code: 0 for code in VALID_STATUSES}
        category_counts: dict[str, tuple[str, bool, int]] = {}

        for t in tickets:
            status_counts[t.status] = status_counts.get(t.status, 0) + 1
            prev = category_counts.get(t.category_id)
            if prev is None:
                category_counts[t.category_id] = (t.category.name, t.category.is_active, 1)
            else:
                category_counts[t.category_id] = (prev[0], prev[1], prev[2] + 1)

        all_active_cats = list(db.scalars(select(Category).where(Category.is_active.is_(True))).all())
        for cat in all_active_cats:
            if cat.id not in category_counts and len(tickets) > 0:
                category_counts[cat.id] = (cat.name, True, 0)

        by_status = [
            StatBucket(key=code, label=TICKET_STATUS_LABELS[code], count=status_counts[code], is_active=True)
            for code in VALID_STATUSES
        ]
        by_category = sorted(
            [
                StatBucket(key=cid, label=name, count=count, is_active=is_active)
                for cid, (name, is_active, count) in category_counts.items()
            ],
            key=lambda b: (-b.count, b.label),
        )
        total = len(tickets)
        msg = "Nuk u gjetën raportime për këtë periudhë." if total == 0 else None
        return StatsResponse(
            start_date=start_d,
            end_date=end_d,
            total=total,
            by_status=by_status,
            by_category=by_category,
            message=msg,
        )
