"""Testet e automatizuara për CRSS API, RBAC, ciklin e tiketës, UC4 dhe statistikat."""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

TEST_DB = Path(__file__).parent / "test_crss.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["CRSS_AUTO_SEED"] = "false"

from app import database, main as app_main  # noqa: E402
from app.models import AuditLog, User  # noqa: E402
from app.seed import DEMO_PASSWORD, seed_database  # noqa: E402


@pytest.fixture()
def client():
    if TEST_DB.exists():
        TEST_DB.unlink()
    engine = create_engine(f"sqlite:///{TEST_DB.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    database.engine = engine
    database.SessionLocal = TestingSession
    app_main.SessionLocal = TestingSession
    database.init_db(engine)

    with TestingSession() as db:
        seed_database(db)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app_main.app.dependency_overrides[database.get_db] = override_get_db
    with TestClient(app_main.app) as tc:
        yield tc, TestingSession
    app_main.app.dependency_overrides.clear()
    engine.dispose()
    if TEST_DB.exists():
        TEST_DB.unlink()


def _login(tc: TestClient, login_id: str, password: str = DEMO_PASSWORD) -> dict[str, str]:
    resp = tc.post("/api/auth/login", json={"login_id": login_id, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_auth_password_hashing_and_role_separation(client):
    tc, SessionMaker = client
    with SessionMaker() as db:
        u = db.query(User).filter(User.login_id == "ardit.krasniqi").one()
        assert u.password_hash.startswith("scrypt$")
        assert DEMO_PASSWORD not in u.password_hash

    bad = tc.post("/api/auth/login", json={"login_id": "ardit.krasniqi", "password": "wrong"})
    assert bad.status_code == 401

    reg = tc.post(
        "/api/auth/register",
        json={
            "first_name": "Blera",
            "last_name": "Kelmendi",
            "login_id": "blera.kelmendi",
            "email": "blera@example.local",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["roles"] == ["REPORTER"]

    dup = tc.post(
        "/api/auth/register",
        json={
            "first_name": "Test",
            "last_name": "Dup",
            "login_id": "blera.kelmendi",
            "password": "StrongPassword123!",
        },
    )
    assert dup.status_code == 409

    # Logout ends session
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    assert tc.post("/api/auth/logout", headers=headers).status_code == 200
    assert tc.get("/api/auth/me", headers=headers).status_code == 401

    # Platform admin does NOT gain ticket-treatment rights automatically (FR-04)
    admin_h = _login(tc, "admin.crss")
    assert tc.get("/api/tickets/assigned", headers=admin_h).status_code == 403


def test_ticket_create_valid_invalid_and_privacy(client):
    tc, _ = client
    student_h = _login(tc, "ardit.krasniqi")
    prof_h = _login(tc, "besnik.hoxha")

    # Invalid empty submission rejected (FR-07)
    invalid = tc.post("/api/tickets", headers=student_h, json={"title": "", "description": "", "category_id": "", "location": ""})
    assert invalid.status_code == 422
    assert "fields" in invalid.json()["detail"]

    # Inactive category rejected (FR-06, FR-33)
    admin_h = _login(tc, "admin.crss")
    all_cats = tc.get("/api/admin/categories", headers=admin_h).json()
    inactive_cat = next(c for c in all_cats if not c["is_active"])
    bad_cat = tc.post(
        "/api/tickets",
        headers=student_h,
        json={"title": "Test", "description": "Test desc", "category_id": inactive_cat["id"], "location": "Salla 1"},
    )
    assert bad_cat.status_code == 422

    # Valid ticket creation (FR-08, FR-27)
    active_cats = tc.get("/api/categories/active", headers=student_h).json()
    assert all(c["is_active"] for c in active_cats)
    created = tc.post(
        "/api/tickets",
        headers=student_h,
        json={
            "title": "Dritarja në sallën 105 nuk mbyllet",
            "description": "Mekanizmi i dritares është dëmtuar.",
            "category_id": active_cats[0]["id"],
            "location": "Salla 105",
        },
    )
    assert created.status_code == 201
    tid = created.json()["id"]
    assert created.json()["status"] == "PENDING_REVIEW"
    assert len(created.json()["history"]) == 1

    # Another reporter cannot view someone else's ticket (FR-04)
    assert tc.get(f"/api/tickets/{tid}", headers=prof_h).status_code == 403


def test_full_ticket_lifecycle_and_forbidden_transitions(client):
    tc, _ = client
    student_h = _login(tc, "ardit.krasniqi")
    staff_h = _login(tc, "elira.gashi")
    tech1_h = _login(tc, "flamur.berisha")
    tech2_h = _login(tc, "driton.shabani")

    cats = tc.get("/api/categories/active", headers=student_h).json()
    tid = tc.post(
        "/api/tickets",
        headers=student_h,
        json={"title": "Kabllo e dëmtuar", "description": "Mungon lidhja LAN.", "category_id": cats[0]["id"], "location": "Lab 202"},
    ).json()["id"]

    # Tech cannot start unassigned ticket (FR-18, FR-21)
    assert tc.post(f"/api/tickets/{tid}/start", headers=tech1_h).status_code == 403

    # Staff sets priority & assigns tech1
    techs = tc.get("/api/technicians", headers=staff_h).json()
    tech1 = next(t for t in techs if t["login_id"] == "flamur.berisha")
    tech2 = next(t for t in techs if t["login_id"] == "driton.shabani")
    assert tc.patch(f"/api/tickets/{tid}/review", headers=staff_h, json={"priority": "HIGH"}).status_code == 200
    assigned = tc.post(f"/api/tickets/{tid}/assign", headers=staff_h, json={"technician_id": tech1["id"]})
    assert assigned.status_code == 200
    assert assigned.json()["status"] == "ASSIGNED"

    # Unassigned tech2 cannot start treatment (FR-18)
    assert tc.post(f"/api/tickets/{tid}/start", headers=tech2_h).status_code == 403

    # Cannot resolve directly from ASSIGNED (FR-21)
    assert tc.post(f"/api/tickets/{tid}/resolve", headers=tech1_h, json={"resolution_description": "Test"}).status_code == 400

    # Start treatment -> IN_PROGRESS
    assert tc.post(f"/api/tickets/{tid}/start", headers=tech1_h).json()["status"] == "IN_PROGRESS"

    # Reassign keeps status IN_PROGRESS and switches access (FR-16)
    reassigned = tc.post(f"/api/tickets/{tid}/assign", headers=staff_h, json={"technician_id": tech2["id"]})
    assert reassigned.status_code == 200
    assert reassigned.json()["status"] == "IN_PROGRESS"
    assert len(reassigned.json()["assignments"]) == 2
    assert tc.post(f"/api/tickets/{tid}/progress", headers=tech1_h, json={"description": "S'duhet të lejohet"}).status_code == 403

    # Progress update & empty resolution rejected (FR-19, FR-20)
    assert tc.post(f"/api/tickets/{tid}/progress", headers=tech2_h, json={"description": "Po ndërrohet konektori."}).status_code == 200
    assert tc.post(f"/api/tickets/{tid}/resolve", headers=tech2_h, json={"resolution_description": "   "}).status_code == 422

    # Valid resolution -> RESOLVED
    resolved = tc.post(f"/api/tickets/{tid}/resolve", headers=tech2_h, json={"resolution_description": "Konektori RJ45 u zëvendësua."})
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "RESOLVED"

    # Cannot reassign RESOLVED ticket (FR-16)
    assert tc.post(f"/api/tickets/{tid}/assign", headers=staff_h, json={"technician_id": tech1["id"]}).status_code == 400


def test_uc4_admin_contracts_audit_and_immediate_session_effect(client):
    tc, SessionMaker = client
    admin_h = _login(tc, "admin.crss")
    student_h = _login(tc, "ardit.krasniqi")
    tech1_h = _login(tc, "flamur.berisha")

    # Non-admin denied access to UI-06 endpoints (FR-04)
    assert tc.get("/api/admin/users", headers=student_h).status_code == 403
    assert tc.get("/api/admin/audit-logs", headers=tech1_h).status_code == 403

    users = tc.get("/api/admin/users", headers=admin_h).json()
    assert all("password_hash" not in u for u in users)
    tech1 = next(u for u in users if u["login_id"] == "flamur.berisha")

    # DS4_KO1: Duplicate login_id rejected with 409
    dup = tc.patch(f"/api/admin/users/{tech1['id']}", headers=admin_h, json={"login_id": "besnik.hoxha"})
    assert dup.status_code == 409
    valid_upd = tc.patch(f"/api/admin/users/{tech1['id']}", headers=admin_h, json={"first_name": "Flamur-Test"})
    assert valid_upd.status_code == 200
    assert valid_upd.json()["first_name"] == "Flamur-Test"

    # DS4_KO2: Role change takes immediate effect on existing session (FR-31)
    assert tc.get("/api/tickets/assigned", headers=tech1_h).status_code == 200
    role_chg = tc.put(f"/api/admin/users/{tech1['id']}/roles", headers=admin_h, json={"role_codes": ["REPORTER"]})
    assert role_chg.status_code == 200
    assert tc.get("/api/tickets/assigned", headers=tech1_h).status_code == 403
    # Restore role for deactivation test
    assert tc.put(f"/api/admin/users/{tech1['id']}/roles", headers=admin_h, json={"role_codes": ["TECHNICIAN"]}).status_code == 200

    # DS4_KO3: Unconfirmed deactivation refused (NFR-08)
    no_confirm = tc.patch(f"/api/admin/users/{tech1['id']}/status", headers=admin_h, json={"is_active": False, "confirmed": False})
    assert no_confirm.status_code == 400
    assert tc.get("/api/auth/me", headers=tech1_h).status_code == 200

    # Confirmed deactivation invalidates existing session & preserves unresolved tickets (FR-30)
    deact = tc.patch(f"/api/admin/users/{tech1['id']}/status", headers=admin_h, json={"is_active": False, "confirmed": True})
    assert deact.status_code == 200
    body = deact.json()
    assert body["revoked_sessions"] >= 1
    assert len(body["unresolved_ticket_ids"]) >= 1
    assert body["warning"] is not None
    assert tc.get("/api/auth/me", headers=tech1_h).status_code == 401
    assert tc.post("/api/auth/login", json={"login_id": "flamur.berisha", "password": DEMO_PASSWORD}).status_code == 401

    # DS4_KO4 / KO5 / KO6: Category lifecycle
    created_cat = tc.post("/api/admin/categories", headers=admin_h, json={"name": "Rrjeti Wi-Fi", "description": "Pikat e qasjes Wi-Fi"})
    assert created_cat.status_code == 201
    cid = created_cat.json()["id"]
    assert tc.post("/api/admin/categories", headers=admin_h, json={"name": "rrjeti wi-fi"}).status_code == 409
    assert tc.patch(f"/api/admin/categories/{cid}", headers=admin_h, json={"description": "Përditësuar"}).status_code == 200
    assert tc.post(f"/api/admin/categories/{cid}/deactivate", headers=admin_h, json={"confirmed": False}).status_code == 400
    assert tc.post(f"/api/admin/categories/{cid}/deactivate", headers=admin_h, json={"confirmed": True}).json()["is_active"] is False

    # AuditLog recorded all changes and persisted (FR-34, NFR-12)
    logs = tc.get("/api/admin/audit-logs", headers=admin_h).json()
    actions = {l["action"] for l in logs}
    assert {"USER_UPDATED", "ROLE_ASSIGNED", "USER_DEACTIVATED", "CATEGORY_CREATED", "CATEGORY_UPDATED", "CATEGORY_DEACTIVATED"} <= actions
    with SessionMaker() as db:
        assert db.query(AuditLog).count() >= 6


def test_stats_date_validation_and_inactive_category_inclusion(client):
    tc, _ = client
    staff_h = _login(tc, "elira.gashi")
    student_h = _login(tc, "ardit.krasniqi")

    assert tc.get("/api/stats?start_date=2026-12-01&end_date=2026-12-31", headers=student_h).status_code == 403
    assert tc.get("/api/stats?start_date=2026-12-31&end_date=2026-12-01", headers=staff_h).status_code == 422

    today = date.today()
    start = (today - timedelta(days=30)).isoformat()
    end = today.isoformat()
    res = tc.get(f"/api/stats?start_date={start}&end_date={end}", headers=staff_h)
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 5
    assert sum(b["count"] for b in data["by_status"]) == 5
    assert sum(b["count"] for b in data["by_category"]) == 5
    # Inactive category 'Printim' with ticket must still appear (FR-35)
    assert any(b["label"] == "Printim" and not b["is_active"] and b["count"] == 1 for b in data["by_category"])

    empty = tc.get("/api/stats?start_date=2024-01-01&end_date=2024-01-31", headers=staff_h)
    assert empty.status_code == 200
    assert empty.json()["total"] == 0
    assert empty.json()["message"] is not None
