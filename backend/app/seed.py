"""Të dhëna demonstrative fiktive për CRSS (PA të dhëna reale të FIEK-ut)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Assignment,
    AuditLog,
    Category,
    Message,
    Notification,
    Permission,
    Role,
    RolePermission,
    Ticket,
    TicketHistory,
    User,
    UserRole,
)
from app.security import hash_password

DEMO_PASSWORD = "CrssDemo2026!"

ROLE_DEFS = [
    ("REPORTER", "Raportues", "Student ose profesor që paraqet probleme dhe ndjek tiketat personale."),
    ("STAFF", "Administratë", "Shqyrton raportimet, cakton/ricakton teknikët dhe sheh statistikat."),
    ("TECHNICIAN", "Personel teknik", "Trajton dhe zgjidh vetëm tiketat që i janë caktuar aktualisht."),
    ("ADMIN", "Administrator platforme", "Menaxhon llogaritë, rolet, kategoritë dhe regjistrin e auditimit."),
]

PERMISSION_DEFS = [
    ("TICKET_CREATE", "Krijimi i tiketave të reja (FR-05–FR-08)"),
    ("TICKET_VIEW_OWN", "Shikimi i tiketave personale (FR-10–FR-12)"),
    ("TICKET_REVIEW", "Shqyrtimi, kategorizimi, prioriteti dhe caktimi/ricaktimi (FR-13–FR-16)"),
    ("TICKET_TREAT", "Trajtimi, përditësimi dhe zgjidhja e tiketave të caktuara (FR-17–FR-21)"),
    ("STATS_VIEW", "Shikimi i përmbledhjeve statistikore (FR-35–FR-36)"),
    ("USER_MANAGE", "Menaxhimi i llogarive (FR-29–FR-30)"),
    ("ROLE_MANAGE", "Caktimi i roleve dhe lejeve (FR-31)"),
    ("CATEGORY_MANAGE", "Menaxhimi i kategorive (FR-32–FR-33)"),
    ("AUDIT_VIEW", "Shikimi i regjistrit të auditimit (FR-34)"),
]

ROLE_PERM_MAP = {
    "REPORTER": ["TICKET_CREATE", "TICKET_VIEW_OWN"],
    "STAFF": ["TICKET_REVIEW", "STATS_VIEW"],
    "TECHNICIAN": ["TICKET_TREAT"],
    "ADMIN": ["USER_MANAGE", "ROLE_MANAGE", "CATEGORY_MANAGE", "AUDIT_VIEW"],
}


def seed_database(db: Session) -> None:
    """Mbush bazën e të dhënave në mënyrë idempotente me entitete demonstrative fiktive."""
    roles: dict[str, Role] = {}
    for code, name, desc in ROLE_DEFS:
        role = db.scalar(select(Role).where(Role.code == code))
        if role is None:
            role = Role(code=code, name=name, description=desc)
            db.add(role)
            db.flush()
        roles[code] = role

    perms: dict[str, Permission] = {}
    for code, desc in PERMISSION_DEFS:
        perm = db.scalar(select(Permission).where(Permission.code == code))
        if perm is None:
            perm = Permission(code=code, description=desc)
            db.add(perm)
            db.flush()
        perms[code] = perm

    for rcode, pcodes in ROLE_PERM_MAP.items():
        for pcode in pcodes:
            exists = db.get(RolePermission, (roles[rcode].id, perms[pcode].id))
            if exists is None:
                db.add(RolePermission(role_id=roles[rcode].id, permission_id=perms[pcode].id))
    db.flush()

    if db.scalar(select(User.id).limit(1)) is not None:
        db.commit()
        return

    now = datetime.now(timezone.utc)
    pw_hash = hash_password(DEMO_PASSWORD)

    def mk_user(login_id: str, first: str, last: str, email: str, role_codes: list[str], active: bool = True) -> User:
        u = User(
            login_id=login_id,
            first_name=first,
            last_name=last,
            email=email,
            password_hash=pw_hash,
            is_active=active,
            created_at=now - timedelta(days=20),
        )
        db.add(u)
        db.flush()
        for rc in role_codes:
            db.add(UserRole(user_id=u.id, role_id=roles[rc].id, assigned_at=now - timedelta(days=20)))
        return u

    student = mk_user("ardit.krasniqi", "Ardit", "Krasniqi", "ardit.demo@crss.local", ["REPORTER"])
    prof = mk_user("besnik.hoxha", "Besnik", "Hoxha", "besnik.demo@crss.local", ["REPORTER"])
    staff = mk_user("elira.gashi", "Elira", "Gashi", "elira.demo@crss.local", ["STAFF"])
    tech1 = mk_user("flamur.berisha", "Flamur", "Berisha", "flamur.demo@crss.local", ["TECHNICIAN"])
    tech2 = mk_user("driton.shabani", "Driton", "Shabani", "driton.demo@crss.local", ["TECHNICIAN"])
    admin = mk_user("admin.crss", "Administrator", "CRSS", "admin.demo@crss.local", ["ADMIN"])

    cat_lab = Category(
        name="Pajisje dhe laboratorë",
        description="Kompjuterë, projektorë, rrjet lokal dhe pajisje laboratorike në FIEK.",
        is_active=True,
        created_at=now - timedelta(days=30),
    )
    cat_infra = Category(
        name="Infrastrukturë dhe mirëmbajtje",
        description="Ndriçim, ngrohje, dyer, karrige dhe mirëmbajtje fizike e ambienteve.",
        is_active=True,
        created_at=now - timedelta(days=30),
    )
    cat_admin = Category(
        name="Mbështetje administrative",
        description="Kërkesa për dokumente, qasje në shërbime dhe mbështetje administrative.",
        is_active=True,
        created_at=now - timedelta(days=30),
    )
    cat_sec = Category(
        name="Siguri në kampus",
        description="Situata që lidhen me sigurinë fizike ose qasjen e autorizuar në objekt.",
        is_active=True,
        created_at=now - timedelta(days=30),
    )
    cat_print = Category(
        name="Printim",
        description="Kategori e çaktivizuar për të verifikuar ruajtjen e historikut dhe statistikave.",
        is_active=False,
        created_at=now - timedelta(days=30),
    )
    db.add_all([cat_lab, cat_infra, cat_admin, cat_sec, cat_print])
    db.flush()

    # Tiketa 1: PENDING_REVIEW
    t1 = Ticket(
        code="CRSS-2026-0001",
        title="Projektori në sallën 204 nuk shfaq figurë",
        description="Projektori ndizet, por nuk pranon sinjal HDMI nga laptopi gjatë ligjëratës.",
        location="Salla 204, Kati 2",
        category_id=cat_lab.id,
        reporter_id=prof.id,
        priority=None,
        status="PENDING_REVIEW",
        created_at=now - timedelta(days=2, hours=3),
        updated_at=now - timedelta(days=2, hours=3),
    )
    # Tiketa 2: ASSIGNED
    t2 = Ticket(
        code="CRSS-2026-0002",
        title="Ndriçimi i dobët në korridorin e laboratorëve",
        description="Dy llamba LED te korridori B nuk ndizen që nga mëngjesi.",
        location="Korridori B, Kati 1",
        category_id=cat_infra.id,
        reporter_id=student.id,
        priority="MEDIUM",
        status="ASSIGNED",
        created_at=now - timedelta(days=4, hours=2),
        updated_at=now - timedelta(days=3, hours=5),
    )
    # Tiketa 3: IN_PROGRESS
    t3 = Ticket(
        code="CRSS-2026-0003",
        title="Kompjuteri PC-07 nuk lidhet në rrjet",
        description="Në laboratorin 301 mungon lidhja Ethernet në vendin e punës PC-07.",
        location="Laboratori 301, Kati 3",
        category_id=cat_lab.id,
        reporter_id=student.id,
        priority="HIGH",
        status="IN_PROGRESS",
        created_at=now - timedelta(days=6),
        updated_at=now - timedelta(days=1, hours=2),
    )
    # Tiketa 4: RESOLVED (kategori e çaktivizuar 'Printim' — provon FR-33 & FR-35)
    t4 = Ticket(
        code="CRSS-2026-0004",
        title="Mungesë e tonerit në printerin e administratës",
        description="Printeri shfaq paralajmërim për toner të ulët dhe printon faqet e zbehta.",
        location="Zyra e administratës, Kati 1",
        category_id=cat_print.id,
        reporter_id=prof.id,
        priority="LOW",
        status="RESOLVED",
        resolution_description="U zëvendësua toneri dhe u bë testi i printimit me sukses.",
        created_at=now - timedelta(days=11),
        updated_at=now - timedelta(days=9),
        resolved_at=now - timedelta(days=9),
    )
    # Tiketa 5: RESOLVED
    t5 = Ticket(
        code="CRSS-2026-0005",
        title="Brava e derës së arkivës nuk mbyllet mirë",
        description="Dera kërkon presion të shtuar për t'u mbyllur pas orarit të punës.",
        location="Hyrja e arkivës, Kati 0",
        category_id=cat_sec.id,
        reporter_id=prof.id,
        priority="URGENT",
        status="RESOLVED",
        resolution_description="U rregullua mekanizmi i bravës dhe u verifikua mbyllja e sigurt.",
        created_at=now - timedelta(days=8),
        updated_at=now - timedelta(days=7),
        resolved_at=now - timedelta(days=7),
    )
    db.add_all([t1, t2, t3, t4, t5])
    db.flush()

    db.add_all([
        Assignment(ticket_id=t2.id, assignee_id=tech1.id, assigned_by=staff.id, assigned_at=now - timedelta(days=3, hours=5)),
        Assignment(ticket_id=t3.id, assignee_id=tech1.id, assigned_by=staff.id, assigned_at=now - timedelta(days=5)),
        Assignment(ticket_id=t4.id, assignee_id=tech2.id, assigned_by=staff.id, assigned_at=now - timedelta(days=10)),
        Assignment(ticket_id=t5.id, assignee_id=tech2.id, assigned_by=staff.id, assigned_at=now - timedelta(days=7, hours=12)),
    ])

    db.add_all([
        TicketHistory(ticket_id=t1.id, actor_id=prof.id, action="CREATED", field_name="status", old_value=None, new_value="Në pritje të shqyrtimit", description="Tiketa CRSS-2026-0001 u krijua.", created_at=t1.created_at),
        TicketHistory(ticket_id=t2.id, actor_id=student.id, action="CREATED", field_name="status", old_value=None, new_value="Në pritje të shqyrtimit", description="Tiketa CRSS-2026-0002 u krijua.", created_at=t2.created_at),
        TicketHistory(ticket_id=t2.id, actor_id=staff.id, action="ASSIGNED", field_name="assignee", old_value=None, new_value=tech1.full_name, description=f"Tiketa u caktua te {tech1.full_name}.", created_at=now - timedelta(days=3, hours=5)),
        TicketHistory(ticket_id=t3.id, actor_id=student.id, action="CREATED", field_name="status", old_value=None, new_value="Në pritje të shqyrtimit", description="Tiketa CRSS-2026-0003 u krijua.", created_at=t3.created_at),
        TicketHistory(ticket_id=t3.id, actor_id=staff.id, action="ASSIGNED", field_name="assignee", old_value=None, new_value=tech1.full_name, description=f"Tiketa u caktua te {tech1.full_name}.", created_at=now - timedelta(days=5)),
        TicketHistory(ticket_id=t3.id, actor_id=tech1.id, action="STATUS_CHANGED", field_name="status", old_value="E caktuar", new_value="Në trajtim", description="Filloi kontrolli i kabllos dhe portit në switch.", created_at=now - timedelta(days=2)),
        TicketHistory(ticket_id=t3.id, actor_id=tech1.id, action="PROGRESS_UPDATE", field_name="progress", old_value=None, new_value=None, description="U zëvendësua kablloja patch; pritet testimi i shpejtësisë.", created_at=now - timedelta(days=1, hours=2)),
        TicketHistory(ticket_id=t4.id, actor_id=prof.id, action="CREATED", field_name="status", old_value=None, new_value="Në pritje të shqyrtimit", description="Tiketa CRSS-2026-0004 u krijua.", created_at=t4.created_at),
        TicketHistory(ticket_id=t4.id, actor_id=tech2.id, action="STATUS_CHANGED", field_name="status", old_value="Në trajtim", new_value="E zgjidhur", description="U zëvendësua toneri dhe u bë testi i printimit me sukses.", created_at=t4.resolved_at),
        TicketHistory(ticket_id=t5.id, actor_id=prof.id, action="CREATED", field_name="status", old_value=None, new_value="Në pritje të shqyrtimit", description="Tiketa CRSS-2026-0005 u krijua.", created_at=t5.created_at),
        TicketHistory(ticket_id=t5.id, actor_id=tech2.id, action="STATUS_CHANGED", field_name="status", old_value="Në trajtim", new_value="E zgjidhur", description="U rregullua mekanizmi i bravës dhe u verifikua mbyllja e sigurt.", created_at=t5.resolved_at),
    ])

    db.add_all([
        Message(ticket_id=t3.id, author_id=student.id, content="A mund të na njoftoni kur të rikthehet rrjeti? Kemi ushtrime pasdite.", created_at=now - timedelta(days=1, hours=5)),
        Message(ticket_id=t3.id, author_id=tech1.id, content="Jemi duke e testuar portin tani, presim ta mbyllim sot.", created_at=now - timedelta(days=1, hours=1)),
    ])

    db.add_all([
        Notification(recipient_id=tech1.id, ticket_id=t2.id, event_type="ASSIGNED", message="Ju është caktuar tiketa CRSS-2026-0002: Ndriçimi i dobët në korridorin e laboratorëve.", is_read=False, created_at=now - timedelta(days=3, hours=5)),
        Notification(recipient_id=student.id, ticket_id=t3.id, event_type="MESSAGE", message="Mesazh i ri në tiketën CRSS-2026-0003 nga Flamur Berisha.", is_read=False, created_at=now - timedelta(days=1, hours=1)),
        Notification(recipient_id=student.id, ticket_id=t2.id, event_type="STATUS_CHANGED", message="Statusi i tiketës CRSS-2026-0002 ndryshoi në «E caktuar».", is_read=True, created_at=now - timedelta(days=3, hours=5)),
    ])

    db.add_all([
        AuditLog(
            actor_id=admin.id,
            entity_type="Category",
            entity_id=cat_print.id,
            action="CATEGORY_DEACTIVATED",
            old_value="ACTIVE",
            new_value="INACTIVE",
            description="U çaktivizua kategoria «Printim». Tiketat ekzistuese dhe historiku ruhen.",
            created_at=now - timedelta(days=5),
        ),
        AuditLog(
            actor_id=admin.id,
            entity_type="User",
            entity_id=tech1.id,
            action="ROLE_ASSIGNED",
            old_value='["REPORTER"]',
            new_value='["TECHNICIAN"]',
            description="Rolet e «flamur.berisha» u caktuan si personel teknik.",
            created_at=now - timedelta(days=19),
        ),
    ])

    db.commit()
