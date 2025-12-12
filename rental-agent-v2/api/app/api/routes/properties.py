"""Property and unit REST endpoints."""

from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_db
from app.db.seed import run_seed, seed_if_empty
from app.models import Property, Unit

router = APIRouter()


# Pydantic schemas
class PropertyResponse(BaseModel):
    id: UUID
    name: str
    address: str
    city: str
    area: Optional[str]
    
    class Config:
        from_attributes = True


class UnitResponse(BaseModel):
    id: UUID
    property_id: UUID
    title: str
    description: Optional[str]
    beds: int
    baths: int
    sqft: Optional[int]
    rent: int
    deposit: Optional[int]
    furnished: bool
    amenities: List[str]
    available_from: Optional[str]
    status: str
    property_name: Optional[str] = None
    property_area: Optional[str] = None
    
    class Config:
        from_attributes = True


class UnitListResponse(BaseModel):
    total: int
    units: List[UnitResponse]


@router.get("", response_model=List[PropertyResponse])
async def list_properties(
    db: AsyncSession = Depends(get_db),
):
    """List all properties."""
    result = await db.execute(select(Property).order_by(Property.name))
    properties = result.scalars().all()
    return properties


@router.get("/{property_id}", response_model=PropertyResponse)
async def get_property(
    property_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get a specific property."""
    result = await db.execute(
        select(Property).where(Property.id == property_id)
    )
    property_obj = result.scalar_one_or_none()
    
    if not property_obj:
        raise HTTPException(status_code=404, detail="Property not found")
        
    return property_obj


@router.get("/{property_id}/units", response_model=List[UnitResponse])
async def list_property_units(
    property_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """List all units for a property."""
    result = await db.execute(
        select(Unit)
        .options(selectinload(Unit.property))
        .where(Unit.property_id == property_id)
        .order_by(Unit.rent)
    )
    units = result.scalars().all()
    
    return [
        UnitResponse(
            id=unit.id,
            property_id=unit.property_id,
            title=unit.title,
            description=unit.description,
            beds=unit.beds,
            baths=unit.baths,
            sqft=unit.sqft,
            rent=unit.rent,
            deposit=unit.deposit,
            furnished=unit.furnished,
            amenities=unit.amenities or [],
            available_from=unit.available_from.isoformat() if unit.available_from else None,
            status=unit.status,
            property_name=unit.property.name if unit.property else None,
            property_area=unit.property.area if unit.property else None,
        )
        for unit in units
    ]


@router.get("/units/search", response_model=UnitListResponse)
async def search_units(
    beds: Optional[int] = Query(None, description="Number of bedrooms"),
    min_rent: Optional[int] = Query(None, description="Minimum rent in PKR"),
    max_rent: Optional[int] = Query(None, description="Maximum rent in PKR"),
    area: Optional[str] = Query(None, description="Area name"),
    furnished: Optional[bool] = Query(None, description="Furnished only"),
    status: str = Query("available", description="Unit status"),
    db: AsyncSession = Depends(get_db),
):
    """Search for units with filters."""
    query = (
        select(Unit)
        .options(selectinload(Unit.property))
        .where(Unit.status == status)
    )
    
    if beds is not None:
        query = query.where(Unit.beds == beds)
    if min_rent is not None:
        query = query.where(Unit.rent >= min_rent)
    if max_rent is not None:
        query = query.where(Unit.rent <= max_rent)
    if area is not None:
        query = query.join(Unit.property).where(Property.area.ilike(f"%{area}%"))
    if furnished is not None:
        query = query.where(Unit.furnished == furnished)
        
    query = query.order_by(Unit.rent).limit(20)
    
    result = await db.execute(query)
    units = result.scalars().all()
    
    unit_responses = [
        UnitResponse(
            id=unit.id,
            property_id=unit.property_id,
            title=unit.title,
            description=unit.description,
            beds=unit.beds,
            baths=unit.baths,
            sqft=unit.sqft,
            rent=unit.rent,
            deposit=unit.deposit,
            furnished=unit.furnished,
            amenities=unit.amenities or [],
            available_from=unit.available_from.isoformat() if unit.available_from else None,
            status=unit.status,
            property_name=unit.property.name if unit.property else None,
            property_area=unit.property.area if unit.property else None,
        )
        for unit in units
    ]
    
    return UnitListResponse(total=len(unit_responses), units=unit_responses)


@router.post("/seed")
async def seed_database(
    force: bool = Query(False, description="Force reseed even if data exists"),
):
    """Seed the database with sample data."""
    try:
        if force:
            await run_seed()
            return {"status": "success", "message": "Database reseeded"}
        else:
            await seed_if_empty()
            return {"status": "success", "message": "Database seeded if empty"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
