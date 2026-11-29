
import hashlib
import re
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from database import get_db, init_db

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

app = FastAPI(title="Appointment Scheduling System")
init_db()


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


class AccountBody(BaseModel):
    email: str
    password: str


class BusinessHoursBody(BaseModel):
    user_id: int
    day_of_week: int = Field(ge=0, le=6)
    open_time: str | None = None
    close_time: str | None = None
    is_closed: bool = False


@app.post("/api/register")
def register(body: AccountBody):
    email = body.email.strip().lower()

    if not EMAIL_PATTERN.match(email):
        raise HTTPException(400, "Please enter a valid email")

    conn = get_db()

    try:
        conn.execute(
            "INSERT INTO users (email, password_hash) VALUES (?, ?)",
            (email, hash_password(body.password)),
        )
        conn.commit()

    except sqlite3.IntegrityError:
        raise HTTPException(400, "That email already has an account")

    finally:
        conn.close()

    return {"message": "Account created"}


@app.post("/api/login")
def login(body: AccountBody):
    conn = get_db()

    try:
        user = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (body.email.strip().lower(),)
        ).fetchone()

    finally:
        conn.close()

    if not user or user["password_hash"] != hash_password(body.password):
        raise HTTPException(401, "Wrong email or password")

    return {
        "id": user["id"],
        "email": user["email"],
        "role": user["role"]
    }


@app.get("/api/business-hours")
def get_business_hours():
    conn = get_db()

    try:
        rows = conn.execute(
            """
            SELECT day_of_week, open_time, close_time, is_closed
            FROM business_hours
            ORDER BY day_of_week
            """
        ).fetchall()

        day_names = [
            "Monday", "Tuesday", "Wednesday", "Thursday",
            "Friday", "Saturday", "Sunday"
        ]

        return [
            {
                "day": day_names[row["day_of_week"]],
                "open_time": row["open_time"],
                "close_time": row["close_time"],
                "is_closed": bool(row["is_closed"])
            }
            for row in rows
        ]

    finally:
        conn.close()


@app.put("/api/business-hours")
def update_business_hours(body: BusinessHoursBody):
    conn = get_db()

    try:
        # Check whether the user is an owner
        user = conn.execute(
            "SELECT role FROM users WHERE id = ?",
            (body.user_id,)
        ).fetchone()

        if not user or user["role"] != "owner":
            raise HTTPException(
                status_code=403,
                detail="Only the owner can update business hours"
            )

        # Validate the opening and closing times
        if not body.is_closed:
            try:
                opening = datetime.strptime(body.open_time, "%H:%M")
                closing = datetime.strptime(body.close_time, "%H:%M")
            except (ValueError, TypeError):
                raise HTTPException(
                    status_code=400,
                    detail="Times must use HH:MM format"
                )

            if closing <= opening:
                raise HTTPException(
                    status_code=400,
                    detail="Closing time must be after opening time"
                )

        # Update the selected day
        result = conn.execute(
            """
            UPDATE business_hours
            SET open_time = ?, close_time = ?, is_closed = ?
            WHERE day_of_week = ?
            """,
            (
                None if body.is_closed else body.open_time,
                None if body.is_closed else body.close_time,
                int(body.is_closed),
                body.day_of_week
            )
        )

        if result.rowcount == 0:
            raise HTTPException(404, "Business hours for this day were not found")

        conn.commit()

        return {"message": "Business hours updated successfully"}

    finally:
        conn.close()


@app.get("/api/available-slots")
def get_available_slots(selected_date: date):
    conn = get_db()

    try:
        day_number = selected_date.weekday()

        hours = conn.execute(
            """
            SELECT open_time, close_time, is_closed
            FROM business_hours
            WHERE day_of_week = ?
            """,
            (day_number,)
        ).fetchone()

        if not hours or hours["is_closed"]:
            return {"date": selected_date.isoformat(), "slots": []}

        opening = datetime.combine(
            selected_date,
            datetime.strptime(hours["open_time"], "%H:%M").time()
        )

        closing = datetime.combine(
            selected_date,
            datetime.strptime(hours["close_time"], "%H:%M").time()
        )

        day_start = datetime.combine(selected_date, datetime.min.time())
        day_end = day_start + timedelta(days=1)

        appointments = conn.execute(
            """
            SELECT start_at, end_at
            FROM appointments
            WHERE status = 'confirmed'
              AND start_at < ?
              AND end_at > ?
            """,
            (day_end.isoformat(), day_start.isoformat())
        ).fetchall()

        slots = []
        current = opening
        now = datetime.now()

        while current + timedelta(minutes=30) <= closing:
            slot_end = current + timedelta(minutes=30)

            if current > now:
                is_booked = any(
                    datetime.fromisoformat(appointment["start_at"]) < slot_end
                    and datetime.fromisoformat(appointment["end_at"]) > current
                    for appointment in appointments
                )

                if not is_booked:
                    slots.append({
                        "start_at": current.isoformat(timespec="minutes"),
                        "end_at": slot_end.isoformat(timespec="minutes"),
                        "display": current.strftime("%I:%M %p").lstrip("0")
                    })

            current = slot_end

        return {
            "date": selected_date.isoformat(),
            "slots": slots
        }

    finally:
        conn.close()


@app.get("/api/appointments/upcoming")
def get_upcoming_appointments(user_id: int):
    conn = get_db()

    try:
        now = datetime.now().isoformat(timespec="minutes")

        appointments = conn.execute(
            """
            SELECT id, start_at, end_at, status
            FROM appointments
            WHERE user_id = ?
              AND status = 'confirmed'
              AND start_at >= ?
            ORDER BY start_at ASC
            """,
            (user_id, now)
        ).fetchall()

        return [
            {
                "id": appointment["id"],
                "start_at": appointment["start_at"],
                "end_at": appointment["end_at"],
                "status": appointment["status"]
            }
            for appointment in appointments
        ]

    finally:
        conn.close()


# Serve the frontend (keep this last)
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        app_dir=str(Path(__file__).parent)
    )
