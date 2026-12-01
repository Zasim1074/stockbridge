# StockBridge engineering continuity

Preserve the React/Vite/TypeScript/plain-CSS and FastAPI/PostgreSQL architecture. Local development uses the developer's local PostgreSQL server; production uses Supabase PostgreSQL. Supabase Storage is the document store in both environments. Review current code before editing; use additive Alembic migrations, keep posted financial records immutable, and update journals and stock in the same transaction. Do not claim features complete without integrated API and browser workflows.

## Completed in the current continuation

- Added sales and purchase return documents linked to posted invoice lines, quantity ceilings, inspection dispositions, separate manager approval, stock posting, balanced credit/debit note journals, invoice/advance balance changes, and customer refunds.
- Added full payment reversal with invoice-balance restoration, an idempotency constraint, reversing journal entries, and dashboard cash reconciliation.
- Added frontend return/refund/inspection workflows and payment-reversal controls.
- Added revision `0003_returns_and_reversals`.
- Added warehouse transfers with an in-transit asset and receipt, approved reasoned stock adjustments, version-checked physical counts, reorder suggestions, and revision `0004_inventory_operations`.
- Added responsive stock-operation forms and transfer/adjustment/count registers.
- Added expense categories tied to expense ledger accounts, expense submission and distinct-manager approval, balanced cash/bank postings, the Expenses screen, and revision `0005_expenses`.
- Reworked the development seed to post deterministic demo purchase, GRN, invoice, sale, delivery, payments, customer/purchase returns, an overdue invoice, and pending approvals through business services. Added a skipped PostgreSQL integration test for expected reconciled totals; the test remains unexecuted without the dedicated test database.
- Added required picking and packing stages, failed-delivery reporting, idempotent collection recording/reconciliation, and return-to-warehouse stock/reservation restoration with reversing COGS journals. Added the delivery workflow controls and revision `0006_delivery_operations`.
- Added organization-scoped transaction detail/audit endpoints, browser print-to-PDF layouts, validated protected local PDF/PNG/JPEG storage and downloads, delivery proof uploads, and revision `0007_document_attachments`.
- Added an organization-scoped approval queue for expenses, inspected returns, and submitted stock adjustments; source-specific endpoints continue to enforce role and separation-of-duty rules.

## Verification state

- PostgreSQL integration tests require `TEST_DATABASE_URL` pointing to an isolated database whose name ends in `_test`. Earlier checks found Docker unavailable and local PostgreSQL ports unreachable; do not run destructive integration fixtures against the development database.
- Ponytail was not available among the workspace tools when checked.
- Latest verification: 34 backend tests and 35 frontend tests passed; the frontend production build and Alembic static SQL generation through `0007_document_attachments` passed. 9 PostgreSQL integration tests remain skipped. `git diff --check` passed. Do not treat the demo seed's database scenario as verified until its integration test runs against the isolated database.

## Railway production environment

Configure these variables on the Railway backend service before deploying:

```text
ENVIRONMENT=production
DATABASE_URL=postgresql://<Railway PostgreSQL credentials and host>/<database>
JWT_SECRET=<unique production secret, at least 32 characters>
RECAPTCHA_SECRET=<Google reCAPTCHA secret key>
CORS_ORIGINS=https://<deployed-frontend-origin>
STORAGE_BACKEND=supabase
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_SERVICE_ROLE_KEY=<Supabase service_role key>
SUPABASE_STORAGE_BUCKET=stockbridge-documents
```

`ENVIRONMENT=production` activates the settings validator. It rejects the development JWT secret or any JWT secret shorter than 32 characters, an empty `RECAPTCHA_SECRET`, any `STORAGE_BACKEND` other than the exact value `supabase`, empty `SUPABASE_URL` or `SUPABASE_SERVICE_ROLE_KEY`, and local PostgreSQL hosts. The code does not otherwise validate the Supabase URL or key format; use the project URL and service-role key from the matching Supabase project. Keep the service-role key only in Railway's backend secrets, never in the frontend.

`SUPABASE_STORAGE_BUCKET` defaults to `stockbridge-documents` and is not checked during startup. Set it if using another bucket. The bucket must already exist and be private in Supabase Storage; the application does not create it. Storage uploads, downloads, and deletes use the Supabase Storage HTTP REST endpoints through `httpx`, not the Supabase SDK. Railway supplies `PORT`; the server binds to it. `DATABASE_URL` is needed by the database engine and the configured Alembic pre-deploy migration, and `CORS_ORIGINS` should be the exact deployed frontend origin.

The backend installs `psycopg[binary]` (Psycopg 3). Settings normalize plain `postgresql://` and legacy `postgres://` URLs to `postgresql+psycopg://`; SQLAlchemy and Alembic both receive the normalized URL. Do not configure `postgresql+psycopg2://` or another driver scheme: startup settings validation rejects them. The Docker build imports Psycopg and verifies SQLAlchemy resolves the `psycopg` driver.

Local development uses the single root `.env` (from `.env.example`) for FastAPI, Docker Compose, and Vite. Set `DATABASE_URL` to the developer's local PostgreSQL server and configure `SUPABASE_URL`, backend-only `SUPABASE_SERVICE_ROLE_KEY`, and `STORAGE_BACKEND=supabase` for document storage. When the backend runs in Docker, use `host.docker.internal` to connect to PostgreSQL on the host; when it runs directly on the host, use `localhost` or `127.0.0.1`. Do not add per-app or mode-specific env files. Production values are configured in Railway and Vercel: Railway must use Supabase PostgreSQL and Supabase Storage; the frontend uses `https://stockbridge-production-7ed3cc51.up.railway.app` when `VITE_API_URL` is unset, and rejects any explicitly configured local or mismatched production URL. Vercel should also set `VITE_PUBLIC_URL` to its exact HTTPS origin and `VITE_RECAPTCHA_SITE_KEY` to the public Google reCAPTCHA v2 site key. Railway must set the matching `RECAPTCHA_SECRET` and exact Vercel origin in `CORS_ORIGINS`. Use a site key and secret from the same Google reCAPTCHA configuration, with both local and production domains allowed as applicable. The login component explicitly renders reCAPTCHA after Google's script is ready and reports missing-key or script-load failures. The backend omits the optional remote IP from Google's verification request, logs only Google error codes on rejection, and includes only those codes—not the token or secret—in failed verification responses.

Set Railway `CORS_ORIGINS` to the exact HTTPS Vercel origin. Production startup rejects wildcard, local, non-HTTPS, and non-origin CORS values. Refresh cookies remain HttpOnly and scoped to `/api/v1/auth`, with `SameSite=None; Secure` in production and `SameSite=Lax` for local development. Login, refresh, and logout require a trusted `Origin` in production; this is the CSRF defense for the cross-site cookie endpoints. The API client includes credentials and has a 15-second timeout; failed session refresh resolves to the login screen with an actionable notice.

## Next required item

**Current status (December 2, 2026):** The supplied Railway `/health` endpoint returns 200, superseding the earlier 404 observation. This confirms application liveness only; production database connectivity, Vercel configuration, authenticated browser flows, applied migrations, and reviewer credentials remain unverified.

Immediate task is live assessment deployment. Historical blockers confirmed December 1, 2026: global `railway`/`vercel` binaries were absent; ephemeral CLI checks found Railway `Unauthorized` and Vercel `Logged out`; no root/backend/frontend `.env` files existed at that check; PostgreSQL ports 5432/5433 did not respond and a direct connection was denied by the shell sandbox. After the user reported permissions and both CLIs were ready, verification still found the same CLI failures. Computer Use could not create `/Users/floorwalktech/Library/Caches/com.github.computeruse.service/platform-v1` (`Operation not permitted`), and Railway could not write its update cache. Do not retry these denied operations or use alternate access paths. Sandbox policy must be updated and CLI login must actually complete before proceeding. On December 2, the supplied Railway domain returned Railway's 404 `Application not found` response for `/health`, `/`, and `/api/docs`; no live app has been verified, and no successful migration or reviewer credentials exist yet.

After deployment, continue organization/tax settings, configurable credit policies/permissions, password reset, notifications, and customer access.

Inventory-operation screens currently submit one product line per transfer, adjustment, or count; API models support multiple lines. Transfer receipt is full-transfer only, not partial. Returns cover customer refunds of unapplied sales credit and full payment reversal; arbitrary journal/invoice reversal and supplier-credit refunds remain unimplemented.
