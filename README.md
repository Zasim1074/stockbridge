# DistribuERP

DistribuERP is a distributor trading management application for tracking supplier purchases, customer sales, inventory, deliveries, payments, and basic receivables/payables. The distributor is the primary user.

> **Project status:** working development MVP. Core purchasing, receiving, sales, delivery, invoice, and payment workflows are available through the web UI and API. This is not yet a complete ERP or production-hardened deployment.

## Current functionality

### Frontend

- Sign-in using the API's access-token authentication.
- Dashboard with sales, purchases, cash, inventory, receivables/payables, low-stock and pending-order summaries, plus recent audit activity.
- Party and product creation, editing, and detail views; warehouse creation and editing.
- Inventory balance list showing physical, reserved, available, average cost, and stock value.
- Purchase-order and sales-order creation, draft editing, approval/confirmation, credit-override reason entry, cancellation, and status lists.
- Sales-order cancellation releases remaining inventory reservations and is blocked after invoice posting; purchase orders with received goods cannot be cancelled.
- Goods-receipt creation with accepted/rejected quantities and approval.
- Supplier/customer invoice posting from eligible orders.
- Partial delivery creation, dispatch, delivery completion with recipient name, and payment receipts/vouchers with optional invoice allocation.
- Payment advance creation and later allocation to open invoices.
- Responsive navigation and layout.

Transaction detail/print views are not implemented. Credit overrides currently accept a reason during order confirmation; a separate approval workflow is not implemented.

### Backend workflows

- JWT sign-in, refresh-cookie rotation, sign-out, current-user lookup, and role checks.
- Organization-scoped parties, products, warehouses, orders, stock balances, payments, and audit data.
- Purchase orders, goods-receipt creation and approval, stock movements, and weighted average cost updates.
- Sales-order confirmation with stock reservation and customer credit-limit checks. Owners can authorize credit-limit overrides by supplying a reason.
- Purchase and sales invoice posting to journal entries and supplier/customer balances. Duplicate invoices for the same source are rejected.
- Delivery dispatch reduces physical inventory and releases reserved stock; delivery completion records receipt without another stock deduction.
- Customer receipts and supplier payments can include allocations or remain partly/unallocated as customer/supplier advances. Advance balances can later be allocated to eligible invoices through the API or payment screen.
- Party ledger details, inventory movement history, dashboard aggregates, sales/purchase ageing, and owner-only audit-log retrieval.
- Decimal-based monetary calculations and sequential document numbers per organization.

### Not implemented yet

- Sales/purchase returns, credit/debit notes, financial reversals, stock adjustments, warehouse transfers, stock counts, and damaged/quarantined-stock workflows.
- Editing posted transactions or invoices; purchase/sales order editing is limited to drafts.
- User/organization onboarding, password reset, user and role administration, or a customer portal.
- Transaction detail/print views, attachments, proof-of-delivery uploads, and document storage.
- Complete accounting reports, GST return generation, PDF/document generation, and file/object storage.
- Automated business notifications or background jobs.
- Comprehensive PostgreSQL-backed integration, authorization, concurrency, and end-to-end business-flow tests.

## Technology and architecture

- **Frontend:** React, Vite, TypeScript, React Router, Axios, TanStack Query, plain CSS, and Lucide icons.
- **Backend:** Python 3.11+, FastAPI, Pydantic, SQLAlchemy 2, Alembic, PostgreSQL, PyJWT, and Argon2 password hashing.
- **Local infrastructure:** Docker Compose with PostgreSQL 16.

```text
backend/
  app/                 API, models, schemas, services, auth, settings, and demo seed
  migrations/          Alembic environment and schema migration
  tests/               Service tests and opt-in PostgreSQL API integration tests
frontend/
  src/
    components/        Shared transaction forms and reusable UI components
    pages/             Login, dashboard, master data, inventory, and transaction registers
    styles/            Global, application, and authentication CSS
docker-compose.yml     Local PostgreSQL, API, and web application
```

### Business transaction behavior

- Creating or approving a purchase order does not add stock. Approving a goods receipt adds accepted quantities; rejected quantities do not add stock.
- Confirming a sales order checks available stock and reserves it. Dispatch reduces physical stock and releases reservations.
- Posting an invoice creates a journal entry and updates the invoice balance. Delivery completion does not post another stock movement or settle an invoice.
- Payments may be partly or fully unallocated; the remainder is recorded as a customer or supplier advance and can be allocated later. Journal entry debits and credits are checked for balance by the service layer.

These are implemented backend workflows, not a claim that every end-to-end business scenario has been exhaustively tested.

## Run locally with Docker Compose

Prerequisite: Docker with the Compose plugin.

From the repository root:

```bash
docker compose up --build
```

Compose starts PostgreSQL, applies the Alembic migration, seeds demo data, and starts the API and frontend.

- Web application: <http://localhost:5173>
- API health endpoint: <http://localhost:8000/health>
- Interactive API documentation: <http://localhost:8000/api/docs>
- PostgreSQL host port: `5433` (the backend container connects internally on `5432`)

Demo sign-in:

```text
Email:    owner@distribuerp.test
Password: Owner@123
```

These are public development credentials. Do not use them or the Compose JWT secret outside a local demo. The PostgreSQL data is kept in the `postgres_data` Docker volume between restarts.

Stop the services with:

```bash
docker compose down
```

This leaves the database volume in place.

## Run components without Docker

### PostgreSQL

The backend defaults to:

```text
postgresql+psycopg://distribuerp:distribuerp@localhost:5432/distribuerp
```

Either provision that role and database in a local PostgreSQL installation, or run the Compose database and point the local backend at its host port:

```text
postgresql+psycopg://distribuerp:distribuerp@localhost:5433/distribuerp
```

For a local PostgreSQL server, connect as a database administrator and run:

```sql
CREATE ROLE distribuerp LOGIN PASSWORD 'distribuerp';
CREATE DATABASE distribuerp OWNER distribuerp;
```

Those are development credentials; choose a different password for non-local environments.

### Backend

Python 3.11 or newer is required. From the repository root:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[test]"
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
```

The development API listens on <http://localhost:8000>. When starting the backend directly, the demo seed is **not** run automatically; run `python -m app.seed` once after applying migrations.

### Frontend

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

The Vite development server listens on <http://localhost:5173>. `VITE_API_URL` can be set in the frontend environment when the API is hosted somewhere other than `http://localhost:8000`.

## Configuration

Backend settings are read from environment variables. When running commands from `backend/`, settings also load `../.env`. Start with:

```bash
cp .env.example .env
```

| Variable | Purpose | Development default |
| --- | --- | --- |
| `DATABASE_URL` | SQLAlchemy PostgreSQL connection URL | `postgresql+psycopg://distribuerp:distribuerp@localhost:5432/distribuerp` |
| `JWT_SECRET` | Signs access and refresh tokens | `development-only-change-me` |
| `ACCESS_TOKEN_MINUTES` | Access-token lifetime | `30` |
| `CORS_ORIGINS` | Comma-separated allowed browser origins | `http://localhost:5173` |
| `ENVIRONMENT` | Controls production cookie security | `development` |
| `LOG_LEVEL` | Python logging level | `INFO` |
| `VITE_API_URL` | Frontend API base URL | `http://localhost:8000` |

Set a strong, unique `JWT_SECRET`, production CORS origins, database credentials, and `ENVIRONMENT=production` when deploying. The demo credentials and Compose secrets are unsuitable for production.

## Database and migrations

The SQLAlchemy models are in `backend/app/models.py`. The initial Alembic migration is in `backend/migrations/versions/`.

Apply migrations from `backend/`:

```bash
alembic upgrade head
```

After changing models, generate and review a migration before applying it:

```bash
alembic revision --autogenerate -m "describe the schema change"
alembic upgrade head
```

The demo data is inserted by `python -m app.seed`. The seed script is idempotent for the demo organization, owner, accounts, warehouse, parties, and products; it does not create opening inventory or transactions.

## API overview

All business endpoints are under `/api/v1`. Health and login are public. Refresh and logout use the refresh-token cookie; the remaining endpoints require a bearer access token. The owner role is allowed through the role-check dependency.

| Area | Routes |
| --- | --- |
| Health | `GET /health` |
| Authentication | `POST /api/v1/auth/login`, `/refresh`, `/logout`; `GET /api/v1/auth/me` |
| Dashboard | `GET /api/v1/dashboard` |
| Parties and products | `GET`, `POST`, and `PUT /api/v1/parties`; `GET /api/v1/parties/{id}` and `/api/v1/parties/{id}/ledger`; `GET`, `POST`, and `PUT /api/v1/products`; `GET /api/v1/products/{id}` |
| Warehouses and inventory | `GET`, `POST`, and `PUT /api/v1/warehouses`; `GET /api/v1/inventory/balances` and `/api/v1/inventory/movements` |
| Purchases | `GET`, `POST`, and draft-only `PUT /api/v1/purchase-orders`; `POST /api/v1/purchase-orders/{id}/approve` or `/cancel`; `GET` and `POST /api/v1/goods-receipts`; `POST /api/v1/goods-receipts/{id}/approve`; `POST /api/v1/invoices/purchase` |
| Sales | `GET`, `POST`, and draft-only `PUT /api/v1/sales-orders`; `POST /api/v1/sales-orders/{id}/confirm` or `/cancel`; `POST /api/v1/invoices/sales`; `GET /api/v1/invoices?kind=sales` or `kind=purchase` |
| Delivery | `GET` and `POST /api/v1/deliveries`; `POST /api/v1/deliveries/{id}/dispatch`; `POST /api/v1/deliveries/{id}/complete` |
| Payments | `GET` and `POST /api/v1/payments`; `POST /api/v1/payments/{id}/allocations` |
| Reports and audit | `GET /api/v1/reports/ageing?kind=sales` or `kind=purchase`; `GET /api/v1/audit` (owner only) |

OpenAPI schema: `/api/v1/openapi.json`. The API has no `/comms` route; a `POST /comms/v1/activity` request will return 404 and is unrelated to the business API.

## Authentication and access control

- Passwords are stored as Argon2 hashes.
- Login returns a short-lived access JWT and sets a refresh token in an HTTP-only cookie. Refresh tokens are stored as hashes and rotated on refresh.
- Send the access token as `Authorization: Bearer <token>` for protected API requests.
- The frontend stores the access token in browser `localStorage`; consider this deployment trade-off when hardening the client.
- The `owner` role bypasses route role checks. Other roles include purchase manager, inventory manager, sales manager, accountant, warehouse staff, delivery person, salesperson, and customer.
- There is no public registration flow. Initial accounts are created by the demo seed or by an administrator-managed process outside the current API.

## Testing and verification

Backend service tests:

```bash
cd backend
.venv/bin/python -m pytest -q
```

These run service-level cases for money/tax calculations, accepted and rejected goods receipts, credit holds and overrides, stock reservation and cancellation release, invoice-safe cancellation, dispatch, invoice posting, duplicate posting, payment advances, and later invoice allocation. The latest run passed 25 tests; 4 PostgreSQL API integration tests were skipped because `TEST_DATABASE_URL` was not configured.

To run the integration cases against a **dedicated disposable database**, start Compose and create a database whose name ends in `_test`:

```bash
docker compose up -d db
docker compose exec db psql -U distribuerp -d postgres -c "CREATE DATABASE distribuerp_test OWNER distribuerp;"
cd backend
TEST_DATABASE_URL=postgresql+psycopg://distribuerp:distribuerp@localhost:5433/distribuerp_test .venv/bin/python -m pytest -q
```

The integration fixture drops and recreates tables in `TEST_DATABASE_URL` before tests and drops them again at the end. Use only a disposable test database; the fixture refuses database names that do not end in `_test`.

The API integration scenarios cover demo login/refresh/logout, protected routes and role denial, master-data creation/search, purchase order through goods receipt and supplier invoice, sales credit checks and overrides, dispatch and delivery completion, invoice allocations, ageing, dashboard totals, and journal balance checks.

Frontend component and interaction tests:

```bash
cd frontend
npm test
```

The current frontend suite has 25 tests covering protected routing, sign-in success/failure/loading, sign-out, dashboard loading/data/errors, party search/create/failure, product search/errors, inventory low-stock/error rendering, transaction list rendering, purchase-order creation, and draft purchase-order editing.

Frontend type-check and production build:

```bash
cd frontend
npm run build
```

Integration tests require a reachable PostgreSQL server. The test suite does not automatically start Docker.

## Deployment and known limitations

Docker Compose is intended for local development/demo use. Before any production deployment:

- Replace all demo/default secrets and credentials.
- Configure production database, CORS, TLS, backups, and monitoring.
- Review authentication/token storage and role assignments.
- Add production-grade migration, rollback, and deployment procedures.
- Complete the missing features and add integration/security/concurrency tests.

No Supabase Storage or other object-storage integration, Vercel/Railway deployment configuration, reporting exports, or business-document storage is currently implemented. A product requirements PDF was not present in the repository when this README was updated; the implementation status above is based on the source code currently in the project.
