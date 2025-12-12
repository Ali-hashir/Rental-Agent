"""Database audit script."""
import asyncio
from sqlalchemy import text
from app.db.session import AsyncSessionLocal


async def audit_db():
    async with AsyncSessionLocal() as db:
        # Check all tables
        tables = await db.execute(text('''
            SELECT table_name FROM information_schema.tables 
            WHERE table_schema = 'public' ORDER BY table_name
        '''))
        print('=== TABLES ===')
        table_list = tables.fetchall()
        for row in table_list:
            print(f'  {row[0]}')
        await db.rollback()  # Reset transaction
        
        # Count records in each table
        print('\n=== RECORD COUNTS ===')
        for table in [t[0] for t in table_list]:
            try:
                result = await db.execute(text(f'SELECT COUNT(*) FROM "{table}"'))
                count = result.scalar()
                print(f'  {table}: {count} records')
                await db.rollback()
            except Exception as e:
                print(f'  {table}: ERROR - {e}')
                await db.rollback()
        
        # Check for duplicate bookings (same time)
        print('\n=== DUPLICATE BOOKING TIMES ===')
        try:
            dupes = await db.execute(text('''
                SELECT scheduled_at, COUNT(*) as cnt 
                FROM bookings 
                WHERE status IN ('scheduled', 'confirmed')
                GROUP BY scheduled_at 
                HAVING COUNT(*) > 1
            '''))
            dupe_list = dupes.fetchall()
            if dupe_list:
                for row in dupe_list:
                    print(f'  {row[0]} has {row[1]} bookings!')
            else:
                print('  No duplicates found')
        except Exception as e:
            print(f'  ERROR: {e}')
        await db.rollback()
        
        # List all bookings
        print('\n=== ALL BOOKINGS ===')
        try:
            bookings = await db.execute(text('''
                SELECT b.id, b.scheduled_at, b.status, l.name, l.phone, u.title
                FROM bookings b
                LEFT JOIN leads l ON b.lead_id = l.id
                LEFT JOIN units u ON b.unit_id = u.id
                ORDER BY b.scheduled_at
            '''))
            booking_list = bookings.fetchall()
            for row in booking_list:
                name = row[3] if row[3] else "No Name"
                phone = row[4] if row[4] else "No Phone"
                unit = row[5] if row[5] else "No Unit"
                print(f'  {row[1]} | {row[2]:12} | {name:20} | {phone:15} | {unit}')
            if not booking_list:
                print('  No bookings found')
        except Exception as e:
            print(f'  ERROR: {e}')
        await db.rollback()
        
        # Check leads
        print('\n=== LEADS ===')
        try:
            leads = await db.execute(text('''
                SELECT id, name, phone, email FROM leads ORDER BY created_at DESC
            '''))
            lead_list = leads.fetchall()
            for row in lead_list:
                name = row[1] if row[1] else "NULL"
                phone = row[2] if row[2] else "NULL"
                email = row[3] if row[3] else "NULL"
                print(f'  {str(row[0])[:8]}... | {name:20} | {phone:15} | {email}')
            if not lead_list:
                print('  No leads found')
        except Exception as e:
            print(f'  ERROR: {e}')
        await db.rollback()
        
        # Required tables vs actual
        print('\n=== TABLE ANALYSIS ===')
        required_tables = {'properties', 'units', 'leads', 'bookings', 'call_logs'}
        actual_tables = {t[0] for t in table_list}
        extra_tables = actual_tables - required_tables
        missing_tables = required_tables - actual_tables
        
        print(f'  Required tables: {sorted(required_tables)}')
        print(f'  Actual tables: {sorted(actual_tables)}')
        if extra_tables:
            print(f'  EXTRA TABLES TO REMOVE: {sorted(extra_tables)}')
        if missing_tables:
            print(f'  MISSING TABLES: {sorted(missing_tables)}')


if __name__ == "__main__":
    asyncio.run(audit_db())
