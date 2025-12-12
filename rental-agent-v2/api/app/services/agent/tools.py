"""Tool definitions and implementations for the rental agent."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Booking, Lead, Property, Unit

logger = logging.getLogger(__name__)


# Tool definitions for Gemini function calling
TOOL_DEFINITIONS = [
    {
        "name": "search_units",
        "description": "Search for available rental units based on criteria like bedrooms, budget, and area. Always use this before recommending properties.",
        "parameters": {
            "type": "object",
            "properties": {
                "beds": {
                    "type": "integer",
                    "description": "Number of bedrooms (0 for studio)",
                },
                "max_rent": {
                    "type": "integer",
                    "description": "Maximum monthly rent in PKR",
                },
                "min_rent": {
                    "type": "integer",
                    "description": "Minimum monthly rent in PKR",
                },
                "area": {
                    "type": "string",
                    "description": "Preferred area (Clifton, DHA, Gulshan, Bahria Town)",
                },
                "furnished": {
                    "type": "boolean",
                    "description": "Whether the unit should be furnished",
                },
            },
            "required": [],
        },
    },
    {
        "name": "get_unit_details",
        "description": "Get detailed information about a specific unit including all amenities and availability.",
        "parameters": {
            "type": "object",
            "properties": {
                "unit_id": {
                    "type": "string",
                    "description": "The unique ID of the unit",
                },
            },
            "required": ["unit_id"],
        },
    },
    {
        "name": "check_availability",
        "description": "Check if a unit is available for viewing on a specific date.",
        "parameters": {
            "type": "object",
            "properties": {
                "unit_id": {
                    "type": "string",
                    "description": "The unique ID of the unit",
                },
                "date": {
                    "type": "string",
                    "description": "The date to check (YYYY-MM-DD format)",
                },
            },
            "required": ["unit_id"],
        },
    },
    {
        "name": "create_booking",
        "description": "Create a viewing appointment for a unit. Requires lead name, phone, unit ID, and scheduled time.",
        "parameters": {
            "type": "object",
            "properties": {
                "unit_id": {
                    "type": "string",
                    "description": "The unique ID of the unit to book",
                },
                "lead_name": {
                    "type": "string",
                    "description": "The name of the person booking",
                },
                "lead_phone": {
                    "type": "string",
                    "description": "Phone number of the person booking",
                },
                "scheduled_date": {
                    "type": "string",
                    "description": "Date for the viewing (YYYY-MM-DD)",
                },
                "scheduled_time": {
                    "type": "string",
                    "description": "Time for the viewing (HH:MM, 24-hour format)",
                },
            },
            "required": ["unit_id", "lead_name", "lead_phone", "scheduled_date", "scheduled_time"],
        },
    },
    {
        "name": "cancel_booking",
        "description": "Cancel an existing viewing appointment.",
        "parameters": {
            "type": "object",
            "properties": {
                "booking_id": {
                    "type": "string",
                    "description": "The unique ID of the booking to cancel",
                },
                "phone": {
                    "type": "string",
                    "description": "Phone number to look up bookings (alternative to booking_id)",
                },
            },
            "required": [],
        },
    },
    {
        "name": "list_bookings",
        "description": "List all bookings for a lead by their phone number.",
        "parameters": {
            "type": "object",
            "properties": {
                "phone": {
                    "type": "string",
                    "description": "Phone number of the lead",
                },
            },
            "required": ["phone"],
        },
    },
]


async def execute_tool(
    tool_name: str,
    arguments: dict[str, Any],
    db: AsyncSession,
) -> dict[str, Any]:
    """Execute a tool and return the result."""
    logger.info(f"Executing tool: {tool_name} with args: {arguments}")
    
    try:
        if tool_name == "search_units":
            return await search_units(db, **arguments)
        elif tool_name == "get_unit_details":
            return await get_unit_details(db, arguments.get("unit_id", ""))
        elif tool_name == "check_availability":
            return await check_availability(
                db,
                arguments.get("unit_id", ""),
                arguments.get("date"),
            )
        elif tool_name == "create_booking":
            return await create_booking(
                db,
                unit_id=arguments.get("unit_id", ""),
                lead_name=arguments.get("lead_name", ""),
                lead_phone=arguments.get("lead_phone", ""),
                scheduled_date=arguments.get("scheduled_date", ""),
                scheduled_time=arguments.get("scheduled_time", ""),
            )
        elif tool_name == "cancel_booking":
            return await cancel_booking(
                db,
                booking_id=arguments.get("booking_id"),
                phone=arguments.get("phone"),
            )
        elif tool_name == "list_bookings":
            return await list_bookings(db, arguments.get("phone", ""))
        else:
            return {"error": f"Unknown tool: {tool_name}"}
    except Exception as e:
        logger.error(f"Error executing tool {tool_name}: {e}")
        return {"error": str(e)}


async def search_units(
    db: AsyncSession,
    beds: Optional[int] = None,
    max_rent: Optional[int] = None,
    min_rent: Optional[int] = None,
    area: Optional[str] = None,
    furnished: Optional[bool] = None,
) -> dict[str, Any]:
    """Search for available rental units."""
    query = (
        select(Unit)
        .options(selectinload(Unit.property))
        .where(Unit.status == "available")
    )
    
    if beds is not None:
        query = query.where(Unit.beds == beds)
    if max_rent is not None:
        query = query.where(Unit.rent <= max_rent)
    if min_rent is not None:
        query = query.where(Unit.rent >= min_rent)
    if area is not None:
        # Join with property to filter by area
        query = query.join(Unit.property).where(
            Property.area.ilike(f"%{area}%")
        )
    if furnished is not None:
        query = query.where(Unit.furnished == furnished)
    
    query = query.order_by(Unit.rent.asc()).limit(5)
    
    result = await db.execute(query)
    units = result.scalars().all()
    
    if not units:
        return {
            "found": 0,
            "message": "No units found matching your criteria. Try adjusting your requirements.",
            "units": [],
        }
    
    units_data = []
    for unit in units:
        units_data.append({
            "id": str(unit.id),
            "title": unit.title,
            "beds": unit.beds,
            "baths": unit.baths,
            "rent": unit.rent,
            "sqft": unit.sqft,
            "furnished": unit.furnished,
            "area": unit.property.area if unit.property else "Unknown",
            "property_name": unit.property.name if unit.property else "Unknown",
            "amenities": unit.amenities[:3] if unit.amenities else [],  # Top 3 amenities
            "available_from": unit.available_from.isoformat() if unit.available_from else "Now",
        })
    
    return {
        "found": len(units_data),
        "message": f"Found {len(units_data)} matching units.",
        "units": units_data,
    }


async def get_unit_details(db: AsyncSession, unit_id: str) -> dict[str, Any]:
    """Get detailed information about a specific unit."""
    try:
        uuid_id = UUID(unit_id)
    except ValueError:
        return {"error": "Invalid unit ID format"}
    
    query = (
        select(Unit)
        .options(selectinload(Unit.property))
        .where(Unit.id == uuid_id)
    )
    
    result = await db.execute(query)
    unit = result.scalar_one_or_none()
    
    if not unit:
        return {"error": "Unit not found"}
    
    return {
        "id": str(unit.id),
        "title": unit.title,
        "description": unit.description,
        "beds": unit.beds,
        "baths": unit.baths,
        "sqft": unit.sqft,
        "rent": unit.rent,
        "deposit": unit.deposit,
        "furnished": unit.furnished,
        "amenities": unit.amenities or [],
        "available_from": unit.available_from.isoformat() if unit.available_from else "Now",
        "status": unit.status,
        "property": {
            "name": unit.property.name if unit.property else "Unknown",
            "address": unit.property.address if unit.property else "Unknown",
            "area": unit.property.area if unit.property else "Unknown",
            "policies": unit.property.policies if unit.property else {},
        },
    }


async def check_availability(
    db: AsyncSession,
    unit_id: str,
    date: Optional[str] = None,
) -> dict[str, Any]:
    """Check unit availability and viewing slots."""
    try:
        uuid_id = UUID(unit_id)
    except ValueError:
        return {"error": "Invalid unit ID format"}
    
    query = select(Unit).where(Unit.id == uuid_id)
    result = await db.execute(query)
    unit = result.scalar_one_or_none()
    
    if not unit:
        return {"error": "Unit not found"}
    
    if unit.status != "available":
        return {
            "available": False,
            "message": f"This unit is currently {unit.status}.",
        }
    
    # Generate available viewing slots for the next 7 days
    slots = []
    start_date = datetime.now().date()
    if date:
        try:
            start_date = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            pass
    
    for i in range(7):
        slot_date = start_date + timedelta(days=i)
        if slot_date.weekday() < 6:  # Monday to Saturday
            slots.append({
                "date": slot_date.isoformat(),
                "times": ["10:00", "11:00", "14:00", "15:00", "16:00"],
            })
        else:  # Sunday - limited hours
            slots.append({
                "date": slot_date.isoformat(),
                "times": ["11:00", "14:00"],
            })
    
    return {
        "available": True,
        "unit_id": str(unit.id),
        "unit_title": unit.title,
        "viewing_slots": slots[:3],  # Next 3 days with slots
        "message": "Unit is available for viewing.",
    }


async def create_booking(
    db: AsyncSession,
    unit_id: str,
    lead_name: str,
    lead_phone: str,
    scheduled_date: str,
    scheduled_time: str,
) -> dict[str, Any]:
    """Create a viewing booking."""
    try:
        uuid_id = UUID(unit_id)
    except ValueError:
        return {"error": "Invalid unit ID format"}
    
    # Validate unit exists and is available
    query = select(Unit).where(Unit.id == uuid_id)
    result = await db.execute(query)
    unit = result.scalar_one_or_none()
    
    if not unit:
        return {"error": "Unit not found"}
    
    if unit.status != "available":
        return {"error": f"Unit is currently {unit.status} and cannot be booked"}
    
    # Parse scheduled datetime
    try:
        scheduled_dt = datetime.strptime(
            f"{scheduled_date} {scheduled_time}",
            "%Y-%m-%d %H:%M"
        )
    except ValueError:
        return {"error": "Invalid date/time format. Use YYYY-MM-DD and HH:MM"}
    
    # Check for time conflicts - no double bookings at the same time
    conflict_query = select(Booking).where(
        and_(
            Booking.scheduled_at == scheduled_dt,
            Booking.status.in_(["scheduled", "confirmed"]),
        )
    )
    conflict_result = await db.execute(conflict_query)
    existing_booking = conflict_result.scalar_one_or_none()
    
    if existing_booking:
        # Suggest alternative times
        alt_times = []
        for hour_offset in [1, -1, 2, -2]:
            alt_time = scheduled_dt + timedelta(hours=hour_offset)
            if 10 <= alt_time.hour <= 17:  # Within working hours
                alt_check = select(Booking).where(
                    and_(
                        Booking.scheduled_at == alt_time,
                        Booking.status.in_(["scheduled", "confirmed"]),
                    )
                )
                alt_result = await db.execute(alt_check)
                if not alt_result.scalar_one_or_none():
                    alt_times.append(alt_time.strftime("%I:%M %p"))
        
        suggestion = ""
        if alt_times:
            suggestion = f" Available alternative times on the same day: {', '.join(alt_times[:2])}"
        
        return {
            "error": f"Sorry, {scheduled_dt.strftime('%I:%M %p')} on {scheduled_dt.strftime('%B %d')} is already booked.{suggestion}",
            "conflict": True,
        }
    
    # Find or create lead
    lead_query = select(Lead).where(Lead.phone == lead_phone)
    lead_result = await db.execute(lead_query)
    lead = lead_result.scalar_one_or_none()
    
    if not lead:
        lead = Lead(name=lead_name, phone=lead_phone)
        db.add(lead)
        await db.flush()
    else:
        # Update name if provided
        if lead_name and lead_name != lead.name:
            lead.name = lead_name
    
    # Create booking
    booking = Booking(
        unit_id=uuid_id,
        lead_id=lead.id,
        scheduled_at=scheduled_dt,
        status="scheduled",
    )
    db.add(booking)
    await db.commit()
    
    return {
        "success": True,
        "booking_id": str(booking.id),
        "unit_title": unit.title,
        "scheduled_at": scheduled_dt.strftime("%A, %B %d at %I:%M %p"),
        "lead_name": lead.name,
        "lead_phone": lead.phone,
        "message": f"Viewing booked for {unit.title} on {scheduled_dt.strftime('%A, %B %d at %I:%M %p')}.",
    }


async def cancel_booking(
    db: AsyncSession,
    booking_id: Optional[str] = None,
    phone: Optional[str] = None,
) -> dict[str, Any]:
    """Cancel a booking by ID or phone number."""
    if booking_id:
        try:
            uuid_id = UUID(booking_id)
            query = (
                select(Booking)
                .options(selectinload(Booking.unit), selectinload(Booking.lead))
                .where(Booking.id == uuid_id)
            )
        except ValueError:
            return {"error": "Invalid booking ID format"}
    elif phone:
        # Find most recent booking for this phone
        query = (
            select(Booking)
            .options(selectinload(Booking.unit), selectinload(Booking.lead))
            .join(Booking.lead)
            .where(Lead.phone == phone)
            .where(Booking.status == "scheduled")
            .order_by(Booking.scheduled_at.desc())
        )
    else:
        return {"error": "Please provide a booking ID or phone number"}
    
    result = await db.execute(query)
    booking = result.scalar_one_or_none()
    
    if not booking:
        return {"error": "No booking found"}
    
    if booking.status == "cancelled":
        return {"error": "This booking is already cancelled"}
    
    booking.status = "cancelled"
    await db.commit()
    
    return {
        "success": True,
        "booking_id": str(booking.id),
        "unit_title": booking.unit.title if booking.unit else "Unknown",
        "was_scheduled_for": booking.scheduled_at.strftime("%A, %B %d at %I:%M %p"),
        "message": "Your booking has been cancelled.",
    }


async def list_bookings(db: AsyncSession, phone: str) -> dict[str, Any]:
    """List all bookings for a lead by phone number."""
    query = (
        select(Booking)
        .options(selectinload(Booking.unit), selectinload(Booking.lead))
        .join(Booking.lead)
        .where(Lead.phone == phone)
        .order_by(Booking.scheduled_at.desc())
    )
    
    result = await db.execute(query)
    bookings = result.scalars().all()
    
    if not bookings:
        return {
            "found": 0,
            "message": "No bookings found for this phone number.",
            "bookings": [],
        }
    
    bookings_data = []
    for booking in bookings:
        bookings_data.append({
            "id": str(booking.id),
            "unit_title": booking.unit.title if booking.unit else "Unknown",
            "scheduled_at": booking.scheduled_at.strftime("%A, %B %d at %I:%M %p"),
            "status": booking.status,
        })
    
    return {
        "found": len(bookings_data),
        "message": f"Found {len(bookings_data)} booking(s).",
        "bookings": bookings_data,
    }
