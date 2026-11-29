
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "app.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()

    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'customer'
                    CHECK (role IN ('customer', 'owner'))
);

            CREATE TABLE IF NOT EXISTS business_hours (
                day_of_week INTEGER PRIMARY KEY
                    CHECK (day_of_week BETWEEN 0 AND 6),
                open_time TEXT,
                close_time TEXT,
                is_closed INTEGER NOT NULL DEFAULT 0
                    CHECK (is_closed IN (0, 1))
            );

            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                start_at TEXT NOT NULL,
                end_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'confirmed'
                    CHECK (status IN ('confirmed', 'cancelled')),
                FOREIGN KEY (user_id) REFERENCES users(id),
                CHECK (end_at > start_at)
            );

            CREATE INDEX IF NOT EXISTS idx_appointments_start
            ON appointments(start_at);

            CREATE INDEX IF NOT EXISTS idx_appointments_user
            ON appointments(user_id);
            """
        )
        user_columns = [
            row["name"]
            for row in conn.execute("PRAGMA table_info(users)").fetchall()
        ]

        if "role" not in user_columns:
            conn.execute(
                "ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'customer'"
            )

        default_hours = [
            (0, "09:00", "18:00", 0),
            (1, "09:00", "18:00", 0),
            (2, "09:00", "18:00", 0),
            (3, "09:00", "18:00", 0),
            (4, "09:00", "18:00", 0),
            (5, "11:00", "16:00", 0),
            (6, None, None, 1),
        ]

        conn.executemany(
            """
            INSERT OR IGNORE INTO business_hours
            (day_of_week, open_time, close_time, is_closed)
            VALUES (?, ?, ?, ?)
            """,
            default_hours,
        )

        conn.commit()

    finally:
        conn.close()

