"""Add inspected returns, customer refunds, and payment reversals."""

from alembic import op
from sqlalchemy import text

revision = "0003_returns_and_reversals"
down_revision = "0002_invoice_items"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS return_documents (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id),
            number VARCHAR(40) NOT NULL,
            kind VARCHAR(20) NOT NULL,
            invoice_id UUID NOT NULL REFERENCES invoices(id),
            party_id UUID NOT NULL REFERENCES parties(id),
            warehouse_id UUID NOT NULL REFERENCES warehouses(id),
            status VARCHAR(20) NOT NULL DEFAULT 'submitted',
            reason TEXT NOT NULL,
            total NUMERIC(18,2) NOT NULL DEFAULT 0,
            applied_amount NUMERIC(18,2) NOT NULL DEFAULT 0,
            refunded_amount NUMERIC(18,2) NOT NULL DEFAULT 0,
            created_by UUID NOT NULL REFERENCES users(id),
            inspected_by UUID REFERENCES users(id),
            approved_by UUID REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL,
            inspected_at TIMESTAMPTZ,
            posted_at TIMESTAMPTZ,
            CONSTRAINT uq_return_documents_org_number UNIQUE (organization_id, number),
            CONSTRAINT ck_return_documents_amounts CHECK (
                total >= 0 AND applied_amount >= 0 AND refunded_amount >= 0
                AND applied_amount + refunded_amount <= total
            )
        )
    """))
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS return_document_items (
            id UUID PRIMARY KEY,
            return_id UUID NOT NULL REFERENCES return_documents(id) ON DELETE CASCADE,
            invoice_item_id UUID NOT NULL REFERENCES invoice_items(id),
            product_id UUID NOT NULL REFERENCES products(id),
            quantity NUMERIC(18,4) NOT NULL CHECK (quantity > 0),
            unit_price NUMERIC(18,4) NOT NULL,
            tax_rate NUMERIC(7,4) NOT NULL DEFAULT 0,
            line_total NUMERIC(18,2) NOT NULL CHECK (line_total >= 0),
            unit_cost NUMERIC(18,4) NOT NULL DEFAULT 0 CHECK (unit_cost >= 0),
            disposition VARCHAR(20) NOT NULL DEFAULT 'quarantined',
            inspection_note TEXT,
            CONSTRAINT uq_return_document_item_source UNIQUE (return_id, invoice_item_id)
        )
    """))
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS customer_refunds (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id),
            return_id UUID NOT NULL REFERENCES return_documents(id),
            amount NUMERIC(18,2) NOT NULL CHECK (amount > 0),
            method VARCHAR(30) NOT NULL,
            reference VARCHAR(100),
            created_by UUID NOT NULL REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL
        )
    """))
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS financial_reversals (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id),
            source_type VARCHAR(40) NOT NULL,
            source_id UUID NOT NULL,
            reason TEXT NOT NULL,
            created_by UUID NOT NULL REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL,
            CONSTRAINT uq_financial_reversals_source UNIQUE (organization_id, source_type, source_id)
        )
    """))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_return_documents_invoice_id ON return_documents (invoice_id)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_return_documents_organization_id ON return_documents (organization_id)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_return_document_items_return_id ON return_document_items (return_id)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_customer_refunds_organization_id ON customer_refunds (organization_id)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_customer_refunds_return_id ON customer_refunds (return_id)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_financial_reversals_organization_id ON financial_reversals (organization_id)"))
    op.execute(text("""
        INSERT INTO accounts (id, organization_id, code, name, account_type)
        SELECT gen_random_uuid(), organizations.id, 'SALES_RETURNS', 'Sales Returns', 'expense'
        FROM organizations
        WHERE NOT EXISTS (
            SELECT 1 FROM accounts WHERE accounts.organization_id=organizations.id AND accounts.code='SALES_RETURNS'
        )
    """))
    op.execute(text("""
        INSERT INTO accounts (id, organization_id, code, name, account_type)
        SELECT gen_random_uuid(), organizations.id, 'PURCHASE_RETURNS', 'Purchase Returns', 'expense'
        FROM organizations
        WHERE NOT EXISTS (
            SELECT 1 FROM accounts WHERE accounts.organization_id=organizations.id AND accounts.code='PURCHASE_RETURNS'
        )
    """))


def downgrade() -> None:
    op.execute(text("DROP TABLE IF EXISTS financial_reversals"))
    op.execute(text("DROP TABLE IF EXISTS customer_refunds"))
    op.execute(text("DROP TABLE IF EXISTS return_document_items"))
    op.execute(text("DROP TABLE IF EXISTS return_documents"))
    op.execute(text("""
        DELETE FROM accounts
        WHERE code IN ('SALES_RETURNS', 'PURCHASE_RETURNS')
        AND NOT EXISTS (
            SELECT 1 FROM journal_lines WHERE journal_lines.account_id=accounts.id
        )
    """))
