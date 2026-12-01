"""Add organization-scoped support tickets."""

from alembic import op
from sqlalchemy import text

revision = "0008_support_tickets"
down_revision = "0007_document_attachments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS support_tickets (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id),
            created_by UUID NOT NULL REFERENCES users(id),
            subject VARCHAR(160) NOT NULL,
            description TEXT NOT NULL,
            category VARCHAR(40) NOT NULL,
            priority VARCHAR(20) NOT NULL DEFAULT 'normal',
            status VARCHAR(20) NOT NULL DEFAULT 'open',
            created_at TIMESTAMPTZ NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL
        )
    """))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_support_tickets_organization_id ON support_tickets (organization_id)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_support_tickets_created_by ON support_tickets (created_by)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_support_tickets_status ON support_tickets (status)"))


def downgrade() -> None:
    op.execute(text("DROP TABLE IF EXISTS support_tickets"))
