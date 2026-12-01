<p align="center">
  <img src="frontend/public/stockbridge-logo.svg" alt="StockBridge" width="72">
</p>

<h1 align="center">STOCKBRIDGE</h1>
<p align="center"><strong>From incoming goods to cash collected — one clear workflow.</strong></p>
<p align="center">Orders, inventory, delivery, and payments stay connected.</p>

<p align="center">
  <a href="#slide-01">THE JOURNEY</a> &nbsp;|&nbsp;
  <a href="#slide-02">YOUR TEAMS</a> &nbsp;|&nbsp;
  <a href="#slide-03">BUILT-IN CHECKS</a> &nbsp;|&nbsp;
  <a href="#slide-04">TRY THE DEMO</a>
</p>

> **StockBridge is an evolving MVP.** It brings everyday distribution work into one shared view; verify production readiness before using it for live business.

---

<a id="slide-01"></a>
## 01 / Follow the journey

See how a product moves through the business — and how the payment closes the loop.

```mermaid
flowchart LR
    A[Order from supplier] --> B[Receive goods]
    B --> C[Stock on hand]
    C --> D[Customer order]
    D --> E[Pick and pack]
    E --> F[Deliver]
    F --> G[Invoice]
    G --> H[Collect payment]
    H --> I[See the result]

    classDef step fill:#eef2ff,stroke:#6366f1,color:#1e1b4b,stroke-width:1px
    class A,B,C,D,E,F,G,H,I step
```

**One connected story:** the team can see what was ordered, what moved, what was delivered, and what is still owed.

---

<a id="slide-02"></a>
## 02 / One workspace for every team

| SALES | WAREHOUSE | DELIVERY | FINANCE |
| --- | --- | --- | --- |
| Manage customer orders and invoices | Check stock, receive goods, and move inventory | Prepare orders and track delivery progress | Record payments, expenses, and approvals |

Each team updates the same business record instead of passing disconnected spreadsheets around.

---

<a id="slide-03"></a>
## 03 / Keep the important details visible

- **Know what is available:** physical stock and reserved stock are tracked separately.
- **See what needs attention:** pending approvals, deliveries, and balances have dedicated views.
- **Keep a clear trail:** important changes are linked to the people and documents behind them.
- **Protect sensitive actions:** roles and approval steps help keep work accountable.

---

<a id="slide-04"></a>
## 04 / Try the local demo

You need Docker and Node.js, plus a **dedicated development Supabase project**. Localhost runs only the frontend and API; all database records and attachments persist in Supabase. Never point this development setup at the production project. First create the local settings file:

```bash
cp .env.example .env
```

Set `DATABASE_URL` to the development project's PostgreSQL connection-pooler URL with `sslmode=require`, and set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `STORAGE_BACKEND=supabase` using that same development project. Keep the service-role key only in the backend `.env`; never add it to a `VITE_` variable. Create the private `stockbridge-documents` bucket in the development project's Storage settings. Add a matching Google reCAPTCHA v2 site key and secret to `.env`; allow `localhost` for that key. For production, use a separate Supabase project and put its database URL and storage credentials in Railway, while Vercel gets only the public site key. Allow the deployed domain in Google reCAPTCHA.

Start the API (no local database container or filesystem storage is used):

```bash
cd backend
docker compose --env-file ../.env up --build
```

After confirming the configured Supabase project is the development project, apply schema changes explicitly:

```bash
docker compose --env-file ../.env exec backend alembic upgrade head
```

Only seed demo data in that same development project:

```bash
docker compose --env-file ../.env exec backend python -m app.seed
```

In another terminal, start the web app:

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>, complete the reCAPTCHA check, and choose a local demo role:

| Role | Email | Password |
| --- | --- | --- |
| Owner | `owner@stockbridge.test` | `Owner@123` |
| Salesperson | `sales@stockbridge.test` | `Sales-Demo@123` |
| Warehouse staff | `warehouse@stockbridge.test` | `Warehouse-Demo@123` |
| Delivery person | `delivery@stockbridge.test` | `Delivery-Demo@123` |
| Accountant | `accountant@stockbridge.test` | `Account-Demo@123` |
| Inventory manager | `inventory@stockbridge.test` | `Inventory-Demo@123` |
| Purchase manager | `purchasing@stockbridge.test` | `Purchase-Demo@123` |
| Sales manager | Not seeded | Not seeded |
| Customer | Not seeded | Not seeded |

The development seed creates the seven listed accounts only when those email addresses do not already exist; it does not reset existing passwords. Sales manager and customer are defined roles but have no seeded demo accounts. Customer self-service is not yet available. Do not run the seed against production.

**These are local development demo credentials only. Never use them for live business or production.** The demo seed is disabled in production. Keep `.env` on your machine; production settings belong in the hosting providers.

### Provisioning the first production owner

After applying Alembic migrations to the intended Supabase project, run `python -m app.bootstrap_owner` once from an interactive terminal attached to the backend service. The command prompts for the organization name and owner identity, reads the password without echoing it, creates the organization and owner in one transaction, and writes an audit event. It refuses to run if an owner, matching email, or matching organization already exists. It does not expose a public registration route and does not create demo users. Do not run it against the development database if that database already contains the seeded demo owner.

After the owner signs in, create assessment users for the required operational roles from the Users screen and provide their credentials through the organization's approved secure channel. Never store assessment or owner passwords in source control, deployment configuration, or this README.

---

<a id="slide-05"></a>
## 05 / What comes next

StockBridge already connects purchasing, stock, sales, delivery, returns, expenses, approvals, and reporting. Owners can configure the organization profile, GSTIN, and timezone, and the initial owner can be provisioned securely from the backend CLI. Customer self-service, password recovery, persistent operational notifications, and configurable organization-wide credit policies remain outstanding.

> The Railway health check responds successfully. The live database connection and end-to-end production sign-in have not yet been verified.
