"""Admin API endpoints for managing bookings and calendar."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import and_, select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_db
from app.models import Booking, Lead, Unit, Property

router = APIRouter()


# Pydantic schemas
class CalendarBooking(BaseModel):
    id: str
    title: str
    start: str  # ISO datetime
    end: str  # ISO datetime
    unit_id: str
    unit_title: str
    property_name: str
    lead_name: str
    lead_phone: str
    status: str
    color: str  # For calendar display


class BookingDetail(BaseModel):
    id: str
    unit_id: str
    unit_title: str
    property_name: str
    property_area: str
    rent: int
    lead_id: str
    lead_name: str
    lead_phone: str
    lead_email: Optional[str]
    scheduled_at: str
    status: str
    notes: Optional[str]
    created_at: str


class BookingUpdate(BaseModel):
    status: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    notes: Optional[str] = None


class TimeSlot(BaseModel):
    time: str
    available: bool
    booking_id: Optional[str] = None


class DayAvailability(BaseModel):
    date: str
    slots: List[TimeSlot]


class BookingStats(BaseModel):
    total_bookings: int
    scheduled: int
    confirmed: int
    completed: int
    cancelled: int
    today_bookings: int
    this_week_bookings: int


# Status color mapping
STATUS_COLORS = {
    "scheduled": "#3b82f6",  # Blue
    "confirmed": "#22c55e",  # Green
    "completed": "#6b7280",  # Gray
    "cancelled": "#ef4444",  # Red
    "no_show": "#f97316",    # Orange
}


@router.get("/bookings/calendar", response_model=List[CalendarBooking])
async def get_calendar_bookings(
    start: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end: str = Query(..., description="End date (YYYY-MM-DD)"),
    db: AsyncSession = Depends(get_db),
):
    """Get all bookings for calendar display within a date range."""
    from datetime import timezone
    
    try:
        # Parse dates and make timezone-aware (UTC)
        start_date = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        end_date = (datetime.strptime(end, "%Y-%m-%d") + timedelta(days=1)).replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format")
    
    try:
        query = (
            select(Booking)
            .options(
                selectinload(Booking.unit).selectinload(Unit.property),
                selectinload(Booking.lead)
            )
            .where(
                and_(
                    Booking.scheduled_at >= start_date,
                    Booking.scheduled_at < end_date,
                )
            )
            .order_by(Booking.scheduled_at)
        )
        
        result = await db.execute(query)
        bookings = result.scalars().all()
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    
    calendar_bookings = []
    for booking in bookings:
        # Each viewing is 1 hour
        end_time = booking.scheduled_at + timedelta(hours=1)
        
        calendar_bookings.append(CalendarBooking(
            id=str(booking.id),
            title=f"{booking.lead.name} - {booking.unit.title}" if booking.lead and booking.unit else "Booking",
            start=booking.scheduled_at.isoformat(),
            end=end_time.isoformat(),
            unit_id=str(booking.unit_id),
            unit_title=booking.unit.title if booking.unit else "Unknown",
            property_name=booking.unit.property.name if booking.unit and booking.unit.property else "Unknown",
            lead_name=booking.lead.name if booking.lead else "Unknown",
            lead_phone=booking.lead.phone if booking.lead else "Unknown",
            status=booking.status,
            color=STATUS_COLORS.get(booking.status, "#3b82f6"),
        ))
    
    return calendar_bookings


@router.get("/bookings/{booking_id}", response_model=BookingDetail)
async def get_booking_detail(
    booking_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get detailed information about a specific booking."""
    try:
        uuid_id = UUID(booking_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid booking ID")
    
    query = (
        select(Booking)
        .options(
            selectinload(Booking.unit).selectinload(Unit.property),
            selectinload(Booking.lead)
        )
        .where(Booking.id == uuid_id)
    )
    
    result = await db.execute(query)
    booking = result.scalar_one_or_none()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    
    return BookingDetail(
        id=str(booking.id),
        unit_id=str(booking.unit_id),
        unit_title=booking.unit.title if booking.unit else "Unknown",
        property_name=booking.unit.property.name if booking.unit and booking.unit.property else "Unknown",
        property_area=booking.unit.property.area if booking.unit and booking.unit.property else "Unknown",
        rent=booking.unit.rent if booking.unit else 0,
        lead_id=str(booking.lead_id),
        lead_name=booking.lead.name if booking.lead else "Unknown",
        lead_phone=booking.lead.phone if booking.lead else "Unknown",
        lead_email=booking.lead.email if booking.lead else None,
        scheduled_at=booking.scheduled_at.isoformat(),
        status=booking.status,
        notes=booking.notes,
        created_at=booking.created_at.isoformat(),
    )


@router.patch("/bookings/{booking_id}", response_model=BookingDetail)
async def update_booking(
    booking_id: str,
    update: BookingUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update a booking's status, time, or notes."""
    try:
        uuid_id = UUID(booking_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid booking ID")
    
    query = (
        select(Booking)
        .options(
            selectinload(Booking.unit).selectinload(Unit.property),
            selectinload(Booking.lead)
        )
        .where(Booking.id == uuid_id)
    )
    
    result = await db.execute(query)
    booking = result.scalar_one_or_none()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    
    # Check for time conflicts if rescheduling
    if update.scheduled_at:
        conflict_query = select(Booking).where(
            and_(
                Booking.id != uuid_id,
                Booking.scheduled_at == update.scheduled_at,
                Booking.status.in_(["scheduled", "confirmed"]),
            )
        )
        conflict_result = await db.execute(conflict_query)
        if conflict_result.scalar_one_or_none():
            raise HTTPException(
                status_code=409,
                detail="This time slot is already booked"
            )
        booking.scheduled_at = update.scheduled_at
    
    if update.status:
        booking.status = update.status
    if update.notes is not None:
        booking.notes = update.notes
    
    await db.commit()
    await db.refresh(booking)
    
    return BookingDetail(
        id=str(booking.id),
        unit_id=str(booking.unit_id),
        unit_title=booking.unit.title if booking.unit else "Unknown",
        property_name=booking.unit.property.name if booking.unit and booking.unit.property else "Unknown",
        property_area=booking.unit.property.area if booking.unit and booking.unit.property else "Unknown",
        rent=booking.unit.rent if booking.unit else 0,
        lead_id=str(booking.lead_id),
        lead_name=booking.lead.name if booking.lead else "Unknown",
        lead_phone=booking.lead.phone if booking.lead else "Unknown",
        lead_email=booking.lead.email if booking.lead else None,
        scheduled_at=booking.scheduled_at.isoformat(),
        status=booking.status,
        notes=booking.notes,
        created_at=booking.created_at.isoformat(),
    )


@router.delete("/bookings/{booking_id}")
async def delete_booking(
    booking_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Delete a booking (hard delete)."""
    try:
        uuid_id = UUID(booking_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid booking ID")
    
    query = select(Booking).where(Booking.id == uuid_id)
    result = await db.execute(query)
    booking = result.scalar_one_or_none()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    
    await db.delete(booking)
    await db.commit()
    
    return {"message": "Booking deleted successfully"}


@router.get("/availability/{date_str}", response_model=DayAvailability)
async def get_day_availability(
    date_str: str,
    db: AsyncSession = Depends(get_db),
):
    """Get available time slots for a specific date."""
    try:
        check_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format")
    
    # Define working hours slots (10 AM to 6 PM, hourly)
    all_slots = ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"]
    
    # Sunday has limited hours
    if check_date.weekday() == 6:
        all_slots = ["11:00", "14:00", "15:00"]
    
    # Get existing bookings for this date
    start_dt = datetime.combine(check_date, datetime.min.time())
    end_dt = start_dt + timedelta(days=1)
    
    query = (
        select(Booking)
        .where(
            and_(
                Booking.scheduled_at >= start_dt,
                Booking.scheduled_at < end_dt,
                Booking.status.in_(["scheduled", "confirmed"]),
            )
        )
    )
    
    result = await db.execute(query)
    bookings = result.scalars().all()
    
    # Map booked times
    booked_times = {}
    for booking in bookings:
        time_str = booking.scheduled_at.strftime("%H:%M")
        booked_times[time_str] = str(booking.id)
    
    # Build slots response
    slots = []
    for time in all_slots:
        slots.append(TimeSlot(
            time=time,
            available=time not in booked_times,
            booking_id=booked_times.get(time),
        ))
    
    return DayAvailability(date=date_str, slots=slots)


@router.get("/stats", response_model=BookingStats)
async def get_booking_stats(db: AsyncSession = Depends(get_db)):
    """Get booking statistics for the dashboard."""
    # Total bookings
    total_query = select(func.count(Booking.id))
    total_result = await db.execute(total_query)
    total = total_result.scalar() or 0
    
    # By status
    status_counts = {}
    for status in ["scheduled", "confirmed", "completed", "cancelled"]:
        status_query = select(func.count(Booking.id)).where(Booking.status == status)
        status_result = await db.execute(status_query)
        status_counts[status] = status_result.scalar() or 0
    
    # Today's bookings
    today = datetime.now().date()
    today_start = datetime.combine(today, datetime.min.time())
    today_end = today_start + timedelta(days=1)
    
    today_query = select(func.count(Booking.id)).where(
        and_(
            Booking.scheduled_at >= today_start,
            Booking.scheduled_at < today_end,
            Booking.status.in_(["scheduled", "confirmed"]),
        )
    )
    today_result = await db.execute(today_query)
    today_bookings = today_result.scalar() or 0
    
    # This week's bookings
    week_start = today - timedelta(days=today.weekday())
    week_start_dt = datetime.combine(week_start, datetime.min.time())
    week_end_dt = week_start_dt + timedelta(days=7)
    
    week_query = select(func.count(Booking.id)).where(
        and_(
            Booking.scheduled_at >= week_start_dt,
            Booking.scheduled_at < week_end_dt,
            Booking.status.in_(["scheduled", "confirmed"]),
        )
    )
    week_result = await db.execute(week_query)
    week_bookings = week_result.scalar() or 0
    
    return BookingStats(
        total_bookings=total,
        scheduled=status_counts.get("scheduled", 0),
        confirmed=status_counts.get("confirmed", 0),
        completed=status_counts.get("completed", 0),
        cancelled=status_counts.get("cancelled", 0),
        today_bookings=today_bookings,
        this_week_bookings=week_bookings,
    )


@router.get("/bookings", response_model=List[BookingDetail])
async def list_all_bookings(
    status: Optional[str] = Query(None, description="Filter by status"),
    limit: int = Query(50, description="Max results"),
    db: AsyncSession = Depends(get_db),
):
    """List all bookings with optional filters."""
    query = (
        select(Booking)
        .options(
            selectinload(Booking.unit).selectinload(Unit.property),
            selectinload(Booking.lead)
        )
        .order_by(Booking.scheduled_at.desc())
        .limit(limit)
    )
    
    if status:
        query = query.where(Booking.status == status)
    
    result = await db.execute(query)
    bookings = result.scalars().all()
    
    return [
        BookingDetail(
            id=str(booking.id),
            unit_id=str(booking.unit_id),
            unit_title=booking.unit.title if booking.unit else "Unknown",
            property_name=booking.unit.property.name if booking.unit and booking.unit.property else "Unknown",
            property_area=booking.unit.property.area if booking.unit and booking.unit.property else "Unknown",
            rent=booking.unit.rent if booking.unit else 0,
            lead_id=str(booking.lead_id),
            lead_name=booking.lead.name if booking.lead else "Unknown",
            lead_phone=booking.lead.phone if booking.lead else "Unknown",
            lead_email=booking.lead.email if booking.lead else None,
            scheduled_at=booking.scheduled_at.isoformat(),
            status=booking.status,
            notes=booking.notes,
            created_at=booking.created_at.isoformat(),
        )
        for booking in bookings
    ]
