"""Support auditable partial warehouse transfer receipts."""

from alembic import op
from sqlalchemy import text

revision = "0009_partial_transfer_receipts"
down_revision = "0008_support_tickets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text("""
        ALTER TABLE stock_transfer_items
        ADD COLUMN IF NOT EXISTS received_qty NUMERIC(18, 4) NOT NULL DEFAULT 0
    """))
    op.execute(text("""
        UPDATE stock_transfer_items AS item
        SET received_qty = item.quantity
        FROM stock_transfers AS transfer
        WHERE item.transfer_id = transfer.id
          AND transfer.status = 'received'
    """))
    op.execute(text("""
        ALTER TABLE stock_transfer_items
        ALTER COLUMN received_qty DROP DEFAULT
    """))
    op.execute(text("""
        DO $migration$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'ck_stock_transfer_items_received_range'
                  AND conrelid = 'stock_transfer_items'::regclass
            ) THEN
                ALTER TABLE stock_transfer_items
                ADD CONSTRAINT ck_stock_transfer_items_received_range
                CHECK (received_qty >= 0 AND received_qty <= quantity);
            END IF;
        END
        $migration$;
    """))
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS stock_transfer_receipts (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id),
            transfer_id UUID NOT NULL REFERENCES stock_transfers(id),
            number VARCHAR(40) NOT NULL,
            received_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL REFERENCES users(id),
            CONSTRAINT uq_stock_transfer_receipt_org_number
                UNIQUE (organization_id, number)
        )
    """))
    op.execute(text("""
        CREATE INDEX IF NOT EXISTS ix_stock_transfer_receipts_organization_id
        ON stock_transfer_receipts (organization_id)
    """))
    op.execute(text("""
        CREATE INDEX IF NOT EXISTS ix_stock_transfer_receipts_transfer_id
        ON stock_transfer_receipts (transfer_id)
    """))
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS stock_transfer_receipt_items (
            id UUID PRIMARY KEY,
            receipt_id UUID NOT NULL REFERENCES stock_transfer_receipts(id) ON DELETE CASCADE,
            transfer_item_id UUID NOT NULL REFERENCES stock_transfer_items(id),
            received_qty NUMERIC(18, 4) NOT NULL,
            CONSTRAINT uq_stock_transfer_receipt_item
                UNIQUE (receipt_id, transfer_item_id),
            CONSTRAINT ck_stock_transfer_receipt_item_received_qty
                CHECK (received_qty > 0)
        )
    """))
    op.execute(text("""
        CREATE INDEX IF NOT EXISTS ix_stock_transfer_receipt_items_receipt_id
        ON stock_transfer_receipt_items (receipt_id)
    """))
    op.execute(text("""
        CREATE INDEX IF NOT EXISTS ix_stock_transfer_receipt_items_transfer_item_id
        ON stock_transfer_receipt_items (transfer_item_id)
    """))


def downgrade() -> None:
    op.execute(text("DROP TABLE stock_transfer_receipt_items"))
    op.execute(text("DROP TABLE stock_transfer_receipts"))
    op.execute(text("""
        ALTER TABLE stock_transfer_items
        DROP CONSTRAINT ck_stock_transfer_items_received_range
    """))
    op.execute(text("ALTER TABLE stock_transfer_items DROP COLUMN received_qty"))
