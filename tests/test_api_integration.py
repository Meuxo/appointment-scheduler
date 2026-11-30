"""HTTP-level tests: a running server, real routes, and a real SQLite file."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from conftest import PASSWORD, next_sunday, next_weekday


def slot_times(client, day):
    response = client.get("/api/available-slots", params={"selected_date": day.isoformat()})
    assert response.status_code == 200, response.text
    return [slot["start_at"] for slot in response.json()["slots"]]


@pytest.mark.parametrize("path", ["/", "/home.html", "/style.css", "/common.js", "/auth.js", "/home.js"])
def test_frontend_files_are_served(server, path):
    assert server.client().get(path).status_code == 200


@pytest.mark.parametrize(
    "email, password, message",
    [
        ("not-an-email", PASSWORD, "valid email"),
        ("short@example.com", "123456789", "between 10 and 128"),
        ("long@example.com", "x" * 129, "between 10 and 128"),
    ],
)
def test_registration_rejects_bad_input(server, email, password, message):
    response = server.client().post("/api/register", json={"email": email, "password": password})
    assert response.status_code == 400
    assert message in response.json()["detail"]


def test_email_is_unique_regardless_of_case(server):
    server.client("sam@example.com")
    response = server.client().post(
        "/api/register", json={"email": "  SAM@Example.com ", "password": PASSWORD}
    )
    assert response.status_code == 400


def test_password_is_not_stored_in_plain_text(server):
    server.client("hash@example.com")
    [(stored,)] = server.sql("SELECT password_hash FROM users")
    assert stored.startswith("scrypt$")
    assert PASSWORD not in stored


def test_old_sha256_password_is_upgraded_at_login(server):
    legacy = hashlib.sha256(b"oldpass").hexdigest()
    server.sql("INSERT INTO users (email, password_hash) VALUES (?, ?)", ("old@example.com", legacy))
    client = server.client()
    body = {"email": "old@example.com", "password": "oldpass"}
    assert client.post("/api/login", json=body).status_code == 200
    assert server.sql("SELECT password_hash FROM users")[0][0].startswith("scrypt$")
    assert client.post("/api/login", json=body).status_code == 200


def test_session_cookie_and_logout(server):
    client = server.client()
    body = {"email": "cookie@example.com", "password": PASSWORD}
    client.post("/api/register", json=body)
    cookie = client.post("/api/login", json=body).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    token = client.cookies["se480_session"]

    assert client.post("/api/logout").status_code == 200
    # Replaying the old token must fail: the session is deleted on the server.
    client.cookies.set("se480_session", token)
    assert client.get("/api/me").status_code == 401


def test_expired_session_is_rejected(server):
    client = server.client("late@example.com")
    server.sql("UPDATE auth_sessions SET expires_at = 0")
    assert client.get("/api/me").status_code == 401


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/api/me"),
        ("get", "/api/appointments/upcoming?user_id=1"),
        ("post", "/api/appointments"),
        ("delete", "/api/appointments/1"),
    ],
)
def test_protected_routes_require_login(server, method, path):
    kwargs = {"json": {"start_at": f"{next_weekday()}T09:00"}} if method == "post" else {}
    assert getattr(server.client(), method)(path, **kwargs).status_code == 401


def test_book_then_cancel_updates_availability(server):
    client = server.client("flow@example.com")
    day = next_weekday()
    start = f"{day}T09:00"
    upcoming = lambda: client.get(
        "/api/appointments/upcoming", params={"user_id": client.user["id"]}
    ).json()

    assert start in slot_times(client, day)
    booked = client.post("/api/appointments", json={"start_at": start})
    assert booked.status_code == 201, booked.text
    assert start not in slot_times(client, day)
    assert [item["start_at"] for item in upcoming()] == [start]

    assert client.delete(f"/api/appointments/{booked.json()['id']}").status_code == 200
    assert start in slot_times(client, day)
    assert upcoming() == []


def test_simultaneous_requests_cannot_double_book(server):
    clients = [server.client(f"racer{n}@example.com") for n in range(6)]
    start = f"{next_weekday()}T10:00"
    with ThreadPoolExecutor(max_workers=len(clients)) as pool:
        codes = list(pool.map(
            lambda c: c.post("/api/appointments", json={"start_at": start}).status_code, clients
        ))
    assert sorted(codes) == [201] + [409] * 5
    assert server.sql("SELECT COUNT(*) FROM appointments")[0][0] == 1


def test_customers_cannot_touch_each_others_appointments(server):
    owner = server.client("a@example.com")
    other = server.client("b@example.com")
    item = owner.post("/api/appointments", json={"start_at": f"{next_weekday()}T09:00"}).json()
    assert other.delete(f"/api/appointments/{item['id']}").status_code == 404
    response = other.get("/api/appointments/upcoming", params={"user_id": owner.user["id"]})
    assert response.status_code == 403


@pytest.mark.parametrize(
    "start",
    [
        "not-a-date",
        "2000-01-03T09:00",
        f"{next_weekday()}T03:00",
        f"{next_weekday()}T09:15",
        f"{next_weekday()}T18:00",
        f"{next_weekday()}T09:00Z",
        f"{next_sunday()}T10:00",
        f"{next_weekday(95)}T09:00",
    ],
)
def test_invalid_booking_times_are_rejected(server, start):
    client = server.client("bad@example.com")
    assert client.post("/api/appointments", json={"start_at": start}).status_code == 400


def test_closed_day_has_no_slots(server):
    assert slot_times(server.client(), next_sunday()) == []


def test_last_day_offered_by_the_interface_is_fully_bookable(server):
    client = server.client("edge@example.com")
    day = date.today() + timedelta(days=89)
    times = slot_times(client, day)
    if not times:
        pytest.skip("The last bookable day falls on a closed day today")
    assert client.post("/api/appointments", json={"start_at": times[-1]}).status_code == 201


def test_only_owner_can_change_hours_and_slots_follow(server):
    client = server.client("boss@example.com")
    day = next_weekday()
    change = {
        "user_id": client.user["id"], "day_of_week": day.weekday(),
        "open_time": "12:00", "close_time": "13:00", "is_closed": False,
    }
    assert client.put("/api/business-hours", json=change).status_code == 403

    server.sql("UPDATE users SET role = 'owner' WHERE id = ?", (client.user["id"],))
    assert client.put("/api/business-hours", json=change).status_code == 200
    assert slot_times(client, day) == [f"{day}T12:00", f"{day}T12:30"]

    backwards = {**change, "open_time": "14:00"}
    assert client.put("/api/business-hours", json=backwards).status_code == 400
