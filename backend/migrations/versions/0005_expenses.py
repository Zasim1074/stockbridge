"""Add expense categories and approved expense postings."""

from alembic import op
from sqlalchemy import text

revision = "0005_expenses"
down_revision = "0004_inventory_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS expense_categories (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id),
            name VARCHAR(100) NOT NULL,
            account_id UUID NOT NULL REFERENCES accounts(id),
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            CONSTRAINT uq_expense_categories_org_name UNIQUE (organization_id, name)
        )
    """))
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS expenses (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id),
            number VARCHAR(40) NOT NULL,
            category_id UUID NOT NULL REFERENCES expense_categories(id),
            payee_id UUID REFERENCES parties(id),
            description VARCHAR(500) NOT NULL,
            amount NUMERIC(18,2) NOT NULL CHECK (amount > 0),
            expense_date DATE NOT NULL,
            method VARCHAR(10) NOT NULL CHECK (method IN ('cash', 'bank')),
            reference VARCHAR(100),
            status VARCHAR(20) NOT NULL DEFAULT 'submitted',
            created_by UUID NOT NULL REFERENCES users(id),
            approved_by UUID REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL,
            posted_at TIMESTAMPTZ,
            CONSTRAINT uq_expenses_org_number UNIQUE (organization_id, number)
        )
    """))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_expense_categories_organization_id ON expense_categories (organization_id)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_expenses_organization_id ON expenses (organization_id)"))
    op.execute(text("""
        INSERT INTO accounts (id, organization_id, code, name, account_type)
        SELECT gen_random_uuid(), organizations.id, 'GENERAL_EXPENSES', 'General Expenses', 'expense'
        FROM organizations
        WHERE NOT EXISTS (
            SELECT 1 FROM accounts WHERE accounts.organization_id=organizations.id AND accounts.code='GENERAL_EXPENSES'
        )
    """))


def downgrade() -> None:
    op.execute(text("DROP TABLE IF EXISTS expenses"))
    op.execute(text("DROP TABLE IF EXISTS expense_categories"))
    op.execute(text("""
        DELETE FROM accounts
        WHERE code='GENERAL_EXPENSES'
        AND NOT EXISTS (
            SELECT 1 FROM journal_lines WHERE journal_lines.account_id=accounts.id
        )
    """))
