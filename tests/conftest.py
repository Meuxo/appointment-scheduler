"""Shared fixtures. Each test gets its own server process and empty database,
so tests never touch backend/app.db and can run in any order."""

import socket
import sqlite3
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pytest
import requests
from playwright.sync_api import expect, sync_playwright

PASSWORD = "TestPassword2026!"
SERVE = Path(__file__).with_name("serve.py")


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Server:
    def __init__(self, url, db_path):
        self.url = url
        self.db_path = db_path

    def sql(self, statement, params=()):
        conn = sqlite3.connect(self.db_path)
        try:
            with conn:
                return conn.execute(statement, params).fetchall()
        finally:
            conn.close()

    def client(self, email=None):
        """An HTTP client; pass an email to get one that is registered and logged in."""
        client = Client(self.url)
        if email:
            body = {"email": email, "password": PASSWORD}
            assert client.post("/api/register", json=body).status_code == 201
            response = client.post("/api/login", json=body)
            assert response.status_code == 200, response.text
            client.user = response.json()
        return client


class Client(requests.Session):
    def __init__(self, base_url):
        super().__init__()
        self.base_url = base_url
        self.trust_env = False  # never send localhost traffic through a proxy

    def request(self, method, url, *args, **kwargs):
        kwargs.setdefault("timeout", 10)
        return super().request(method, self.base_url + url, *args, **kwargs)


@pytest.fixture
def server(tmp_path):
    port = _free_port()
    db_path = tmp_path / "test.db"
    log_path = tmp_path / "server.log"
    with log_path.open("w") as log:
        process = subprocess.Popen(
            [sys.executable, str(SERVE), str(port), str(db_path)], stdout=log, stderr=log
        )
        url = f"http://127.0.0.1:{port}"
        try:
            deadline = time.monotonic() + 20
            while True:
                if process.poll() is not None or time.monotonic() > deadline:
                    pytest.fail(f"Server did not start:\n{log_path.read_text()}")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                        break
                except OSError:
                    time.sleep(0.05)
            yield Server(url, db_path)
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


@pytest.fixture(scope="session")
def chromium():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def open_page(chromium, server):
    """Open a page at a given size. Fails the test on any uncaught JavaScript error."""
    contexts, errors = [], []

    def _open(width=1280, height=800, **options):
        context = chromium.new_context(
            base_url=server.url, viewport={"width": width, "height": height}, **options
        )
        context.set_default_timeout(10_000)
        contexts.append(context)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        return page

    yield _open
    for context in contexts:
        context.close()
    assert not errors, f"JavaScript errors on the page: {errors}"


@pytest.fixture
def page(open_page):
    return open_page()


def next_weekday(days_ahead=2):
    """A future Monday-Friday, which the default business hours leave open."""
    day = date.today() + timedelta(days=days_ahead)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def next_sunday():
    """A future Sunday, which the default business hours leave closed."""
    today = date.today()
    return today + timedelta(days=(6 - today.weekday()) % 7 or 7)


def log_in(page, email, password=PASSWORD):
    page.goto("/index.html")
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    page.locator("#submit").click()


def open_booking_page(page, server, email="customer@example.com"):
    server.client(email)
    log_in(page, email)
    page.wait_for_url("**/home.html")
    expect(page.locator("#who")).to_have_text(email)
    expect(page.locator("#upcoming-list")).not_to_contain_text("Loading")


def choose_date(page, day):
    page.locator("#appointment-date").fill(day.isoformat())
    expect(page.locator("#slots-list")).not_to_have_attribute("aria-busy", "true")


def slot_button(page, day, time_text="09:00"):
    return page.locator(f'.slot[data-start="{day.isoformat()}T{time_text}"]')
