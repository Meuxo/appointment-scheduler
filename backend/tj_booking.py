"""Appointment booking and cancellation for the SE 480 Team 3 scheduler.

Uses the business_hours and appointments tables created by Nimo's database.py.
The user is identified by TJ's signed-in session cookie, not by a submitted user_id.
Times use the same local ISO-8601 format as Nimo's /api/available-slots route:
YYYY-MM-DDTHH:MM. This follows the current team prototype's local-time design.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import get_db
from tj_auth import get_current_user

router = APIRouter(prefix="/api")
APPOINTMENT_MINUTES = 30
MAX_BOOKING_DAYS = 90


class BookingBody(BaseModel):
    start_at: str


def _read_local_slot(value: str) -> datetime:
    """Parse exactly the date/time format provided by Nimo's available-slots API."""
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        raise HTTPException(400, "Invalid appointment date or time")
    if parsed.tzinfo is not None or parsed.second != 0 or parsed.microsecond != 0:
        raise HTTPException(400, "Use a local time like 2026-12-01T09:00")
    return parsed


def _validate_business_slot(conn, start: datetime) -> None:
    """Use Nimo's saved business hours and its 30-minute slot boundaries."""
    hours = conn.execute(
        """SELECT open_time, close_time, is_closed
           FROM business_hours WHERE day_of_week = ?""",
        (start.weekday(),),
    ).fetchone()
    if not hours or hours["is_closed"] or not hours["open_time"] or not hours["close_time"]:
        raise HTTPException(400, "The business is closed at this time")

    opening = datetime.combine(start.date(), datetime.strptime(hours["open_time"], "%H:%M").time())
    closing = datetime.combine(start.date(), datetime.strptime(hours["close_time"], "%H:%M").time())
    end = start + timedelta(minutes=APPOINTMENT_MINUTES)
    offset_seconds = (start - opening).total_seconds()
    if (start < opening or end > closing or
            offset_seconds % (APPOINTMENT_MINUTES * 60) != 0):
        raise HTTPException(400, "This time is not one of the available business slots")


@router.post("/appointments", status_code=201)
def book_appointment(body: BookingBody, request: Request):
    """Create an appointment, preventing double bookings even with concurrent requests."""
    user = get_current_user(request)
    start = _read_local_slot(body.start_at)
    now = datetime.now()
    if start <= now or start > now + timedelta(days=MAX_BOOKING_DAYS):
        raise HTTPException(400, "Choose a future appointment within the next 90 days")

    end = start + timedelta(minutes=APPOINTMENT_MINUTES)
    start_text = start.isoformat(timespec="minutes")
    end_text = end.isoformat(timespec="minutes")

    conn = get_db()
    try:
        # SQLite allows only one writer to reserve/check a slot at a time.
        conn.execute("BEGIN IMMEDIATE")
        _validate_business_slot(conn, start)
        conflict = conn.execute(
            """SELECT id FROM appointments
               WHERE status = 'confirmed' AND start_at < ? AND end_at > ?
               LIMIT 1""",
            (end_text, start_text),
        ).fetchone()
        if conflict:
            raise HTTPException(409, "That appointment time is already booked")
        cursor = conn.execute(
            """INSERT INTO appointments (user_id, start_at, end_at, status)
               VALUES (?, ?, ?, 'confirmed')""",
            (user["id"], start_text, end_text),
        )
        conn.commit()
        return {
            "id": cursor.lastrowid,
            "start_at": start_text,
            "end_at": end_text,
            "status": "confirmed",
            "message": "Appointment confirmed",
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@router.delete("/appointments/{appointment_id}")
def cancel_appointment(appointment_id: int, request: Request):
    """Users can cancel their own confirmed appointments, not someone else's."""
    user = get_current_user(request)
    conn = get_db()
    try:
        result = conn.execute(
            """UPDATE appointments SET status = 'cancelled'
               WHERE id = ? AND user_id = ? AND status = 'confirmed'""",
            (appointment_id, user["id"]),
        )
        conn.commit()
        if result.rowcount == 0:
            raise HTTPException(404, "Appointment not found for this account")
        return {"message": "Appointment cancelled"}
    finally:
        conn.close()
