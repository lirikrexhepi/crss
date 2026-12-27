# CRSS — Campus Report & Support System (FIEK, UP)

Platformë web e pavarur për raportimin, shqyrtimin, caktimin, trajtimin dhe administrimin e problemeve teknike e infrastrukturore në **Fakultetin e Inxhinierisë Elektrike dhe Kompjuterike (FIEK)** — Universiteti i Prishtinës.

> **Statusi (Faza 3 — 27.12.2026):** Kod bazë i ekzekutueshëm (*MVP base codebase*) që mbulon 12 entitetet e fjalorit të përbashkët, shërbimet `TicketService`, `AccessControlService`, `AdminService` (UC4) dhe `StatsService`, ndërfaqet `UI-01`–`UI-09` në shqip dhe testet bazë të automatizuara. **Nuk përdor të dhëna reale të FIEK-ut dhe nuk varet nga SEMS.**

## Teknologjitë e konfirmuara
- **Frontend:** React 18 + TypeScript + Vite
- **Backend:** FastAPI + SQLAlchemy 2.0 + Pydantic v2 (Python 3.12+/3.14)
- **Baza e të dhënave:** PostgreSQL 16 (skema DDL në `db/schema.sql`, konfigurimi në `docker-compose.yml`); **SQLite lokal** si opsion pa konfigurim për zhvillim/testim (`sqlite:///./crss_dev.db`).
- **Siguria:** Hash i fjalëkalimeve me `scrypt` të kripëzuar (`hashlib.scrypt` + salt 16-byte + `hmac.compare_digest`), sesione server-side me skadim pas 30 minutash pa aktivitet (`NFR-07`), autorizim RBAC në server me verifikim të drejtpërdrejtë të gjendjes aktive dhe roleve (`FR-04`, `FR-30`, `FR-31`).

## Struktura e depos
```text
crss-app/
├── backend/
│   ├── app/
│   │   ├── database.py           # Lidhja PostgreSQL / SQLite dev
│   │   ├── models.py             # 12 entitetet e fjalorit + UserSession
│   │   ├── schemas.py            # Skemat DTO Pydantic v2
│   │   ├── security.py           # scrypt + AccessControlService (RBAC)
│   │   ├── seed.py               # Të dhëna demonstrative fiktive
│   │   ├── main.py               # FastAPI controllers (Auth/Ticket/Admin/Stats)
│   │   └── services/
│   │       ├── ticket_service.py # SC-01/02/03 (DS1_KO1–3, DS2_KO1–4, DS3_KO1–6)
│   │       ├── admin_service.py  # SC-04/UC4 (DS4_KO1–6, AuditLog)
│   │       └── stats_service.py  # SC-05/UC5 (DS5_KO1–2)
│   ├── tests/test_crss.py        # Testet e automatizuara pytest
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── api.ts                # Klienti REST i tipizuar
│       ├── types.ts              # Tipet TypeScript
│       ├── App.tsx               # UI-01, UI-02, UI-03, UI-05, UI-07, UI-09
│       ├── styles.css            # Dizajn responsive (ngjyrat e prototipit)
│       └── components/
│           ├── AdminPanel.tsx    # UI-06 (UC4: llogari, role, kategori, AuditLog)
│           ├── TicketDetailView.tsx # UI-04 (detaje, mesazhe, histori)
│           └── StatsView.tsx     # UI-08 (UC5: statistikat)
├── db/
│   ├── schema.sql                # PostgreSQL 16 DDL (12 entitetet + indekset)
│   └── seed.sql                  # Rolet, lejet dhe kategoritë fillestare
├── docker-compose.yml            # PostgreSQL 16 + backend + frontend
└── .env.example                  # Shembull konfigurimi pa sekrete
```

## Si të ekzekutohet lokalisht

### 1. Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs (Swagger): `http://127.0.0.1:8000/docs`

### 2. Frontend (React + TypeScript)
```powershell
cd frontend
npm install
npm run dev
```
Ndërfaqja web: `http://127.0.0.1:5173`

### 3. Me PostgreSQL 16 (Docker Compose)
```bash
cp .env.example .env
docker compose up --build
```

### 4. Testet e automatizuara
```powershell
cd backend
$env:PYTHONPATH = "."
.\.venv\Scripts\pytest.exe -v tests/test_crss.py
```

## Llogaritë demonstrative **fiktive** (vetëm për testim)
Fjalëkalimi për të gjitha llogaritë demo: `CrssDemo2026!`

| Identifikuesi | Roli | Përdorimi |
| --- | --- | --- |
| `admin.crss` | Administrator platforme (`ADMIN`) | UI-06 / UC4 (nuk ka automatikisht qasje trajtimi tiketash) |
| `elira.gashi` | Administratë (`STAFF`) | UI-05 / UC2, UI-08 / UC5 |
| `ardit.krasniqi` | Raportues (`REPORTER`) | UI-02, UI-03, UI-04, UI-07 |
| `besnik.hoxha` | Raportues (`REPORTER`) | Testimi i izolimit të tiketave ndërmjet raportuesve |
| `flamur.berisha` | Personel teknik (`TECHNICIAN`) | UI-09 / UC3 |
| `driton.shabani` | Personel teknik (`TECHNICIAN`) | Ricaktim / izolim i tiketave të caktuara |

## Implementuar vs. planifikuar (Faza 4)
- **Implementuar në Fazën 3:** Autentikimi/sesioni 30-min, RBAC server-side, krijimi/shikimi/shqyrtimi/caktimi/ricaktimi/trajtimi/zgjidhja e tiketave, mesazhet, njoftimet, historiku, administrimi i plotë UC4 (`AuditLog` + konfirmim para çaktivizimit + efekt i menjëhershëm në sesion), statistikat me kategori joaktive, UI responsive në shqip, skema PostgreSQL 16 dhe 5 suita testesh `pytest`.
- **Planifikuar për Fazën 4 (pranim final):** Testimi i ngarkesës (`NFR-01`–`NFR-04`), vendosja me HTTPS në server të FIEK-ut, kopjet rezervë automatike 24h (`NFR-13`), testi i përdorshmërisë me 5 përdorues (`NFR-19`), migrime Alembic për prodhim dhe verifikimi institucional i pikave të hapura (`TOR`, f. 36–37).

## Koordinimi me ekipin
- **Përputhje me `CRSS_Fjalori.txt` & `ANNEX_B`:** Të 12 entitetet (`User`, `Role`, `Permission`, `UserRole`, `RolePermission`, `Ticket`, `Category`, `Assignment`, `Message`, `Notification`, `TicketHistory`, `AuditLog`) dhe shërbimet (`TicketService`, `AccessControlService`, `AdminService`, `StatsService`).
- **Autori i kodit bazë & UC4:** Lirik Rexhepi (FIEK, UP — 27.12.2026).
