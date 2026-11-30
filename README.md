# Appointment Scheduling System

SE 480 Team 3 project. A simple web app for one barbershop where customers can book appointments online.

**Tech stack:** Python (FastAPI), HTML/CSS, SQLite

## Project structure

```
backend/
  main.py        FastAPI app and API routes
  database.py    SQLite setup (tables are created automatically)
frontend/
  index.html     Log in / create account
  home.html      Booking page: open times, your appointments, business hours
  common.js      Request and page helpers shared by both pages
  auth.js        Log in / create account behavior
  home.js        Booking and cancellation behavior
  style.css      Styling for phone, tablet, and desktop
tests/           API, browser, and responsive layout tests
```

## How to run

1. Install Python 3.10 or newer.
2. In the project folder, install the requirements:
   ```
   pip install -r requirements.txt
   ```
3. Start the app:
   ```
   python backend/main.py
   ```
4. Open http://127.0.0.1:8000 in your browser.

The database file (`backend/app.db`) is created the first time you run it. Delete it any time to start fresh.

API docs are at http://127.0.0.1:8000/docs.

## Responsive layout

| Screen width | Booking page |
|---|---|
| Under 640px (phone) | One column; swipe through the next two weeks |
| 640px to 959px (tablet) | Picker on top; appointments and hours side by side |
| 960px and up (desktop) | Picker on the left; appointments and hours in a sidebar |

The log in page adds an intro panel at 900px and up. Both pages follow the device's light or dark setting.

## Testing

```
pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pytest
```

Each test starts its own server with a temporary database, so `backend/app.db` is never touched.

| File | Covers |
|---|---|
| `tests/test_api_integration.py` | Accounts, sessions, booking rules, double booking, owner hours |
| `tests/test_ui_flows.py` | Sign up, log in, book, cancel, and error handling in a real browser |
| `tests/test_responsive.py` | Overflow, tap target size, layout at each width, keyboard use |
| `tests/test_tj_features.py` | TJ's booking and cancellation tests |

GitHub Actions runs the tests on every push and pull request.

## What's done

- Create an account with an email and password
- Log in and log out
- Business hours and open time slots
- Booking and canceling appointments
- Responsive interface and integration tests

## To do

| Feature | Owner |
|---|---|
| Registration and login (polish) | TJ |
| Business hours and open time slots | Nimo |
| Booking and canceling appointments (no double bookings) | Dominic, TJ |
| Responsive UI and testing | Shane |

## Working together

- Pull before you start: `git pull`
- Make a branch for your feature: `git checkout -b booking-page`
- Commit and push your branch, then open a pull request on GitHub.
- Don't commit `app.db` (it's already in `.gitignore`).
