"""Database cleanup and fix script."""
import asyncio
from sqlalchemy import text
from app.db.session import AsyncSessionLocal


async def cleanup_db():
    async with AsyncSessionLocal() as db:
        print("=" * 60)
        print("DATABASE CLEANUP SCRIPT")
        print("=" * 60)
        
        # 1. Drop extra tables
        extra_tables = ['appointments', 'availability', 'calls', 'conversations', 'messages', 'tickets', 'users']
        print("\n1. DROPPING EXTRA TABLES")
        for table in extra_tables:
            try:
                await db.execute(text(f'DROP TABLE IF EXISTS "{table}" CASCADE'))
                print(f'   ✓ Dropped: {table}')
            except Exception as e:
                print(f'   ✗ Error dropping {table}: {e}')
        await db.commit()
        
        # 2. Delete bad/test leads and their bookings
        print("\n2. CLEANING BAD LEADS")
        bad_phones = ["not provided", "Your Phone Number", "+1 2345"]
        for phone in bad_phones:
            try:
                # First delete bookings for these leads
                result = await db.execute(text('''
                    DELETE FROM bookings 
                    WHERE lead_id IN (SELECT id FROM leads WHERE phone = :phone)
                '''), {"phone": phone})
                booking_count = result.rowcount
                
                # Then delete the leads
                result = await db.execute(text('''
                    DELETE FROM leads WHERE phone = :phone
                '''), {"phone": phone})
                lead_count = result.rowcount
                
                if lead_count > 0 or booking_count > 0:
                    print(f'   ✓ Removed lead "{phone}": {lead_count} leads, {booking_count} bookings')
            except Exception as e:
                print(f'   ✗ Error: {e}')
                await db.rollback()
        await db.commit()
        
        # 3. Delete duplicate bookings (keep only the first one for each time slot)
        print("\n3. REMOVING DUPLICATE BOOKINGS")
        try:
            # Find and delete duplicates, keeping the oldest one
            result = await db.execute(text('''
                DELETE FROM bookings 
                WHERE id NOT IN (
                    SELECT MIN(id) 
                    FROM bookings 
                    GROUP BY scheduled_at
                )
            '''))
            print(f'   ✓ Removed {result.rowcount} duplicate bookings')
        except Exception as e:
            print(f'   ✗ Error: {e}')
            await db.rollback()
        await db.commit()
        
        # 4. Delete past bookings (before today)
        print("\n4. REMOVING PAST BOOKINGS")
        try:
            result = await db.execute(text('''
                DELETE FROM bookings 
                WHERE scheduled_at < NOW() - INTERVAL '1 day'
            '''))
            print(f'   ✓ Removed {result.rowcount} past bookings')
        except Exception as e:
            print(f'   ✗ Error: {e}')
            await db.rollback()
        await db.commit()
        
        # 5. Delete orphaned leads (leads with no bookings)
        print("\n5. REMOVING ORPHANED LEADS")
        try:
            result = await db.execute(text('''
                DELETE FROM leads 
                WHERE id NOT IN (SELECT DISTINCT lead_id FROM bookings)
            '''))
            print(f'   ✓ Removed {result.rowcount} orphaned leads')
        except Exception as e:
            print(f'   ✗ Error: {e}')
            await db.rollback()
        await db.commit()
        
        # 6. Add unique constraint for scheduled_at on bookings (prevent future duplicates)
        print("\n6. ADDING UNIQUE CONSTRAINT FOR BOOKING TIMES")
        try:
            # First check if constraint exists
            check = await db.execute(text('''
                SELECT constraint_name FROM information_schema.table_constraints 
                WHERE table_name = 'bookings' AND constraint_name = 'uq_booking_time_slot'
            '''))
            if check.fetchone():
                print('   - Constraint already exists')
            else:
                await db.execute(text('''
                    ALTER TABLE bookings 
                    ADD CONSTRAINT uq_booking_time_slot UNIQUE (scheduled_at)
                '''))
                print('   ✓ Added unique constraint on scheduled_at')
        except Exception as e:
            print(f'   ✗ Error: {e}')
            await db.rollback()
        await db.commit()
        
        # 7. Final summary
        print("\n" + "=" * 60)
        print("FINAL DATABASE STATE")
        print("=" * 60)
        
        # Show tables
        tables = await db.execute(text('''
            SELECT table_name FROM information_schema.tables 
            WHERE table_schema = 'public' ORDER BY table_name
        '''))
        print("\nTables:")
        for row in tables:
            print(f'  - {row[0]}')
        await db.rollback()
        
        # Show counts
        print("\nRecord counts:")
        for table in ['properties', 'units', 'leads', 'bookings', 'call_logs']:
            try:
                result = await db.execute(text(f'SELECT COUNT(*) FROM {table}'))
                count = result.scalar()
                print(f'  - {table}: {count}')
                await db.rollback()
            except Exception as e:
                print(f'  - {table}: ERROR')
                await db.rollback()
        
        # Show remaining bookings
        print("\nRemaining bookings:")
        bookings = await db.execute(text('''
            SELECT b.scheduled_at, b.status, l.name, l.phone, u.title
            FROM bookings b
            LEFT JOIN leads l ON b.lead_id = l.id
            LEFT JOIN units u ON b.unit_id = u.id
            ORDER BY b.scheduled_at
        '''))
        booking_list = bookings.fetchall()
        if booking_list:
            for row in booking_list:
                print(f'  - {row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4]}')
        else:
            print('  (none)')
        
        print("\n✓ Cleanup complete!")


if __name__ == "__main__":
    asyncio.run(cleanup_db())
