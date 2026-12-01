"""Add warehouse transfers, stock adjustments, and physical counts."""

from alembic import op
from sqlalchemy import text

revision = "0004_inventory_operations"
down_revision = "0003_returns_and_reversals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS stock_transfers (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id),
            number VARCHAR(40) NOT NULL,
            from_warehouse_id UUID NOT NULL REFERENCES warehouses(id),
            to_warehouse_id UUID NOT NULL REFERENCES warehouses(id),
            status VARCHAR(20) NOT NULL DEFAULT 'draft',
            created_by UUID NOT NULL REFERENCES users(id),
            dispatched_at TIMESTAMPTZ,
            received_at TIMESTAMPTZ,
            CONSTRAINT uq_stock_transfers_org_number UNIQUE (organization_id, number),
            CONSTRAINT ck_stock_transfer_warehouses CHECK (from_warehouse_id <> to_warehouse_id)
        )
    """))
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS stock_transfer_items (
            id UUID PRIMARY KEY,
            transfer_id UUID NOT NULL REFERENCES stock_transfers(id) ON DELETE CASCADE,
            product_id UUID NOT NULL REFERENCES products(id),
            quantity NUMERIC(18,4) NOT NULL CHECK (quantity > 0),
            unit_cost NUMERIC(18,4) NOT NULL DEFAULT 0 CHECK (unit_cost >= 0),
            CONSTRAINT uq_stock_transfer_item_product UNIQUE (transfer_id, product_id)
        )
    """))
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS stock_adjustments (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id),
            number VARCHAR(40) NOT NULL,
            warehouse_id UUID NOT NULL REFERENCES warehouses(id),
            status VARCHAR(20) NOT NULL DEFAULT 'submitted',
            reason TEXT NOT NULL,
            created_by UUID NOT NULL REFERENCES users(id),
            approved_by UUID REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL,
            posted_at TIMESTAMPTZ,
            CONSTRAINT uq_stock_adjustments_org_number UNIQUE (organization_id, number)
        )
    """))
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS stock_adjustment_items (
            id UUID PRIMARY KEY,
            adjustment_id UUID NOT NULL REFERENCES stock_adjustments(id) ON DELETE CASCADE,
            product_id UUID NOT NULL REFERENCES products(id),
            quantity_delta NUMERIC(18,4) NOT NULL DEFAULT 0,
            blocked_delta NUMERIC(18,4) NOT NULL DEFAULT 0,
            disposition VARCHAR(20) NOT NULL DEFAULT 'resalable',
            unit_cost NUMERIC(18,4) NOT NULL DEFAULT 0,
            reason TEXT,
            CONSTRAINT uq_stock_adjustment_item_product UNIQUE (adjustment_id, product_id),
            CONSTRAINT ck_stock_adjustment_item_change CHECK (
                (quantity_delta <> 0 OR blocked_delta <> 0) AND unit_cost >= 0
            )
        )
    """))
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS stock_counts (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id),
            number VARCHAR(40) NOT NULL,
            warehouse_id UUID NOT NULL REFERENCES warehouses(id),
            status VARCHAR(20) NOT NULL DEFAULT 'counting',
            reason TEXT NOT NULL,
            created_by UUID NOT NULL REFERENCES users(id),
            reconciled_by UUID REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL,
            reconciled_at TIMESTAMPTZ,
            CONSTRAINT uq_stock_counts_org_number UNIQUE (organization_id, number)
        )
    """))
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS stock_count_items (
            id UUID PRIMARY KEY,
            count_id UUID NOT NULL REFERENCES stock_counts(id) ON DELETE CASCADE,
            product_id UUID NOT NULL REFERENCES products(id),
            snapshot_qty NUMERIC(18,4) NOT NULL CHECK (snapshot_qty >= 0),
            counted_qty NUMERIC(18,4) NOT NULL CHECK (counted_qty >= 0),
            snapshot_version INTEGER NOT NULL DEFAULT 0,
            CONSTRAINT uq_stock_count_item_product UNIQUE (count_id, product_id)
        )
    """))
    for table in (
        "stock_transfers", "stock_transfer_items", "stock_adjustments",
        "stock_adjustment_items", "stock_counts", "stock_count_items",
    ):
        id_column = "organization_id" if table in ("stock_transfers", "stock_adjustments", "stock_counts") else (
            "transfer_id" if table == "stock_transfer_items" else (
                "adjustment_id" if table == "stock_adjustment_items" else "count_id"
            )
        )
        index_name = f"ix_{table}_{id_column}"
        op.execute(text(f"CREATE INDEX IF NOT EXISTS {index_name} ON {table} ({id_column})"))
    op.execute(text("""
        INSERT INTO accounts (id, organization_id, code, name, account_type)
        SELECT gen_random_uuid(), organizations.id, 'INVENTORY_TRANSIT', 'Inventory in Transit', 'asset'
        FROM organizations
        WHERE NOT EXISTS (
            SELECT 1 FROM accounts WHERE accounts.organization_id=organizations.id AND accounts.code='INVENTORY_TRANSIT'
        )
    """))
    op.execute(text("""
        INSERT INTO accounts (id, organization_id, code, name, account_type)
        SELECT gen_random_uuid(), organizations.id, 'STOCK_ADJUSTMENTS', 'Stock Adjustments', 'expense'
        FROM organizations
        WHERE NOT EXISTS (
            SELECT 1 FROM accounts WHERE accounts.organization_id=organizations.id AND accounts.code='STOCK_ADJUSTMENTS'
        )
    """))


def downgrade() -> None:
    for table in (
        "stock_count_items", "stock_counts", "stock_adjustment_items",
        "stock_adjustments", "stock_transfer_items", "stock_transfers",
    ):
        op.execute(text(f"DROP TABLE IF EXISTS {table}"))
    op.execute(text("""
        DELETE FROM accounts
        WHERE code IN ('INVENTORY_TRANSIT', 'STOCK_ADJUSTMENTS')
        AND NOT EXISTS (
            SELECT 1 FROM journal_lines WHERE journal_lines.account_id=accounts.id
        )
    """))
