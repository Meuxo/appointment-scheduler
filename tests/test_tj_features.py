import importlib
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))


@pytest.fixture
def client(tmp_path):
    import database
    database.DB_PATH = tmp_path / 'app.db'
    import main
    importlib.reload(main)
    with TestClient(main.app) as test_client:
        yield test_client


def account(client, email):
    response = client.post('/api/register', json={'email': email, 'password': 'TestPassword2026!'})
    assert response.status_code == 201, response.text
    response = client.post('/api/login', json={'email': email, 'password': 'TestPassword2026!'})
    assert response.status_code == 200, response.text
    return response.json()


def future_weekday_slot():
    d = date.today() + timedelta(days=2)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return f'{d.isoformat()}T09:00', d


def test_full_book_cancel_and_slots(client):
    assert client.get('/api/me').status_code == 401
    user = account(client, 'alice@example.com')
    assert client.get('/api/me').json()['id'] == user['id']
    slot, d = future_weekday_slot()
    slots = client.get('/api/available-slots', params={'selected_date': d.isoformat()})
    assert slots.status_code == 200 and slot in [x['start_at'] for x in slots.json()['slots']]
    booked = client.post('/api/appointments', json={'start_at': slot})
    assert booked.status_code == 201, booked.text
    item = booked.json()
    assert item['status'] == 'confirmed'
    assert client.post('/api/appointments', json={'start_at': slot}).status_code == 409
    assert client.get('/api/appointments/upcoming', params={'user_id': user['id']}).json()[0]['id'] == item['id']
    slots2 = client.get('/api/available-slots', params={'selected_date': d.isoformat()})
    assert slot not in [x['start_at'] for x in slots2.json()['slots']]
    cancelled = client.delete(f'/api/appointments/{item["id"]}')
    assert cancelled.status_code == 200, cancelled.text
    slots3 = client.get('/api/available-slots', params={'selected_date': d.isoformat()})
    assert slot in [x['start_at'] for x in slots3.json()['slots']]
    assert client.delete(f'/api/appointments/{item["id"]}').status_code == 404


def test_cannot_cancel_other_users_booking(client):
    account(client, 'bob@example.com')
    slot, _ = future_weekday_slot()
    item = client.post('/api/appointments', json={'start_at': slot}).json()
    assert 'id' in item, item
    account(client, 'charlie@example.com')
    assert client.delete(f'/api/appointments/{item["id"]}').status_code == 404
    assert client.post('/api/appointments', json={'start_at': slot}).status_code == 409


def test_business_hours_and_bad_requests(client):
    account(client, 'dina@example.com')
    slot, _ = future_weekday_slot()
    assert client.post('/api/appointments', json={'start_at': slot[:-5] + '03:00'}).status_code == 400
    assert client.post('/api/appointments', json={'start_at': '2000-01-01T09:00'}).status_code == 400
    assert client.post('/api/appointments', json={'start_at': 'not-a-date'}).status_code == 400
    assert client.post('/api/appointments', json={'start_at': slot+'Z'}).status_code == 400
    assert client.post('/api/appointments', json={'start_at': slot[:-5]+'09:15'}).status_code == 400
    next_sunday = date.today() + timedelta(days=(6-date.today().weekday()) % 7 or 7)
    assert client.post('/api/appointments', json={'start_at': f'{next_sunday.isoformat()}T10:00'}).status_code == 400
    assert client.get('/api/business-hours').status_code == 200
    assert client.get('/api/appointments/upcoming', params={'user_id': 12345}).status_code == 403
