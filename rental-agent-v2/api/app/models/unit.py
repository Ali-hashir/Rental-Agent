"""Unit model - represents individual rental apartments."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .booking import Booking
    from .property import Property


class Unit(Base):
    """Unit model representing an individual apartment for rent."""

    __tablename__ = "units"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("properties.id", ondelete="CASCADE"),
        nullable=False,
    )
    
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    beds: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    baths: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    sqft: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    rent: Mapped[int] = mapped_column(Integer, nullable=False)  # PKR per month
    deposit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    furnished: Mapped[bool] = mapped_column(Boolean, default=False)
    amenities: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    images: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    available_from: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(50),
        default="available",
    )  # available, leased, maintenance
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    # Relationships
    property: Mapped["Property"] = relationship(
        "Property",
        back_populates="units",
    )
    bookings: Mapped[List["Booking"]] = relationship(
        "Booking",
        back_populates="unit",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Unit {self.title} - {self.beds}BR>"
