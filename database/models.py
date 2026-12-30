from sqlalchemy import (
    Column,
    Integer,
    String,
    Numeric,
    Boolean,
    DateTime,
    Text
)

from database.database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(String, unique=True, nullable=False, index=True)
    customer_name = Column(String, nullable=False)
    customer_tier = Column(String, nullable=False)
    carrier = Column(String, nullable=True)
    promised_at = Column(DateTime, nullable=False)
    contracted_rate = Column(Numeric(12, 2), nullable=False)
    order_value = Column(Numeric(12, 2), nullable=False)
    currency = Column(String, default="USD")
    status = Column(String, default="Pending")
    cancelled = Column(Boolean, default=False)


class TrackingEvent(Base):
    __tablename__ = "tracking_events"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String, unique=True, nullable=False)
    order_id = Column(String, nullable=False, index=True)
    status = Column(String, nullable=False)
    event_time = Column(DateTime, nullable=False)
    carrier = Column(String, nullable=True)


class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(Integer, primary_key=True, index=True)
    invoice_id = Column(String, unique=True, nullable=False)
    order_id = Column(String, nullable=False, index=True)
    billed_amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String, default="USD")
    invoice_date = Column(DateTime, nullable=False)


class Quarantine(Base):
    __tablename__ = "quarantine"

    id = Column(Integer, primary_key=True, index=True)
    source = Column(String, nullable=False)
    record_key = Column(String, nullable=True)
    raw_payload = Column(Text, nullable=False)
    reason = Column(Text, nullable=False)
    quarantined_at = Column(DateTime, nullable=False)


class ExceptionRecord(Base):
    __tablename__ = "exceptions"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(String, nullable=True)
    exception_type = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    dollar_impact = Column(Numeric(12, 2), default=0)
    carrier = Column(String, nullable=True)
    customer_tier = Column(String, nullable=True)
    resolved = Column(Boolean, default=False)


