"""Initial migration - create all tables

Revision ID: 001_initial
Revises: 
Create Date: 2025-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '001_initial'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create properties table
    op.create_table(
        'properties',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('address', sa.Text(), nullable=False),
        sa.Column('city', sa.String(length=100), nullable=True, server_default='Karachi'),
        sa.Column('area', sa.String(length=100), nullable=True),
        sa.Column('policies', postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Create units table
    op.create_table(
        'units',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('property_id', sa.UUID(), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('beds', sa.SmallInteger(), nullable=False),
        sa.Column('baths', sa.SmallInteger(), nullable=False),
        sa.Column('sqft', sa.Integer(), nullable=True),
        sa.Column('rent', sa.Integer(), nullable=False),
        sa.Column('deposit', sa.Integer(), nullable=True),
        sa.Column('furnished', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('amenities', postgresql.ARRAY(sa.String()), nullable=True, server_default='{}'),
        sa.Column('images', postgresql.ARRAY(sa.String()), nullable=True, server_default='{}'),
        sa.Column('available_from', sa.Date(), nullable=True),
        sa.Column('status', sa.String(length=50), nullable=False, server_default='available'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_units_property', 'units', ['property_id'])
    op.create_index('idx_units_beds_rent', 'units', ['beds', 'rent'])
    op.create_index('idx_units_status', 'units', ['status'])
    
    # Create leads table
    op.create_table(
        'leads',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('name', sa.String(length=255), nullable=True),
        sa.Column('phone', sa.String(length=50), nullable=True),
        sa.Column('email', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('phone')
    )
    op.create_index('idx_leads_phone', 'leads', ['phone'])
    
    # Create bookings table
    op.create_table(
        'bookings',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('unit_id', sa.UUID(), nullable=False),
        sa.Column('lead_id', sa.UUID(), nullable=False),
        sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False, server_default='scheduled'),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['unit_id'], ['units.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_bookings_lead', 'bookings', ['lead_id'])
    op.create_index('idx_bookings_scheduled', 'bookings', ['scheduled_at'])
    op.create_index('idx_bookings_status', 'bookings', ['status'])
    
    # Create call_logs table
    op.create_table(
        'call_logs',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('session_id', sa.String(length=64), nullable=False),
        sa.Column('lead_id', sa.UUID(), nullable=True),
        sa.Column('transcript', postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default='[]'),
        sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_call_logs_session', 'call_logs', ['session_id'])


def downgrade() -> None:
    op.drop_table('call_logs')
    op.drop_table('bookings')
    op.drop_table('leads')
    op.drop_table('units')
    op.drop_table('properties')
