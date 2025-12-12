"""Booking model - represents scheduled property viewings."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .lead import Lead
    from .unit import Unit


class Booking(Base):
    """Booking model representing a scheduled property viewing."""

    __tablename__ = "bookings"
    __table_args__ = (
        # Prevent double-booking the same time slot
        UniqueConstraint('scheduled_at', name='uq_booking_time_slot'),
        # Index for finding bookings by status
        Index('idx_bookings_status_scheduled', 'status', 'scheduled_at'),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("units.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default="scheduled",
        index=True,
    )  # scheduled, confirmed, completed, cancelled, no_show
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    unit: Mapped["Unit"] = relationship(
        "Unit",
        back_populates="bookings",
    )
    lead: Mapped["Lead"] = relationship(
        "Lead",
        back_populates="bookings",
    )

    def __repr__(self) -> str:
        return f"<Booking {self.id} - {self.status}>"
