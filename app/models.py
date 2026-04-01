"""Database models for fintech transaction processing."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum

from sqlalchemy import (
    Column, String, Numeric, DateTime, Enum as SQLEnum,
    Index, Boolean, Text, create_engine
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base, sessionmaker

from config import get_settings

Base = declarative_base()


class TransactionStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    REVERSED = "reversed"


class TransactionType(str, Enum):
    PAYMENT = "payment"
    TRANSFER = "transfer"
    WITHDRAWAL = "withdrawal"
    DEPOSIT = "deposit"
    REFUND = "refund"


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reference_id = Column(String(64), unique=True, nullable=False, index=True)
    transaction_type = Column(SQLEnum(TransactionType), nullable=False)
    status = Column(SQLEnum(TransactionStatus), default=TransactionStatus.PENDING, nullable=False)
    amount = Column(Numeric(precision=18, scale=2), nullable=False)
    currency = Column(String(3), nullable=False, default="USD")
    source_account = Column(String(64), nullable=False)
    destination_account = Column(String(64), nullable=False)
    description = Column(Text, nullable=True)
    region = Column(String(20), nullable=False)
    idempotency_key = Column(String(128), unique=True, nullable=False)
    encrypted = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("idx_transactions_status_created", "status", "created_at"),
        Index("idx_transactions_source", "source_account", "created_at"),
        Index("idx_transactions_destination", "destination_account", "created_at"),
        Index("idx_transactions_region_status", "region", "status"),
    )

    def to_dict(self):
        return {
            "id": str(self.id),
            "reference_id": self.reference_id,
            "transaction_type": self.transaction_type.value,
            "status": self.status.value,
            "amount": str(self.amount),
            "currency": self.currency,
            "source_account": self.source_account,
            "destination_account": self.destination_account,
            "description": self.description,
            "region": self.region,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class HealthRecord(Base):
    __tablename__ = "health_records"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    region = Column(String(20), nullable=False)
    service = Column(String(64), nullable=False)
    status = Column(String(20), nullable=False)
    latency_ms = Column(Numeric(precision=10, scale=2), nullable=True)
    details = Column(Text, nullable=True)
    checked_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("idx_health_region_service", "region", "service", "checked_at"),
    )


def get_engine(database_url: str = None):
    settings = get_settings()
    url = database_url or settings.database_url
    return create_engine(
        url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_pre_ping=True,
    )


def get_read_engine():
    settings = get_settings()
    return create_engine(
        settings.read_replica_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_pre_ping=True,
    )


def get_session_factory(engine=None):
    if engine is None:
        engine = get_engine()
    return sessionmaker(bind=engine)
