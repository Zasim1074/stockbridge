# StockBridge engineering continuity

Preserve the React/Vite/TypeScript/plain-CSS and FastAPI/PostgreSQL architecture. Review current code before editing; use additive Alembic migrations, keep posted financial records immutable, and update journals and stock in the same transaction. Do not claim features complete without integrated API and browser workflows.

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

## Next required item

Immediate task is live assessment deployment. Blockers confirmed December 1, 2026: global `railway`/`vercel` binaries are absent; ephemeral CLI checks found Railway `Unauthorized` and Vercel `Logged out`; no root/backend/frontend `.env` files exist; PostgreSQL ports 5432/5433 do not respond and a direct connection was denied by the shell sandbox. After the user reported permissions and both CLIs were ready, the verification still reported the same failures. Computer Use could not create `/Users/floorwalktech/Library/Caches/com.github.computeruse.service/platform-v1` (`Operation not permitted`), and Railway could not write its update cache. Do not retry these denied operations or use alternate access paths. Sandbox policy must be updated and CLI login must actually complete before proceeding. No live URL, migration application, or reviewer credentials exist yet.

After deployment, continue organization/tax settings, configurable credit policies/permissions, password reset, notifications, and customer access. The local attachment adapter is not a production object-storage adapter.

Inventory-operation screens currently submit one product line per transfer, adjustment, or count; API models support multiple lines. Transfer receipt is full-transfer only, not partial. Returns cover customer refunds of unapplied sales credit and full payment reversal; arbitrary journal/invoice reversal and supplier-credit refunds remain unimplemented.
