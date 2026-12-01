from app.models.base import *
from app.models.core import *

class DocumentAttachment(Base):
    __tablename__="document_attachments"
    __table_args__=(UniqueConstraint("organization_id","storage_key"),CheckConstraint("size_bytes > 0"))
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    entity_type: Mapped[str]=mapped_column(String(40))
    entity_id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), index=True)
    original_name: Mapped[str]=mapped_column(String(255))
    content_type: Mapped[str]=mapped_column(String(100))
    storage_key: Mapped[str]=mapped_column(String(128))
    size_bytes: Mapped[int]=mapped_column()
    uploaded_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)

