"""Seed database with sample rental properties for Karachi."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import AsyncSessionLocal
from app.models import Property, Unit


# Sample data for Karachi rental properties
PROPERTIES_DATA = [
    {
        "name": "Park Vista Residences",
        "address": "Plot 92, Block 5, Clifton",
        "city": "Karachi",
        "area": "Clifton",
        "policies": {
            "pets_allowed": False,
            "smoking": False,
            "min_lease_months": 12,
            "utilities_included": ["water", "trash"],
        },
        "units": [
            {
                "title": "2BR Sea View Apartment",
                "description": "Stunning 2-bedroom apartment with panoramic sea views, modern kitchen, and spacious balcony.",
                "beds": 2,
                "baths": 2,
                "sqft": 1200,
                "rent": 120000,
                "deposit": 240000,
                "furnished": False,
                "amenities": ["Sea View", "Parking", "Generator", "Gym", "Security"],
                "available_from": date.today() + timedelta(days=7),
            },
            {
                "title": "3BR Corner Penthouse",
                "description": "Luxurious penthouse with wrap-around terrace, smart home features, and dedicated elevator access.",
                "beds": 3,
                "baths": 3,
                "sqft": 2200,
                "rent": 250000,
                "deposit": 500000,
                "furnished": True,
                "amenities": ["Terrace", "Smart Home", "Private Elevator", "Parking", "Concierge"],
                "available_from": date.today() + timedelta(days=14),
            },
        ],
    },
    {
        "name": "Ocean Breeze Tower",
        "address": "18 Do Talwar, Phase 5, DHA",
        "city": "Karachi",
        "area": "DHA",
        "policies": {
            "pets_allowed": True,
            "smoking": False,
            "min_lease_months": 6,
            "utilities_included": ["water"],
        },
        "units": [
            {
                "title": "1BR Modern Loft",
                "description": "Contemporary 1-bedroom loft with high ceilings, open floor plan, and designer finishes.",
                "beds": 1,
                "baths": 1,
                "sqft": 850,
                "rent": 75000,
                "deposit": 150000,
                "furnished": True,
                "amenities": ["Rooftop Access", "Parking", "Gym", "Pool"],
                "available_from": date.today(),
            },
            {
                "title": "2BR Garden Apartment",
                "description": "Ground floor apartment with private garden, perfect for families or pet owners.",
                "beds": 2,
                "baths": 2,
                "sqft": 1100,
                "rent": 95000,
                "deposit": 190000,
                "furnished": False,
                "amenities": ["Private Garden", "Parking", "Generator", "Security"],
                "available_from": date.today() + timedelta(days=3),
            },
            {
                "title": "Studio City View",
                "description": "Cozy studio with city views, built-in closets, and modern amenities.",
                "beds": 0,
                "baths": 1,
                "sqft": 550,
                "rent": 45000,
                "deposit": 90000,
                "furnished": True,
                "amenities": ["City View", "Parking", "Laundry"],
                "available_from": date.today(),
            },
        ],
    },
    {
        "name": "Gulshan Heights",
        "address": "Block 13-D/1, Gulshan-e-Iqbal",
        "city": "Karachi",
        "area": "Gulshan",
        "policies": {
            "pets_allowed": False,
            "smoking": False,
            "min_lease_months": 12,
            "utilities_included": ["water", "trash"],
        },
        "units": [
            {
                "title": "3BR Family Apartment",
                "description": "Spacious 3-bedroom apartment near schools and parks, ideal for families.",
                "beds": 3,
                "baths": 2,
                "sqft": 1500,
                "rent": 85000,
                "deposit": 170000,
                "furnished": False,
                "amenities": ["Near Park", "Parking", "Generator", "Security", "Playground"],
                "available_from": date.today() + timedelta(days=5),
            },
            {
                "title": "2BR Budget Friendly",
                "description": "Well-maintained 2-bedroom apartment in a family-friendly neighborhood.",
                "beds": 2,
                "baths": 1,
                "sqft": 900,
                "rent": 55000,
                "deposit": 110000,
                "furnished": False,
                "amenities": ["Parking", "Generator", "Security"],
                "available_from": date.today(),
            },
        ],
    },
    {
        "name": "Bahria Luxury Villas",
        "address": "Precinct 10-A, Bahria Town",
        "city": "Karachi",
        "area": "Bahria Town",
        "policies": {
            "pets_allowed": True,
            "smoking": False,
            "min_lease_months": 12,
            "utilities_included": [],
        },
        "units": [
            {
                "title": "4BR Villa with Pool",
                "description": "Stunning 4-bedroom villa with private pool, garden, and servant quarters.",
                "beds": 4,
                "baths": 4,
                "sqft": 3500,
                "rent": 200000,
                "deposit": 400000,
                "furnished": False,
                "amenities": ["Private Pool", "Garden", "Servant Quarter", "Parking", "Security"],
                "available_from": date.today() + timedelta(days=21),
            },
            {
                "title": "3BR Modern Villa",
                "description": "Contemporary 3-bedroom villa with modern design and community amenities.",
                "beds": 3,
                "baths": 3,
                "sqft": 2500,
                "rent": 150000,
                "deposit": 300000,
                "furnished": True,
                "amenities": ["Garden", "Parking", "Community Pool", "Gym", "Security"],
                "available_from": date.today() + timedelta(days=10),
            },
        ],
    },
    {
        "name": "Clifton Executive Suites",
        "address": "Block 9, Clifton",
        "city": "Karachi",
        "area": "Clifton",
        "policies": {
            "pets_allowed": False,
            "smoking": False,
            "min_lease_months": 6,
            "utilities_included": ["water", "internet"],
        },
        "units": [
            {
                "title": "1BR Executive Suite",
                "description": "Fully serviced 1-bedroom suite ideal for professionals, includes housekeeping.",
                "beds": 1,
                "baths": 1,
                "sqft": 700,
                "rent": 90000,
                "deposit": 180000,
                "furnished": True,
                "amenities": ["Housekeeping", "WiFi", "Gym", "Business Center", "Concierge"],
                "available_from": date.today(),
            },
            {
                "title": "2BR Premium Suite",
                "description": "Elegant 2-bedroom suite with premium finishes and hotel-style services.",
                "beds": 2,
                "baths": 2,
                "sqft": 1100,
                "rent": 140000,
                "deposit": 280000,
                "furnished": True,
                "amenities": ["Housekeeping", "WiFi", "Gym", "Pool", "Restaurant", "Valet"],
                "available_from": date.today() + timedelta(days=2),
            },
        ],
    },
]


async def clear_existing_data(session: AsyncSession) -> None:
    """Clear existing data from all tables."""
    await session.execute(text("TRUNCATE TABLE call_logs, bookings, leads, units, properties CASCADE"))
    await session.commit()


async def seed_properties(session: AsyncSession) -> None:
    """Seed the database with sample properties and units."""
    for prop_data in PROPERTIES_DATA:
        units_data = prop_data.get("units", [])
        
        # Create property
        property_obj = Property(
            id=uuid4(),
            name=prop_data["name"],
            address=prop_data["address"],
            city=prop_data["city"],
            area=prop_data["area"],
            policies=prop_data["policies"],
        )
        session.add(property_obj)
        
        # Create units for this property
        for unit_data in units_data:
            unit_obj = Unit(
                id=uuid4(),
                property_id=property_obj.id,
                title=unit_data["title"],
                description=unit_data["description"],
                beds=unit_data["beds"],
                baths=unit_data["baths"],
                sqft=unit_data["sqft"],
                rent=unit_data["rent"],
                deposit=unit_data["deposit"],
                furnished=unit_data["furnished"],
                amenities=unit_data["amenities"],
                images=[],
                available_from=unit_data["available_from"],
                status="available",
            )
            session.add(unit_obj)
    
    await session.commit()


async def run_seed() -> None:
    """Run the database seeding process."""
    async with AsyncSessionLocal() as session:
        print("Clearing existing data...")
        await clear_existing_data(session)
        
        print("Seeding properties and units...")
        await seed_properties(session)
        
        print("✓ Database seeded successfully!")
        print(f"  - {len(PROPERTIES_DATA)} properties")
        print(f"  - {sum(len(p.get('units', [])) for p in PROPERTIES_DATA)} units")


async def seed_if_empty() -> None:
    """Seed the database only if it's empty."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(text("SELECT COUNT(*) FROM properties"))
        count = result.scalar()
        
        if count == 0:
            print("Database is empty, seeding...")
            await seed_properties(session)
            print("✓ Database seeded successfully!")
        else:
            print(f"Database already has {count} properties, skipping seed.")


if __name__ == "__main__":
    asyncio.run(run_seed())
