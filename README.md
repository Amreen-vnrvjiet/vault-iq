# VaultIQ

Intelligent Secure Document Management prototype combining AES-256-GCM authenticated encryption, user-defined access policies, privacy-minimized behavioural risk assessment, explainable security decisions, and audit logging.

## Architecture

| Component | Stack | Port | Owner |
|---|---|---|---|
| Frontend | Next.js 15, TypeScript, Tailwind CSS | `3000` | Member 1 |
| Main Backend API | Python 3.12, FastAPI, SQLAlchemy, Alembic | `8000` | Member 1 |
| Database | PostgreSQL 17 | `5432` | Member 1 |
| Risk Intelligence API | Separate FastAPI service | `8001` | Member 2 |

Authoritative specifications live in [docs/](docs/).

- Browser communicates **only** with the Main API (`:8000`), never directly with the Risk API (`:8001`).
- Default access is `deny`; explicit `deny` overrides `allow`.
- ML recommendations are advisory only and never grant access.
- Risk API never receives document contents, passwords, tokens, or encryption keys.

## Local Setup (Windows PowerShell)

### 1. Create the local PostgreSQL database and user

Open **SQL Shell (psql)** or run `C:\Program Files\PostgreSQL\17\bin\psql.exe -U postgres` and enter your local `postgres` password:

```sql
CREATE USER vaultiq WITH PASSWORD 'replace_with_a_strong_local_password';
CREATE DATABASE vaultiq OWNER vaultiq;
```

*(Never commit passwords to Git.)*

### 2. Configure the Main Backend (`backend/.env`)

Copy [backend/.env.example](backend/.env.example) to `backend/.env` and update:
- `DATABASE_URL=postgresql+psycopg://vaultiq:<your_password>@localhost:5432/vaultiq`
- `KEK_BASE64=<generated_32_byte_base64_key>`

Generate a prototype KEK locally (never commit it):

```powershell
cd backend
.\.venv\Scripts\python.exe -c "import os,base64; print(base64.b64encode(os.urandom(32)).decode())"
```

### 3. Run Database Migrations & Seed Roles/Departments

```powershell
cd backend
.\.venv\Scripts\alembic.exe revision --autogenerate -m "initial schema"
.\.venv\Scripts\alembic.exe upgrade head

# Optional: pass dev account passwords via env vars (never hardcode in code)
$env:VAULTIQ_SEED_ADMIN_PASSWORD = "replace_with_admin_dev_password"
$env:VAULTIQ_SEED_EMPLOYEE_PASSWORD = "replace_with_employee_dev_password"
.\.venv\Scripts\python.exe scripts\seed.py
```

### 4. Start the Main Backend

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Verify health: `http://localhost:8000/health`

### 5. Start the Frontend

```powershell
cd frontend
# Copy .env.example to .env.local
# Keep NEXT_PUBLIC_DATA_MODE=mock for Phase 1 review, or set api for live Main API:
# NEXT_PUBLIC_DATA_MODE=api
npm.cmd run dev
```

Open `http://localhost:3000`.

- **Employee Interface:** Clean light-themed workspace (`/workspace`, `/documents`, `/documents/upload`, `/requests`, `/activity`)
- **Administrator Interface:** Dark cybersecurity console (`/admin`, `/admin/alerts`, `/admin/requests`, `/admin/audit-logs`, `/admin/users`, `/admin/documents`)

## Running Tests & Verification

Backend security and integration tests (uses isolated temp SQLite so no live DB is mutated):

```powershell
cd backend
$env:PYTHONPATH = "."
.\.venv\Scripts\pytest.exe -v
```

Frontend checks:

```powershell
cd frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
```

## Prototype Limitations

- Environment-injected `KEK_BASE64` is for local prototype development only; production deployments require a KMS/HSM.
- Audit records in PostgreSQL are append-oriented and not claimed to be immutable/WORM evidence.
- Feature names in `risk_client/schemas.py` and `contracts/examples/` are provisional placeholders until Member 2 publishes `feature_schema_v1.json` from CERT r5.2 inspection.
- In Phase 1 mock mode (`NEXT_PUBLIC_DATA_MODE=mock`), all risk scores, alerts, and outcomes are clearly marked as simulated and are not live ML output.
