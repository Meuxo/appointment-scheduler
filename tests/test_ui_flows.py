"""End-to-end tests: a real browser driving the interface against a real server."""

import re
from datetime import date, timedelta

from conftest import (
    PASSWORD, choose_date, log_in, next_sunday, next_weekday, open_booking_page, slot_button,
)
from playwright.sync_api import expect


def book(page, day, time_text="09:00"):
    choose_date(page, day)
    slot_button(page, day, time_text).click()
    page.get_by_role("button", name="Confirm booking").click()
    expect(page.locator("#booking-status")).to_contain_text("Appointment booked")


def start_account(page, email, password, confirm):
    page.goto("/")
    page.get_by_role("button", name="Create account", exact=True).click()
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_label("Confirm password").fill(confirm)
    page.locator("#submit").click()


def test_create_account_then_log_in(page):
    start_account(page, "new@example.com", PASSWORD, PASSWORD)
    expect(page.get_by_role("status")).to_have_text("Account created! Please log in.")
    expect(page.get_by_role("heading", name="Log In")).to_be_visible()
    expect(page.get_by_label("Password", exact=True)).to_have_value("")

    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.locator("#submit").click()
    expect(page).to_have_url(re.compile(r"/home\.html$"))
    expect(page.locator("#who")).to_have_text("new@example.com")


def test_mismatched_passwords_are_caught_before_sending(page, server):
    start_account(page, "typo@example.com", PASSWORD, PASSWORD + "x")
    expect(page.get_by_role("status")).to_have_text("Passwords do not match.")
    expect(page.get_by_label("Confirm password")).to_be_focused()
    assert server.sql("SELECT COUNT(*) FROM users")[0][0] == 0


def test_short_password_is_blocked_by_the_form(page, server):
    start_account(page, "tiny@example.com", "short", "short")
    assert page.get_by_label("Password", exact=True).evaluate("e => e.validity.tooShort")
    assert server.sql("SELECT COUNT(*) FROM users")[0][0] == 0


def test_wrong_password_shows_error_and_allows_retry(page, server):
    server.client("me@example.com")
    log_in(page, "me@example.com", "wrong-password")
    expect(page.get_by_role("status")).to_have_text("Wrong email or password")
    expect(page.locator("#submit")).to_be_enabled()
    expect(page.locator("#submit")).to_have_text("Log In")


def test_show_password_toggle(page):
    page.goto("/")
    password = page.get_by_label("Password", exact=True)
    page.get_by_role("button", name="Show password").click()
    expect(password).to_have_attribute("type", "text")
    page.get_by_role("button", name="Hide password").click()
    expect(password).to_have_attribute("type", "password")


def test_server_unreachable_on_login(page):
    page.goto("/")
    page.route("**/api/login", lambda route: route.abort())
    page.get_by_label("Email").fill("x@example.com")
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.locator("#submit").click()
    expect(page.get_by_role("status")).to_contain_text("Cannot contact the server")
    expect(page.locator("#submit")).to_be_enabled()


def test_booking_page_requires_login(page):
    page.goto("/home.html")
    expect(page).to_have_url(re.compile(r"/index\.html$"))


def test_log_out_ends_the_session(page, server):
    open_booking_page(page, server)
    page.get_by_role("button", name="Log out").click()
    expect(page).to_have_url(re.compile(r"/index\.html$"))
    page.goto("/home.html")
    expect(page).to_have_url(re.compile(r"/index\.html$"))


def test_expired_session_returns_to_login(page, server):
    open_booking_page(page, server)
    day = next_weekday()
    choose_date(page, day)
    slot_button(page, day).click()
    server.sql("DELETE FROM auth_sessions")
    # Open times are public, so booking is the first request that notices.
    page.get_by_role("button", name="Confirm booking").click()
    expect(page).to_have_url(re.compile(r"/index\.html$"))


def test_hours_and_date_limits(page, server):
    open_booking_page(page, server)
    expect(page.locator(".hours-row")).to_have_count(7)
    expect(page.locator(".hours-row.today")).to_have_count(1)
    expect(page.locator(".day")).to_have_count(14)
    date_input = page.locator("#appointment-date")
    expect(date_input).to_have_attribute("min", date.today().isoformat())
    expect(date_input).to_have_attribute("max", (date.today() + timedelta(days=89)).isoformat())


def test_day_button_selects_that_date(page, server):
    open_booking_page(page, server)
    day = next_weekday()
    button = page.locator(f'.day[data-date="{day.isoformat()}"]')
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#appointment-date")).to_have_value(day.isoformat())
    expect(slot_button(page, day)).to_be_visible()


def test_choosing_a_time_does_not_book_until_confirmed(page, server):
    open_booking_page(page, server)
    day = next_weekday()
    choose_date(page, day)
    slot_button(page, day).click()
    expect(page.locator("#confirm-bar")).to_be_visible()
    page.get_by_role("button", name="Clear").click()
    expect(page.locator("#confirm-bar")).to_be_hidden()
    expect(slot_button(page, day)).to_be_focused()
    assert server.sql("SELECT COUNT(*) FROM appointments")[0][0] == 0


def test_book_appointment(page, server):
    open_booking_page(page, server)
    day = next_weekday()
    book(page, day)
    expect(slot_button(page, day)).to_have_count(0)
    expect(page.locator(".appointment")).to_have_count(1)
    expect(page.locator("#booking-status")).to_be_focused()
    page.reload()
    expect(page.locator(".appointment")).to_have_count(1)


def test_cancel_appointment(page, server):
    open_booking_page(page, server)
    day = next_weekday()
    book(page, day)
    cancel = page.get_by_role("button", name=re.compile("^Cancel appointment on"))
    dialog = page.get_by_role("dialog")

    cancel.click()
    dialog.get_by_role("button", name="Keep it").click()
    expect(dialog).to_be_hidden()
    expect(page.locator(".appointment")).to_have_count(1)

    cancel.click()
    page.keyboard.press("Escape")  # Escape must not cancel the appointment
    expect(dialog).to_be_hidden()
    expect(page.locator(".appointment")).to_have_count(1)

    cancel.click()
    dialog.get_by_role("button", name="Cancel appointment").click()
    expect(page.locator("#cancel-status")).to_have_text("Appointment cancelled.")
    expect(page.locator("#upcoming-list")).to_contain_text("no upcoming appointments")
    expect(slot_button(page, day)).to_be_visible()


def test_time_taken_by_someone_else(page, server):
    open_booking_page(page, server)
    day = next_weekday()
    choose_date(page, day)
    slot_button(page, day).click()

    rival = server.client("rival@example.com")
    assert rival.post("/api/appointments", json={"start_at": f"{day}T09:00"}).status_code == 201

    page.get_by_role("button", name="Confirm booking").click()
    expect(page.locator("#booking-status")).to_have_text("That appointment time is already booked")
    expect(slot_button(page, day)).to_have_count(0)
    expect(page.locator("#confirm-bar")).to_be_hidden()


def test_closed_day_message(page, server):
    open_booking_page(page, server)
    choose_date(page, next_sunday())
    expect(page.locator("#slots-list")).to_contain_text("closed that day")


def test_date_outside_booking_window(page, server):
    open_booking_page(page, server)
    choose_date(page, date.today() + timedelta(days=200))
    expect(page.locator("#slots-list")).to_contain_text("Choose a date between today and")
    expect(page.locator(".slot")).to_have_count(0)


def test_failed_slot_load_can_be_retried(page, server):
    open_booking_page(page, server)
    page.route("**/api/available-slots*", lambda route: route.fulfill(status=500, body="boom"))
    day = next_weekday()
    choose_date(page, day)
    expect(page.locator("#slots-list")).to_contain_text("Unable to load available times.")
    page.unroute("**/api/available-slots*")
    page.get_by_role("button", name="Try again").click()
    expect(slot_button(page, day)).to_be_visible()
