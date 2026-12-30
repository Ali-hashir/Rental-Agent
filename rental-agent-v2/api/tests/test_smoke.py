"""Exercise the local HTTP entry points and booking tool without a live database."""

from datetime import datetime
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models import Booking, Unit
from app.services.agent.tools import execute_tool


def test_browser_entry_and_health():
    with TestClient(app) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert "text/html" in page.headers["content-type"]
        assert "/api/v1/voice" in page.text
        assert client.get("/api/v1/health").json()["status"] == "ok"


@pytest.mark.asyncio
async def test_conflict_suggests_a_free_time_without_writing():
    """Only SQL reads are faked. The app chooses which slots to try."""
    unit = Unit(id=UUID(int=1), title="Sample unit", status="available")
    requested = datetime(2030, 1, 2, 14)
    occupied = Booking(scheduled_at=requested, status="confirmed")
    db = AsyncMock(spec=AsyncSession)

    def read(query):
        entity = query.column_descriptions[0]["entity"]
        params = list(query.compile().params.values())
        result = Mock()
        if entity is Unit:
            assert unit.id in params
            row = unit
        else:
            assert entity is Booking
            assert ["scheduled", "confirmed"] in params
            row = occupied if requested in params else None
        result.scalar_one_or_none.return_value = row
        return result

    db.execute.side_effect = read
    result = await execute_tool(
        "create_booking",
        {
            "unit_id": str(unit.id),
            "lead_name": "Sample",
            "lead_phone": "synthetic",
            "scheduled_date": "2030-01-02",
            "scheduled_time": "14:00",
        },
        db,
    )

    assert result["conflict"] is True
    assert requested.replace(hour=15).strftime("%I:%M %p") in result["error"]
    db.add.assert_not_called()
    db.flush.assert_not_awaited()
    db.commit.assert_not_awaited()
