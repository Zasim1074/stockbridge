from app.models.base import *

class Role(str, enum.Enum):
    OWNER="owner"; PURCHASE="purchase_manager"; INVENTORY="inventory_manager"; SALES="sales_manager"; ACCOUNTANT="accountant"; WAREHOUSE="warehouse_staff"; DELIVERY="delivery_person"; SALESPERSON="salesperson"; CUSTOMER="customer"
class PartyKind(str, enum.Enum): CUSTOMER="customer"; SUPPLIER="supplier"; BOTH="both"
class DocStatus(str, enum.Enum): DRAFT="draft"; SUBMITTED="submitted"; APPROVED="approved"; POSTED="posted"; CONFIRMED="confirmed"; PARTIAL="partial"; COMPLETE="complete"; CANCELLED="cancelled"; CREDIT_HOLD="credit_hold"
class PaymentDirection(str, enum.Enum): RECEIPT="receipt"; PAYMENT="payment"

class Organization(Base):
    __tablename__="organizations"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    name: Mapped[str]=mapped_column(String(160), unique=True)
    gstin: Mapped[str|None]=mapped_column(String(15))
    timezone: Mapped[str]=mapped_column(String(50), default="Asia/Kolkata")
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)

class User(Base):
    __tablename__="users"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    email: Mapped[str]=mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str]=mapped_column(String(120))
    password_hash: Mapped[str]=mapped_column(String(255))
    role: Mapped[Role]=mapped_column(Enum(Role, name="user_role"))
    is_active: Mapped[bool]=mapped_column(Boolean, default=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)

class RefreshSession(Base):
    __tablename__="refresh_sessions"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    user_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str]=mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))

class SupportTicket(Base):
    __tablename__="support_tickets"
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True), primary_key=True, default=uid)
    organization_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("organizations.id"), index=True)
    created_by: Mapped[uuid.UUID]=mapped_column(ForeignKey("users.id"), index=True)
    subject: Mapped[str]=mapped_column(String(160))
    description: Mapped[str]=mapped_column(Text)
    category: Mapped[str]=mapped_column(String(40))
    priority: Mapped[str]=mapped_column(String(20), default="normal")
    status: Mapped[str]=mapped_column(String(20), default="open", index=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now, onupdate=now)

