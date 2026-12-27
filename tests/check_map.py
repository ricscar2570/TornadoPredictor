"""Exercise the generated file with all HTTP(S) requests blocked."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

counts = json.loads(Path("evidence/counts.json").read_text())
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("google-chrome") or shutil.which("chromium"),
                                 args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 960, "height": 850})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("http**://**/*", lambda route: (errors.append(route.request.url), route.abort()))
    page.goto(Path(".local/map.html").resolve().as_uri())
    assert page.locator("polygon").count() == 334
    for m in range(13):
        page.select_option("#month", str(m))
        assert int(page.inner_text("#total").replace(",", "")) == sum(
            n for tick, _, n in counts if not m or tick%12+1 == m)
    page.select_option("#month", "0")
    page.locator("polygon").first.focus()
    assert "H3" in page.inner_text("#detail")
    page.screenshot(path=".local/atlas.png", full_page=True)
    page.set_viewport_size({"width": 360, "height": 800})
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    assert not errors, errors
    browser.close()
    print("ATLAS PASS: all months, keyboard focus, mobile, offline")
