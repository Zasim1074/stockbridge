"""Add organization-scoped protected file attachments."""

from alembic import op
from sqlalchemy import text

revision = "0007_document_attachments"
down_revision = "0006_delivery_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text("""
        CREATE TABLE IF NOT EXISTS document_attachments (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id),
            entity_type VARCHAR(40) NOT NULL,
            entity_id UUID NOT NULL,
            original_name VARCHAR(255) NOT NULL,
            content_type VARCHAR(100) NOT NULL,
            storage_key VARCHAR(128) NOT NULL,
            size_bytes BIGINT NOT NULL CHECK (size_bytes > 0),
            uploaded_by UUID NOT NULL REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL,
            CONSTRAINT uq_document_attachments_org_storage UNIQUE (organization_id, storage_key)
        )
    """))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_document_attachments_organization_id ON document_attachments (organization_id)"))
    op.execute(text("CREATE INDEX IF NOT EXISTS ix_document_attachments_entity_id ON document_attachments (entity_id)"))


def downgrade() -> None:
    op.execute(text("DROP TABLE IF EXISTS document_attachments"))
