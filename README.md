<p align="center">
  <img src="frontend/public/stockbridge-logo.svg" alt="StockBridge" width="72">
</p>

<h1 align="center">STOCKBRIDGE</h1>
<p align="center"><strong>Distributor operations, from purchase order to cash collected.</strong></p>
<p align="center">One workflow. Shared inventory. Traceable finance.</p>
<p align="center">
  <a href="#slide-01">THE FLOW</a> &nbsp;|&nbsp;
  <a href="#slide-02">THE CONTROLS</a> &nbsp;|&nbsp;
  <a href="#slide-03">THE PLATFORM</a> &nbsp;|&nbsp;
  <a href="#slide-04">RUN LOCALLY</a> &nbsp;|&nbsp;
  <a href="#full-technical-reference">TECHNICAL GUIDE</a>
</p>

> **WORKING MVP** — Core distributor workflows are implemented. StockBridge is not a complete ERP or production-hardened deployment.

---

<a id="slide-01"></a>
## 01 / One connected trade loop

From supplier order to customer payment, each handoff updates the same operational record.

```mermaid
flowchart LR
    PO[Purchase order] --> GR[Goods receipt]
    GR --> STOCK[Available stock]
    STOCK --> SO[Sales order]
    SO --> PICK[Pick and pack]
    PICK --> DELIVERY[Delivery]
    SO --> INVOICE[Customer invoice]
    DELIVERY --> COLLECTION[Collection]
    INVOICE --> PAYMENT[Payment allocation]
    COLLECTION --> PAYMENT
    PAYMENT --> LEDGER[Balanced ledger]
```

**The result:** fewer disconnected spreadsheets and a clearer trail from goods movement to money movement.

---

<a id="slide-02"></a>
## 02 / Controls are part of the workflow

| GOODS | MONEY | ACCOUNTABILITY |
| --- | --- | --- |
| Reservations, receiving, dispatch, transfers, counts | Invoices, advances, allocations, returns, expenses | Approvals, audit history, role checks |
| Physical and available stock stay distinct | Posted records create balanced journals | Separation-of-duty checks protect approvals |

Returns are inspected before approval. Delivery collections are reconciled. Posting a transaction updates its connected balances and journals together.

---

<a id="slide-03"></a>
## 03 / One platform, clear boundaries

```mermaid
flowchart LR
    WEB["React + Vite<br/>TypeScript / CSS"] --> API["FastAPI<br/>REST / JWT"]
    API --> DB[("PostgreSQL<br/>SQLAlchemy / Alembic")]
    API --> FILES["Protected attachments<br/>Supabase in production"]
```

**Frontend** for distributor operations &nbsp; / &nbsp; **API** for business rules &nbsp; / &nbsp; **PostgreSQL** for transactional records

---

<a id="slide-04"></a>
## 04 / Run the local demo

```bash
cp .env.example .env
cd backend
docker compose up --build
```

| API health | API docs | Web app |
| --- | --- | --- |
| [localhost:8000/health](http://localhost:8000/health) | [localhost:8000/api/docs](http://localhost:8000/api/docs) | Start with `cd frontend && npm install && npm run dev` |

Development demo accounts are documented in the technical guide below. **Never use demo credentials in production.**

---

<a id="slide-05"></a>
## 05 / Built now. Still evolving.

**Working today:** purchasing and receiving, sales and delivery, inventory operations, invoices and payments, returns, expenses, approvals, audit history, and journal-backed reports.

**Still on the roadmap:** organization onboarding and settings, password reset, configurable permissions, customer portal, notifications, advanced tax coverage, and broader integration testing.

> An honest MVP: documented workflows are implemented, but not every end-to-end business scenario has been exhaustively verified.

---

<a id="full-technical-reference"></a>
<details>
<summary><strong>Open the full technical reference</strong> - features, setup, API, testing, and deployment</summary>

<br>

## Product and engineering reference

### Frontend

- Sign-in using the API's access-token authentication.
- Dashboard with sales, purchases, cash, inventory, receivables/payables, low-stock and pending-order summaries, plus recent audit activity.
- Party and product creation, editing, and detail views; warehouse creation and editing.
- Inventory balance list showing physical, reserved, available, average cost, and stock value.
- Purchase-order and sales-order creation, draft editing, approval/confirmation, credit-override reason entry, cancellation, and status lists.
- Sales-order cancellation releases remaining inventory reservations and is blocked after invoice posting; purchase orders with received goods cannot be cancelled.
- Goods-receipt creation with accepted/rejected quantities and approval.
- Supplier/customer invoice posting from eligible orders.
- Partial delivery creation, warehouse picking/packing, dispatch, completion, failed-delivery reporting, return-to-warehouse with reservation/COGS restoration, and delivery collections with accountant reconciliation.
- Payment advance creation and later allocation to open invoices.
- Sales returns and purchase returns with invoice-line references, inspection, manager approval, stock posting, credit/debit notes, and customer refunds.
- Accountant-authorized full payment reversals with invoice-balance restoration and reversing journals.
- Warehouse transfers with an in-transit stage, receipt, stock adjustments with reason/manager approval, physical-count reconciliation, blocked-stock classification, and reorder suggestions.
- Expense categories mapped to expense accounts, submitted expenses, distinct-manager approval, and balanced cash/bank journal posting.
- Journal-backed finance reports, with CSV export for supported reports.
- Owner screens for user creation, role assignment, activation/deactivation, audit history, and password changes.
- A unified approval queue for submitted expenses, stock adjustments, and inspected returns; approval actions retain their role and separation-of-duty checks.
- Responsive navigation and layout.

Transaction detail views and browser print-to-PDF layouts are available for the supported document registers. Credit overrides currently accept a reason during order confirmation; a separate approval workflow is not implemented. User administration does not yet include organization settings or configurable permission policies.

### Backend workflows

- JWT sign-in, refresh-cookie rotation, sign-out, password changes, owner-managed users, refresh-session revocation on deactivation, current-user lookup, and role checks.
- Organization-scoped parties, products, warehouses, orders, stock balances, payments, and audit data.
- Purchase orders, goods-receipt creation and approval, stock movements, and weighted average cost updates.
- Sales-order confirmation with stock reservation and customer credit-limit checks. Owners can authorize credit-limit overrides by supplying a reason.
- Partial purchase and sales invoice posting to journal entries and supplier/customer balances. Invoice quantities are constrained by accepted receipts or remaining sales-order quantities; source rows are locked while posting to prevent duplicate billing.
- Delivery dispatch reduces physical inventory and releases reserved stock; delivery completion records receipt without another stock deduction.
- Deliveries must pass through warehouse picking and packing before dispatch. Failed deliveries can be returned to the warehouse, restoring physical and reserved stock and reversing dispatch COGS in a separate balanced journal. Collections are idempotently recorded and reconciled as customer receipts; they remain customer advances until allocated to invoices.
- Customer receipts and supplier payments can include allocations or remain partly/unallocated as customer/supplier advances. Advance balances can later be allocated to eligible invoices through the API or payment screen.
- Return quantities are checked against invoiced quantities and, for sales returns, dispatched quantities. Inspection records resalable, damaged, or quarantined disposition. Approval atomically changes stock, invoice/advance balances, journal entries, and audit history.
- Sales credit notes reduce receivables or create customer advances; customer refunds consume only the unapplied credit-note balance. Supplier debit notes reduce payables or create supplier advances.
- Payment reversals are full, one-time reversals. They create reversing journals, restore associated invoice balances, and are reflected in cash summaries.
- Warehouse dispatch moves valued inventory to an in-transit asset; receiving transfers it into destination stock. Stock adjustments and physical-count differences are movement-tracked and journaled; count reconciliation rejects snapshots invalidated by intervening stock changes.
- Party ledger details, inventory movement history, dashboard aggregates, sales/purchase ageing, owner-only audit-log retrieval, and journal-based general ledger, trial balance, profit-and-loss, balance sheet, cash/bank book, GST summary, and CSV export endpoints.
- Decimal-based monetary calculations and sequential document numbers per organization.
- Organization-scoped transaction details, related-document links, audit history, browser print layouts, and protected PDF/PNG/JPEG attachment downloads (5 MB maximum). Delivered orders accept proof-of-delivery attachments; local storage is configured with `STORAGE_DIR`.

### Not implemented yet

- Production file storage uses a private Supabase Storage bucket; local filesystem storage remains available for development.
- Multi-line bulk entry in stock-operation screens; current screens create one product line per transfer, adjustment, or count.
- General damaged/quarantined-stock workflows outside return inspections and adjustments.
- Arbitrary invoice/journal reversals and supplier-credit refunds. Sales returns use credit notes; purchase returns use debit notes.
- Editing posted transactions or invoices; purchase/sales order editing is limited to drafts.
- Organization onboarding/settings, password reset, configurable permissions, and a customer portal.
- Full accounting and tax compliance coverage, GST return generation, and server-generated PDF documents. Browser print-to-PDF is available; the existing journal-based reports are an initial reporting set, not a complete statutory-reporting package.
- Automated business notifications or background jobs.
- Comprehensive PostgreSQL-backed integration, authorization, concurrency, and end-to-end business-flow tests.

## Technology and architecture

- **Frontend:** React, Vite, TypeScript, React Router, Axios, TanStack Query, plain CSS, and Lucide icons.
- **Backend:** Python 3.11+, FastAPI, Pydantic, SQLAlchemy 2, Alembic, PostgreSQL, PyJWT, and Argon2 password hashing.
- **Local infrastructure:** Docker Compose with PostgreSQL 16.

```text
backend/
  app/
    api/               Domain API routers
    core/              Configuration, security, and shared dependencies
    db/                Database base and session lifecycle
    models/            Domain SQLAlchemy models
    repositories/      Reusable database query helpers
    schemas/           Domain request and response schemas
    services/          Domain business logic and reporting
  migrations/          Alembic environment and schema migrations, including invoice line items
  tests/               Service tests and opt-in PostgreSQL API integration tests
  Dockerfile            Backend production image
  docker-compose.yml    Local PostgreSQL and API services
frontend/
  src/
    config/            API configuration and shared query keys
    components/        Shared transaction forms and reusable UI components
    pages/             Login, dashboard, master data, inventory, and transaction registers
    services/          Shared authenticated API client
    styles/            Global, application, and authentication CSS
```

### Business transaction behavior

- Creating or approving a purchase order does not add stock. Approving a goods receipt adds accepted quantities; rejected quantities do not add stock.
- Confirming a sales order checks available stock and reserves it. Dispatch reduces physical stock and releases reservations.
- Posting an invoice creates a journal entry and updates the invoice balance. Multiple invoices may bill different portions of a source order. Delivery completion does not post another stock movement or settle an invoice.
- Payments may be partly or fully unallocated; the remainder is recorded as a customer or supplier advance and can be allocated later. Journal entry debits and credits are checked for balance by the service layer.

These are implemented backend workflows, not a claim that every end-to-end business scenario has been exhaustively tested.

## Run the backend with Docker Compose

Prerequisite: Docker with the Compose plugin.

From the repository root, copy the shared local configuration once, then start Compose:

```bash
cp .env.example .env
cd backend
docker compose up --build
```

Set matching local Google reCAPTCHA v2 site and secret keys in `.env`, and allow `localhost` in the Google key settings. Compose starts PostgreSQL, applies the Alembic migrations, seeds demo data, and starts the API.

- API health endpoint: <http://localhost:8000/health>
- Interactive API documentation: <http://localhost:8000/api/docs>
- PostgreSQL host port: `5432`

Demo sign-in:

```text
Email:    owner@stockbridge.test
Password: Owner@123
```

Additional development-only roles: `sales@stockbridge.test` / `Sales-Demo@123`, `warehouse@stockbridge.test` / `Warehouse-Demo@123`, `delivery@stockbridge.test` / `Delivery-Demo@123`, `accountant@stockbridge.test` / `Account-Demo@123`, `inventory@stockbridge.test` / `Inventory-Demo@123`, and `purchasing@stockbridge.test` / `Purchase-Demo@123`.

These are public development credentials and are not seeded in production. Do not use them or the Compose JWT secret outside a local demo. The PostgreSQL data is kept in the `postgres_data` Docker volume between restarts.

Stop the services with:

```bash
docker compose down
```

This leaves the database volume in place.

## Run components separately

### PostgreSQL

The backend defaults to:

```text
postgresql+psycopg://jaseemquraishi@localhost:5432/stock_bridge_db
```

Either provision that role and database in a local PostgreSQL installation, or run `docker compose up -d db` from `backend/` and point the local backend at its host port:

```text
postgresql+psycopg://jaseemquraishi@localhost:5432/stock_bridge_db
```

For a local PostgreSQL server, connect as a database administrator and run:

```sql
CREATE ROLE jaseemquraishi LOGIN;
CREATE DATABASE stock_bridge_db OWNER jaseemquraishi;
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

The Vite development server listens on <http://localhost:5173>. The shared root `.env` points it at the local API at `http://localhost:8000`; the API uses the local PostgreSQL database. Do not set local development to the live Railway API.

## Configuration

Use one root `.env` for local development and one root `.env.example` as its template:

```bash
cp .env.example .env
```

FastAPI reads the root file, Docker Compose passes it to the backend container, and Vite loads its `VITE_` variables from the same file. `.env` is ignored by Git. Do not create per-app `.env`, `.env.production`, or other environment files. Production values belong in Railway and Vercel environment settings.

| Variable | Purpose | Local value |
| --- | --- | --- |
| `DATABASE_URL` | SQLAlchemy PostgreSQL connection URL | `postgresql+psycopg://jaseemquraishi@localhost:5432/stock_bridge_db` |
| `JWT_ALGORITHM` | JWT signing algorithm | `HS256` |
| `JWT_SECRET` | Signs access and refresh tokens | `development-only-change-me` |
| `RECAPTCHA_SECRET` | Server-side Google reCAPTCHA verification secret | Configure local test secret |
| `ACCESS_TOKEN_MINUTES` | Access-token lifetime | `30` |
| `CORS_ORIGINS` | Comma-separated allowed browser origins | `http://localhost:5173` |
| `ENVIRONMENT` | Controls production cookie security | `development` |
| `LOG_LEVEL` | Python logging level | `INFO` |
| `VITE_API_URL` | Frontend API base URL | `http://localhost:8000` |
| `VITE_PUBLIC_URL` | Public frontend URL for metadata | `http://localhost:5173` |
| `VITE_RECAPTCHA_SITE_KEY` | Public Google reCAPTCHA v2 site key | Configure local site key |
| `STORAGE_BACKEND` | Local attachment storage adapter | `local` |

Set a strong, unique `JWT_SECRET`, production CORS origins, database credentials, `RECAPTCHA_SECRET`, and `ENVIRONMENT=production` when deploying. The reCAPTCHA secret must never use a `VITE_` prefix or be stored in the frontend because Vite exposes those values to browsers.

The backend uses Psycopg 3 (`psycopg[binary]`). `DATABASE_URL` may use the standard `postgresql://` or legacy `postgres://` scheme; backend settings normalize either to `postgresql+psycopg://` before SQLAlchemy and Alembic use it. Explicit driver URLs other than `postgresql+psycopg://`, including `postgresql+psycopg2://`, are rejected. Alembic escapes percent-encoded credentials when placing the URL in its config.

Production uses Vercel and Railway environment variables, not another checked-in env file. Set Vercel `VITE_API_URL=https://stockbridge-production-7ed3cc51.up.railway.app`, `VITE_PUBLIC_URL` to the deployed HTTPS frontend origin, and `VITE_RECAPTCHA_SITE_KEY` to the public site key registered for that domain. Set Railway `RECAPTCHA_SECRET` to the matching secret for that Google reCAPTCHA site and allow the deployed domain in its key settings. The login page explicitly renders the reCAPTCHA widget after Google's script is ready and displays a diagnostic when the key is missing or Google's script cannot load. The frontend rejects missing, localhost, or mismatched production API URLs instead of falling back to localhost.

Configure backend `CORS_ORIGINS` with the exact deployed HTTPS frontend origin. Production startup rejects local PostgreSQL hosts. Cross-site production refresh cookies use `SameSite=None; Secure; HttpOnly` at `/api/v1/auth`; login, refresh, and logout also validate the request `Origin` against that allowlist.

## Database and migrations

The SQLAlchemy models are in `backend/app/models.py`. Alembic migrations are in `backend/migrations/`; revision `0003_returns_and_reversals` adds return, refund, and reversal records, and `0004_inventory_operations` adds transfers, adjustments, counts, and their accounts.

Apply migrations from `backend/`:

```bash
alembic upgrade head
```

After changing models, generate and review a migration before applying it:

```bash
alembic revision --autogenerate -m "describe the schema change"
alembic upgrade head
```

The demo data is inserted by `python -m app.seed` in non-production environments. It creates deterministic master data and uses the real purchase, GRN, invoice, sales, dispatch, payment, and return posting services to build a fully paid/partially outstanding trading cycle, a separate overdue customer invoice with sales and purchase returns, and pending order/stock approvals. It records an idempotency audit marker and refuses to add the scenario when the organization already has purchase history. The seed includes a general expense category and development-only owner, sales, warehouse, delivery, accountant, inventory-manager, and purchase-manager accounts. The PostgreSQL-backed result totals have not been verified in this environment.

## API overview

All business endpoints are under `/api/v1`. Health and login are public. Refresh and logout use the refresh-token cookie; the remaining endpoints require a bearer access token. The owner role is allowed through the role-check dependency.

| Area | Routes |
| --- | --- |
| Health | `GET /health` |
| Authentication | `POST /api/v1/auth/login`, `/refresh`, `/logout`, `/change-password`; `GET /api/v1/auth/me` |
| User administration | Owner-only `GET` and `POST /api/v1/users`; `PUT /api/v1/users/{id}` |
| Dashboard | `GET /api/v1/dashboard` |
| Parties and products | `GET`, `POST`, and `PUT /api/v1/parties`; `GET /api/v1/parties/{id}` and `/api/v1/parties/{id}/ledger`; `GET`, `POST`, and `PUT /api/v1/products`; `GET /api/v1/products/{id}` |
| Warehouses and inventory | `GET`, `POST`, and `PUT /api/v1/warehouses`; `GET /api/v1/inventory/balances` and `/api/v1/inventory/movements` |
| Purchases | `GET`, `POST`, and draft-only `PUT /api/v1/purchase-orders`; `POST /api/v1/purchase-orders/{id}/approve` or `/cancel`; `GET` and `POST /api/v1/goods-receipts`; `POST /api/v1/goods-receipts/{id}/approve`; `POST /api/v1/invoices/purchase`; `POST /api/v1/returns/purchase` |
| Sales | `GET`, `POST`, and draft-only `PUT /api/v1/sales-orders`; `POST /api/v1/sales-orders/{id}/confirm` or `/cancel`; `POST /api/v1/invoices/sales`; `GET /api/v1/invoices?kind=sales` or `kind=purchase`; `POST /api/v1/returns/sales` |
| Returns and reversals | `GET /api/v1/returns`; `POST /api/v1/returns/{id}/inspect`, `/approve`, or `/refund`; `POST /api/v1/payments/{id}/reverse` |
| Inventory operations | `GET` and `POST /api/v1/inventory/transfers`; `POST /api/v1/inventory/transfers/{id}/dispatch` or `/receive`; `GET` and `POST /api/v1/inventory/adjustments`; `POST /api/v1/inventory/adjustments/{id}/approve`; `GET` and `POST /api/v1/inventory/counts`; `POST /api/v1/inventory/counts/{id}/reconcile`; `GET /api/v1/inventory/reorder-suggestions` |
| Delivery | `GET` and `POST /api/v1/deliveries`; `POST /api/v1/deliveries/{id}/pick`, `/pack`, `/dispatch`, `/complete`, `/fail`, `/return-to-warehouse`, or `/collections`; `GET /api/v1/delivery-collections`; accountant-only `POST /api/v1/delivery-collections/{id}/reconcile` |
| Document details and attachments | `GET /api/v1/documents/{kind}/{id}`; `GET` and `POST /api/v1/documents/{kind}/{id}/attachments`; authenticated `GET /api/v1/attachments/{id}` |
| Payments | `GET` and `POST /api/v1/payments`; `POST /api/v1/payments/{id}/allocations` |
| Expenses | `GET` and `POST /api/v1/expense-categories`; `GET` and `POST /api/v1/expenses`; `POST /api/v1/expenses/{id}/approve` |
| Approvals | `GET /api/v1/approvals`; available approval actions are enforced by the underlying expense, return, and inventory endpoints |
| Reports and audit | `GET /api/v1/reports/ageing?kind=sales` or `kind=purchase`, `/general-ledger`, `/trial-balance`, `/profit-and-loss`, `/balance-sheet`, `/cash-book`, `/bank-book`, `/gst-summary`, `/export.csv`; owner-only `GET /api/v1/audit` |

OpenAPI schema: `/api/v1/openapi.json`. The API has no `/comms` route; a `POST /comms/v1/activity` request will return 404 and is unrelated to the business API.

## Authentication and access control

- Passwords are stored as Argon2 hashes.
- Login returns a short-lived access JWT and sets a refresh token in an HTTP-only cookie. The frontend keeps the access token in memory; refresh tokens are stored as hashes and rotated on refresh.
- Send the access token as `Authorization: Bearer <token>` for protected API requests.
- Password changes and account deactivation revoke outstanding refresh sessions. Existing short-lived access tokens expire naturally; deactivated users are rejected by protected routes.
- The `owner` role bypasses route role checks. Other roles include purchase manager, inventory manager, sales manager, accountant, warehouse staff, delivery person, salesperson, and customer.
- There is no public registration flow. Owners can create users and assign an existing role; permissions themselves are not configurable through the UI.

## Testing and verification

Backend service tests:

```bash
cd backend
.venv/bin/python -m pytest -q
```

These run service-level cases for money/tax calculations, accepted and rejected goods receipts, credit holds and overrides, stock reservation and cancellation release, invoice-safe cancellation, staged delivery, failed-delivery stock return, invoice posting, duplicate posting, payment advances, later invoice allocation, and expense approval. The latest run passed 34 backend tests and 35 frontend tests; the frontend TypeScript production build passed. 9 PostgreSQL API integration scenarios, including demo-seed reconciliation, returns/reversals, and inventory operations, were skipped because a dedicated `TEST_DATABASE_URL` was not available. Docker is unavailable and local PostgreSQL ports were unreachable in the checked environment.

To run the integration cases against a **dedicated disposable database**, start Compose from `backend/` and create a database whose name ends in `_test`:

```bash
cd backend
docker compose up -d db
docker compose exec db psql -U jaseemquraishi -d postgres -c "CREATE DATABASE stock_bridge_db_test OWNER jaseemquraishi;"
TEST_DATABASE_URL=postgresql+psycopg://jaseemquraishi@localhost:5432/stock_bridge_db_test .venv/bin/python -m pytest -q
```

The integration fixture drops and recreates tables in `TEST_DATABASE_URL` before tests and drops them again at the end. Use only a disposable test database; the fixture refuses database names that do not end in `_test`.

The API integration scenarios cover demo login/refresh/logout, protected routes and role denial, owner user administration and deactivation/session revocation, master-data creation/search, purchase order through goods receipt and supplier invoice, sales credit checks and overrides, dispatch and delivery completion, invoice allocations, ageing, dashboard totals, journal balance checks, the demo seed's mandatory trade-cycle totals, returns/refunds/reversals, and inventory operations. These database-backed scenarios have not been executed in this environment.

Frontend component and interaction tests:

```bash
cd frontend
npm test
```

The current frontend suite has 32 passing tests covering protected routing, sign-in success/failure/loading, sign-out, dashboard loading/data/errors, master-data create/edit/search, inventory low-stock/error rendering, transaction workflows, partial invoice creation, reports, user administration, audit history, returns, reversals, and transfer creation.

Frontend type-check and production build:

```bash
cd frontend
npm run build
```

Integration tests require a reachable PostgreSQL server. The test suite does not automatically start Docker.

## Deployment and known limitations

The backend and frontend are deployed independently: use `backend/` as the backend service root and `frontend/` as the Vite frontend service root. Set backend `CORS_ORIGINS` to the deployed frontend origin and frontend `VITE_API_URL` to the deployed backend URL. Backend Docker Compose is intended only for local development/demo use. The Railway `/health` endpoint currently returns 200, confirming application liveness only; the database connection, deployed Vercel URL/configuration, and live login/session workflow are not verified. The deployment CLIs and token environment variables were unavailable during the December 1, 2026 deployment attempt. Docker and local PostgreSQL were also unavailable. A direct local database probe was denied by the command sandbox, so the PostgreSQL integration scenarios and seeded demo totals remain unverified.

Before any production deployment:

- Replace all demo/default secrets and credentials.
- Configure production database, CORS, TLS, backups, and monitoring.
- Review authentication/token storage and role assignments.
- Add production-grade migration, rollback, and deployment procedures.
- Complete the missing features and add integration/security/concurrency tests.

Railway and Vercel deployment configuration is included. Production attachments use a private Supabase Storage bucket through the backend; the service-role key must never be exposed to the frontend. Production notifications are not implemented. CSV export exists for supported financial reports but does not cover every report or document.

### Production topology

- **Supabase:** Create a PostgreSQL project and copy its session-pooler connection string (port 5432). Railway commonly requires the IPv4-compatible pooler. Assign its `postgresql://` connection string to `DATABASE_URL`; the backend normalizes it to Psycopg 3. Percent-encode reserved characters in the password. Create a private Storage bucket named `stockbridge-documents` with a 5 MB file limit and PDF, PNG, and JPEG MIME types.
- **Railway:** Create a service from this repository with `backend` as its Root Directory. The Railway pre-deploy command applies Alembic migrations before starting FastAPI, and Railway checks `/health`. Configure `DATABASE_URL`, a unique 32+ character `JWT_SECRET`, `JWT_ALGORITHM=HS256`, `RECAPTCHA_SECRET`, `ACCESS_TOKEN_MINUTES=30`, `CORS_ORIGINS` with the exact HTTPS Vercel origin, `ENVIRONMENT=production`, `LOG_LEVEL=INFO`, `STORAGE_BACKEND=supabase`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_STORAGE_BUCKET=stockbridge-documents`.
- **Vercel:** Import the same repository with `frontend` as its Root Directory. Configure production `VITE_API_URL=https://stockbridge-production-7ed3cc51.up.railway.app`, `VITE_PUBLIC_URL` with the final Vercel origin, and `VITE_RECAPTCHA_SITE_KEY` with the public key for that domain. Production builds reject a missing or mismatched backend URL, and the included Vercel config preserves client-side routes on direct navigation.

Deploy Railway first, then Vercel, update Railway `CORS_ORIGINS` to the final Vercel URL, and redeploy both services. Verify `/health`, login, a protected API request, and one migration-backed workflow before sharing the application.

</details>
