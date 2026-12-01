"""Add staged deliveries, failure returns, and collection reconciliation."""

from alembic import op
from sqlalchemy import text

revision = "0006_delivery_operations"
down_revision = "0005_expenses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for column, sql_type in (
        ("picked_at", "TIMESTAMPTZ"),
        ("packed_at", "TIMESTAMPTZ"),
        ("failure_reason", "TEXT"),
        ("returned_at", "TIMESTAMPTZ"),
    ):
        op.execute(text(f"ALTER TABLE deliveries ADD COLUMN IF NOT EXISTS {column} {sql_type}"))
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS delivery_collections (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id),
            number VARCHAR(40) NOT NULL,
            delivery_id UUID NOT NULL REFERENCES deliveries(id),
            idempotency_key UUID NOT NULL,
            amount NUMERIC(18,2) NOT NULL CHECK (amount > 0),
            method VARCHAR(10) NOT NULL CHECK (method IN ('cash', 'bank')),
            reference VARCHAR(100),
            status VARCHAR(20) NOT NULL DEFAULT 'recorded',
            payment_id UUID UNIQUE REFERENCES payments(id),
            recorded_by UUID NOT NULL REFERENCES users(id),
            reconciled_by UUID REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL,
            reconciled_at TIMESTAMPTZ,
            CONSTRAINT uq_delivery_collections_org_number UNIQUE (organization_id, number),
            CONSTRAINT uq_delivery_collections_idempotency UNIQUE (organization_id, idempotency_key)
        )
    """))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_delivery_collections_organization_id ON delivery_collections (organization_id)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_delivery_collections_delivery_id ON delivery_collections (delivery_id)"))


def downgrade() -> None:
    op.execute(text("DROP TABLE IF EXISTS delivery_collections"))
    for column in ("returned_at", "failure_reason", "packed_at", "picked_at"):
        op.execute(text(f"ALTER TABLE deliveries DROP COLUMN IF EXISTS {column}"))
