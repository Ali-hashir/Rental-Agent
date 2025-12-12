"""Booking REST endpoints."""

from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_db
from app.models import Booking, Lead, Unit

router = APIRouter()


# Pydantic schemas
class BookingCreate(BaseModel):
    unit_id: UUID
    lead_name: str
    lead_phone: str
    lead_email: Optional[str] = None
    move_in_date: date
    lease_months: int = 12
    notes: Optional[str] = None


class BookingResponse(BaseModel):
    id: UUID
    unit_id: UUID
    lead_id: UUID
    move_in_date: str
    lease_months: int
    status: str
    notes: Optional[str]
    created_at: datetime
    unit_title: Optional[str] = None
    property_name: Optional[str] = None
    rent: Optional[int] = None
    lead_name: Optional[str] = None
    lead_phone: Optional[str] = None
    
    class Config:
        from_attributes = True


class LeadResponse(BaseModel):
    id: UUID
    name: str
    phone: str
    email: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True


@router.get("", response_model=List[BookingResponse])
async def list_bookings(
    status: Optional[str] = Query(None, description="Filter by status"),
    phone: Optional[str] = Query(None, description="Filter by lead phone"),
    db: AsyncSession = Depends(get_db),
):
    """List all bookings with optional filters."""
    query = (
        select(Booking)
        .options(
            selectinload(Booking.unit).selectinload(Unit.property),
            selectinload(Booking.lead)
        )
        .order_by(Booking.created_at.desc())
    )
    
    if status:
        query = query.where(Booking.status == status)
    if phone:
        query = query.join(Booking.lead).where(Lead.phone.contains(phone))
    
    result = await db.execute(query)
    bookings = result.scalars().all()
    
    return [
        BookingResponse(
            id=booking.id,
            unit_id=booking.unit_id,
            lead_id=booking.lead_id,
            move_in_date=booking.move_in_date.isoformat() if booking.move_in_date else None,
            lease_months=booking.lease_months,
            status=booking.status,
            notes=booking.notes,
            created_at=booking.created_at,
            unit_title=booking.unit.title if booking.unit else None,
            property_name=booking.unit.property.name if booking.unit and booking.unit.property else None,
            rent=booking.unit.rent if booking.unit else None,
            lead_name=booking.lead.name if booking.lead else None,
            lead_phone=booking.lead.phone if booking.lead else None,
        )
        for booking in bookings
    ]


@router.get("/{booking_id}", response_model=BookingResponse)
async def get_booking(
    booking_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get a specific booking."""
    result = await db.execute(
        select(Booking)
        .options(
            selectinload(Booking.unit).selectinload(Unit.property),
            selectinload(Booking.lead)
        )
        .where(Booking.id == booking_id)
    )
    booking = result.scalar_one_or_none()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    
    return BookingResponse(
        id=booking.id,
        unit_id=booking.unit_id,
        lead_id=booking.lead_id,
        move_in_date=booking.move_in_date.isoformat() if booking.move_in_date else None,
        lease_months=booking.lease_months,
        status=booking.status,
        notes=booking.notes,
        created_at=booking.created_at,
        unit_title=booking.unit.title if booking.unit else None,
        property_name=booking.unit.property.name if booking.unit and booking.unit.property else None,
        rent=booking.unit.rent if booking.unit else None,
        lead_name=booking.lead.name if booking.lead else None,
        lead_phone=booking.lead.phone if booking.lead else None,
    )


@router.post("", response_model=BookingResponse, status_code=201)
async def create_booking(
    data: BookingCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new booking."""
    # Verify unit exists and is available
    unit_result = await db.execute(
        select(Unit)
        .options(selectinload(Unit.property))
        .where(Unit.id == data.unit_id)
    )
    unit = unit_result.scalar_one_or_none()
    
    if not unit:
        raise HTTPException(status_code=404, detail="Unit not found")
    if unit.status != "available":
        raise HTTPException(status_code=400, detail="Unit is not available")
    
    # Find or create lead
    lead_result = await db.execute(
        select(Lead).where(Lead.phone == data.lead_phone)
    )
    lead = lead_result.scalar_one_or_none()
    
    if not lead:
        lead = Lead(
            name=data.lead_name,
            phone=data.lead_phone,
            email=data.lead_email,
        )
        db.add(lead)
        await db.flush()
    
    # Create booking
    booking = Booking(
        unit_id=data.unit_id,
        lead_id=lead.id,
        move_in_date=data.move_in_date,
        lease_months=data.lease_months,
        status="pending",
        notes=data.notes,
    )
    db.add(booking)
    
    # Mark unit as reserved
    unit.status = "reserved"
    
    await db.commit()
    await db.refresh(booking)
    
    return BookingResponse(
        id=booking.id,
        unit_id=booking.unit_id,
        lead_id=booking.lead_id,
        move_in_date=booking.move_in_date.isoformat() if booking.move_in_date else None,
        lease_months=booking.lease_months,
        status=booking.status,
        notes=booking.notes,
        created_at=booking.created_at,
        unit_title=unit.title,
        property_name=unit.property.name if unit.property else None,
        rent=unit.rent,
        lead_name=lead.name,
        lead_phone=lead.phone,
    )


@router.patch("/{booking_id}/confirm", response_model=BookingResponse)
async def confirm_booking(
    booking_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Confirm a pending booking."""
    result = await db.execute(
        select(Booking)
        .options(
            selectinload(Booking.unit).selectinload(Unit.property),
            selectinload(Booking.lead)
        )
        .where(Booking.id == booking_id)
    )
    booking = result.scalar_one_or_none()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.status != "pending":
        raise HTTPException(status_code=400, detail="Can only confirm pending bookings")
    
    booking.status = "confirmed"
    booking.unit.status = "occupied"
    
    await db.commit()
    
    return BookingResponse(
        id=booking.id,
        unit_id=booking.unit_id,
        lead_id=booking.lead_id,
        move_in_date=booking.move_in_date.isoformat() if booking.move_in_date else None,
        lease_months=booking.lease_months,
        status=booking.status,
        notes=booking.notes,
        created_at=booking.created_at,
        unit_title=booking.unit.title if booking.unit else None,
        property_name=booking.unit.property.name if booking.unit and booking.unit.property else None,
        rent=booking.unit.rent if booking.unit else None,
        lead_name=booking.lead.name if booking.lead else None,
        lead_phone=booking.lead.phone if booking.lead else None,
    )


@router.delete("/{booking_id}")
async def cancel_booking(
    booking_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Cancel a booking."""
    result = await db.execute(
        select(Booking)
        .options(selectinload(Booking.unit))
        .where(Booking.id == booking_id)
    )
    booking = result.scalar_one_or_none()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.status == "cancelled":
        raise HTTPException(status_code=400, detail="Booking already cancelled")
    
    booking.status = "cancelled"
    
    # Make unit available again
    if booking.unit:
        booking.unit.status = "available"
    
    await db.commit()
    
    return {"status": "success", "message": "Booking cancelled"}


@router.get("/leads/{phone}", response_model=LeadResponse)
async def get_lead_by_phone(
    phone: str,
    db: AsyncSession = Depends(get_db),
):
    """Get lead by phone number."""
    result = await db.execute(
        select(Lead).where(Lead.phone == phone)
    )
    lead = result.scalar_one_or_none()
    
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    
    return lead
