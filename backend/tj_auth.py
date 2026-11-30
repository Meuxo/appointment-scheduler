"""TJ's registration/login improvements for the SE 480 appointment scheduler.

This is an educational implementation. It uses scrypt password hashing and a
server-verified random session cookie instead of trusting browser localStorage.
Legacy SHA-256 passwords from the initial prototype are upgraded after login.
"""

import base64
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from database import get_db

router = APIRouter(prefix="/api")
SESSION_COOKIE = "se480_session"
SESSION_LIFETIME = 60 * 60 * 12  # 12 hours
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def init_auth_db():
    conn = get_db()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS auth_sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE INDEX IF NOT EXISTS idx_auth_sessions_user ON auth_sessions(user_id);
            """
        )
        conn.commit()
    finally:
        conn.close()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str) -> str:
    """Random salt + memory-hard scrypt, rather than unsalted SHA-256."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${_b64(salt)}${_b64(derived)}"


def verify_password(password: str, saved_hash: str) -> tuple[bool, bool]:
    """Return (password matches, legacy hash needs upgrading)."""
    if saved_hash.startswith("scrypt$"):
        try:
            _, salt_text, digest_text = saved_hash.split("$", 2)
            expected = _unb64(digest_text)
            actual = hashlib.scrypt(
                password.encode("utf-8"), salt=_unb64(salt_text), n=2**14, r=8, p=1
            )
            return hmac.compare_digest(actual, expected), False
        except (ValueError, TypeError):
            return False, False
    # Compatibility with accounts created by Dominic's initial prototype.
    if re.fullmatch(r"[0-9a-f]{64}", saved_hash):
        original = hashlib.sha256(password.encode("utf-8")).hexdigest()
        return hmac.compare_digest(original, saved_hash), True
    return False, False


class AccountBody(BaseModel):
    email: str
    password: str


@router.post("/register", status_code=201)
def register(body: AccountBody):
    email = body.email.strip().lower()
    if len(email) > 254 or not EMAIL_PATTERN.fullmatch(email):
        raise HTTPException(400, "Please enter a valid email address")
    if not 10 <= len(body.password) <= 128:
        raise HTTPException(400, "Password must be between 10 and 128 characters")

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


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def get_current_user(request: Request) -> dict:
    """Check a server-side session, never a client-supplied user ID."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token or len(token) > 256:
        raise HTTPException(401, "Please log in")
    conn = get_db()
    try:
        row = conn.execute(
            """SELECT u.id, u.email FROM auth_sessions AS s
               JOIN users AS u ON s.user_id = u.id
               WHERE s.token_hash = ? AND s.expires_at > ?""",
            (_token_hash(token), int(time.time())),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        raise HTTPException(401, "Session expired. Please log in again")
    return {"id": row["id"], "email": row["email"]}


@router.post("/login")
def login(body: AccountBody, request: Request):
    conn = get_db()
    try:
        user = conn.execute(
            "SELECT id, email, password_hash FROM users WHERE email = ?",
            (body.email.strip().lower(),),
        ).fetchone()
        matches, is_legacy = verify_password(body.password, user["password_hash"]) if user else (False, False)
        if not matches:
            raise HTTPException(401, "Wrong email or password")
        if is_legacy:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (hash_password(body.password), user["id"]),
            )
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO auth_sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (_token_hash(token), user["id"], int(time.time()) + SESSION_LIFETIME),
        )
        conn.commit()
    finally:
        conn.close()

    response = JSONResponse({"id": user["id"], "email": user["email"]})
    response.headers["Cache-Control"] = "no-store"
    # In Render's HTTPS environment cookie must be Secure. HTTP localhost works.
    secure_cookie = request.url.scheme == "https" or bool(os.getenv("RENDER")) or os.getenv("COOKIE_SECURE") == "1"
    response.set_cookie(
        SESSION_COOKIE, token, max_age=SESSION_LIFETIME,
        httponly=True, secure=secure_cookie, samesite="strict", path="/",
    )
    return response


@router.get("/me")
def me(request: Request):
    response = JSONResponse(get_current_user(request))
    response.headers["Cache-Control"] = "no-store"
    return response


@router.post("/logout")
def logout(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        conn = get_db()
        try:
            conn.execute("DELETE FROM auth_sessions WHERE token_hash = ?", (_token_hash(token),))
            conn.commit()
        finally:
            conn.close()
    response = JSONResponse({"message": "Logged out"})
    response.delete_cookie(SESSION_COOKIE, path="/", samesite="strict")
    return response
