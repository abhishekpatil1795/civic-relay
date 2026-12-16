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
    page.set_default_timeout(30000)
    page.goto(os.getenv("BASE_URL", "http://localhost:3000"))
    expect(
        page.get_by_role("button", name="Track complaint", exact=True)
    ).to_be_visible()
    page.fill("#username", "demo-reviewer")
    page.fill("#token", os.environ["REVIEWER_TOKEN"])
    page.click("#login .primary")
    page.click("#add")
    page.get_by_text("Use my location", exact=True).click()
    expect(page.locator("#lat")).to_have_value("18.520000")
    page.keyboard.press("Escape")
    page.click("#mapToggle")
    expect(page.locator("#map .leaflet-interactive").first).to_be_visible()
    page.click("#mapToggle")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.body.scrollWidth") == 390
    page.locator("#rows tr").first.press("Enter")
    expect(page.locator("#modal")).to_be_visible()
    page.keyboard.press("Escape")
    page.click("#add")
    page.click("#submitReport")
    expect(page.locator("#modalError")).to_contain_text("four characters")
    page.fill("#text", "Drain clogged near the library")
    page.select_option("#lang", "en")
    page.fill("#lat", "18.5")
    page.fill("#lon", "73.84")
    page.check("#sample")
    page.set_input_files("#photo", "docs/dashboard.png")
    page.click("#submitReport")
    receipt = page.input_value("#receipt")
    assert len(receipt) == 36
    expect(page.locator("#modal")).to_contain_text("Photo attached.")
    page.keyboard.press("Escape")
    page.click("#logout")
    page.click("#trackTab")
    page.fill("#trackingCode", receipt)
    page.click("#trackingForm button[type=submit]")
    expect(page.locator("#trackingResult")).to_contain_text(" · ")
    browser.close()
