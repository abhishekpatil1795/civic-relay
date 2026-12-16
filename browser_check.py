"""Run against a seeded disposable deployment with Playwright and Chromium."""

import os
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as manager:
    browser = manager.chromium.launch(
        executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium")
    )
    page = browser.new_page(
        permissions=["geolocation"], geolocation={"latitude": 18.52, "longitude": 73.85}
    )
    page.set_default_timeout(17000)
    page.goto(os.getenv("BASE_URL", "http://localhost:3000"))
    page.fill("#username", "demo-reviewer")
    page.fill("#token", os.environ["REVIEWER_TOKEN"])
    page.click("#login .primary")
    page.click("#add")
    page.get_by_text("Use my location", exact=True).click()
    expect(page.locator("#lat")).to_have_value("18.520000")
    page.keyboard.press("Escape")
    page.click("#mapToggle")
    expect(page.locator("#map .leaflet-interactive").first).to_be_visible()
    browser.close()
