"""Add updated_at column to bookings table."""

import asyncio
from sqlalchemy import text
from app.db import engine

async def add_updated_at():
    """Add updated_at column to bookings table if it doesn't exist."""
    async with engine.begin() as conn:
        # Check if column exists
        result = await conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'bookings' AND column_name = 'updated_at'
        """))
        exists = result.fetchone()
        
        if not exists:
            print("Adding updated_at column to bookings table...")
            await conn.execute(text("""
                ALTER TABLE bookings 
                ADD COLUMN updated_at TIMESTAMP WITH TIME ZONE 
                DEFAULT NOW()
            """))
            print("✓ Column added")
            
            # Also set a trigger for auto-update
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION update_updated_at_column()
                RETURNS TRIGGER AS $$
                BEGIN
                    NEW.updated_at = NOW();
                    RETURN NEW;
                END;
                $$ language 'plpgsql';
            """))
            
            await conn.execute(text("""
                DROP TRIGGER IF EXISTS update_bookings_updated_at ON bookings
            """))
            
            await conn.execute(text("""
                CREATE TRIGGER update_bookings_updated_at
                BEFORE UPDATE ON bookings
                FOR EACH ROW
                EXECUTE FUNCTION update_updated_at_column()
            """))
            print("✓ Auto-update trigger added")
        else:
            print("updated_at column already exists")
        
        await conn.commit()
    
    print("Done!")

if __name__ == "__main__":
    asyncio.run(add_updated_at())
