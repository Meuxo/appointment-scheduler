"""Layout checks at phone, tablet, and desktop sizes."""

import pytest
from conftest import choose_date, next_weekday, open_booking_page, slot_button
from playwright.sync_api import expect

SIZES = [
    (320, 568), (375, 667), (390, 844), (667, 375), (768, 1024),
    (900, 700), (1024, 768), (1440, 900),
]

# Visible elements that stick out of the screen (the swipeable day row may scroll).
OVERFLOWING = """() => {
  const width = document.documentElement.clientWidth;
  const bad = [...document.querySelectorAll('body *')].filter(node => {
    if (node.closest('.day-strip') && !node.matches('.day-strip')) return false;
    if (node.matches('.skip-link')) return false;
    const box = node.getBoundingClientRect();
    return box.width && (box.left < -0.5 || box.right > width + 0.5);
  }).map(node => node.tagName + '#' + node.id + '.' + node.className);
  if (document.documentElement.scrollWidth > width) bad.push('page scrolls sideways');
  return bad;
}"""

TOO_SMALL = """() => [...document.querySelectorAll('button, input')].filter(node => {
  const box = node.getBoundingClientRect();
  return box.width && (box.width < 43.5 || box.height < 43.5);
}).map(node => node.outerHTML.slice(0, 80))"""


def assert_fits(page):
    assert page.evaluate(OVERFLOWING) == []
    assert page.evaluate(TOO_SMALL) == []


@pytest.mark.parametrize("width, height", SIZES)
def test_login_page_fits(open_page, width, height):
    page = open_page(width, height)
    page.goto("/")
    assert_fits(page)
    page.get_by_role("button", name="Create account", exact=True).click()
    assert_fits(page)


@pytest.mark.parametrize("width, height", SIZES)
def test_booking_page_fits(open_page, server, width, height):
    page = open_page(width, height)
    email = "a-very-long-customer-email-address.for-layout-testing@example-barbershop.com"
    open_booking_page(page, server, email)
    day = next_weekday()
    choose_date(page, day)
    slot_button(page, day).click()
    assert_fits(page)
    page.get_by_role("button", name="Confirm booking").click()
    expect(page.locator(".appointment")).to_have_count(1)
    assert_fits(page)
    page.locator(".appointment button").click()
    expect(page.get_by_role("dialog")).to_be_in_viewport(ratio=1)
    assert_fits(page)


def boxes(page):
    return {name: page.locator(f"section.{name}").bounding_box() for name in ("booking", "upcoming", "hours")}


def test_phone_layout_is_one_column(open_page, server):
    page = open_page(375, 667)
    open_booking_page(page, server)
    layout = boxes(page)
    assert layout["booking"]["x"] == layout["upcoming"]["x"] == layout["hours"]["x"]
    assert layout["booking"]["y"] < layout["upcoming"]["y"] < layout["hours"]["y"]
    strip = page.locator("#day-strip")
    assert strip.evaluate("e => e.scrollWidth > e.clientWidth")


def test_tablet_layout_pairs_the_smaller_cards(open_page, server):
    page = open_page(768, 1024)
    open_booking_page(page, server)
    layout = boxes(page)
    assert layout["upcoming"]["y"] == layout["hours"]["y"]
    assert layout["upcoming"]["x"] < layout["hours"]["x"]
    assert layout["booking"]["width"] > layout["upcoming"]["width"] * 1.9


def test_desktop_layout_has_a_sidebar(open_page, server):
    page = open_page(1440, 900)
    open_booking_page(page, server)
    layout = boxes(page)
    assert layout["upcoming"]["x"] > layout["booking"]["x"] + layout["booking"]["width"]
    assert layout["upcoming"]["x"] == layout["hours"]["x"]
    assert layout["upcoming"]["y"] == layout["booking"]["y"]


def test_intro_panel_only_on_wide_screens(open_page):
    narrow, wide = open_page(899, 800), open_page(900, 800)
    narrow.goto("/")
    wide.goto("/")
    expect(narrow.locator(".auth-intro")).to_be_hidden()
    expect(wide.locator(".auth-intro")).to_be_visible()


def test_confirm_button_stays_on_screen_on_a_phone(open_page, server):
    page = open_page(375, 667, has_touch=True, is_mobile=True)
    open_booking_page(page, server)
    day = next_weekday()
    choose_date(page, day)
    slot_button(page, day).tap()
    expect(page.get_by_role("button", name="Confirm booking")).to_be_in_viewport(ratio=1)


def test_rotating_the_device_keeps_the_selection(open_page, server):
    page = open_page(390, 844)
    open_booking_page(page, server)
    day = next_weekday()
    choose_date(page, day)
    slot_button(page, day).click()
    page.set_viewport_size({"width": 844, "height": 390})
    expect(slot_button(page, day)).to_have_attribute("aria-pressed", "true")
    assert_fits(page)


def test_keyboard_only_booking(page, server):
    open_booking_page(page, server)
    day = next_weekday()
    choose_date(page, day)
    slot_button(page, day).focus()
    page.keyboard.press("Enter")
    confirm = page.get_by_role("button", name="Confirm booking")
    for _ in range(60):
        page.keyboard.press("Tab")
        if confirm.evaluate("e => e === document.activeElement"):
            break
    expect(confirm).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator(".appointment")).to_have_count(1)
