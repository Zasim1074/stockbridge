"""Add source-linked invoice lines for partial billing.

Revision ID: 0002_invoice_items
Revises: 0001_initial
"""

from alembic import op
from sqlalchemy import text

revision = "0002_invoice_items"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS invoice_items (
            id UUID PRIMARY KEY,
            invoice_id UUID NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
            purchase_order_item_id UUID REFERENCES purchase_order_items(id),
            sales_order_item_id UUID REFERENCES sales_order_items(id),
            product_id UUID NOT NULL REFERENCES products(id),
            quantity NUMERIC(18,4) NOT NULL CHECK (quantity > 0),
            unit_price NUMERIC(18,4) NOT NULL,
            tax_rate NUMERIC(7,4) NOT NULL DEFAULT 0,
            line_total NUMERIC(18,2) NOT NULL,
            CONSTRAINT ck_invoice_items_source CHECK (
                (purchase_order_item_id IS NOT NULL AND sales_order_item_id IS NULL)
                OR (purchase_order_item_id IS NULL AND sales_order_item_id IS NOT NULL)
            ),
            CONSTRAINT uq_invoice_items_purchase_source UNIQUE (invoice_id, purchase_order_item_id),
            CONSTRAINT uq_invoice_items_sales_source UNIQUE (invoice_id, sales_order_item_id)
        )
    """))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_invoice_items_invoice_id ON invoice_items (invoice_id)"))
    op.execute(text("""
        INSERT INTO invoice_items (
            id, invoice_id, purchase_order_item_id, sales_order_item_id,
            product_id, quantity, unit_price, tax_rate, line_total
        )
        SELECT gen_random_uuid(), i.id, poi.id, NULL, poi.product_id,
               poi.quantity, poi.unit_price, poi.tax_rate, poi.line_total
        FROM invoices i
        JOIN purchase_orders po ON i.kind = 'purchase' AND i.source_id = po.id
        JOIN purchase_order_items poi ON poi.order_id = po.id
        ON CONFLICT DO NOTHING
        """))
    op.execute(text("""
        INSERT INTO invoice_items (
            id, invoice_id, purchase_order_item_id, sales_order_item_id,
            product_id, quantity, unit_price, tax_rate, line_total
        )
        SELECT gen_random_uuid(), i.id, NULL, soi.id, soi.product_id,
               soi.quantity, soi.unit_price, soi.tax_rate, soi.line_total
        FROM invoices i
        JOIN sales_orders so ON i.kind = 'sales' AND i.source_id = so.id
        JOIN sales_order_items soi ON soi.order_id = so.id
        ON CONFLICT DO NOTHING
        """))
    op.execute(text("""
        INSERT INTO accounts (id, organization_id, code, name, account_type)
        SELECT gen_random_uuid(), organizations.id, 'BANK', 'Bank', 'asset'
        FROM organizations
        WHERE NOT EXISTS (
            SELECT 1 FROM accounts
            WHERE accounts.organization_id = organizations.id AND accounts.code = 'BANK'
        )
    """))


def downgrade() -> None:
    op.execute(text("DROP TABLE IF EXISTS invoice_items"))
