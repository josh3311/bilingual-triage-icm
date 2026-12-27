"""Opens the website in a real browser and clicks through it. Needs: pip install playwright && playwright install chromium
Usage: python tests/site_check.py [screenshot_dir]
"""
import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "docs"))
handler.log_message = lambda *a, **k: None
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{server.server_address[1]}/index.html"

failed = []


def check(label, condition):
    print(("PASS " if condition else "FAIL ") + label)
    if not condition:
        failed.append(label)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    errors, outside = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: outside.append(r.url) if not r.url.startswith("http://127.0.0.1") else None)

    page.goto(URL)
    page.wait_for_selector("#app h2")
    check("starts on the first ticket", "Ticket 1 of 30" in page.inner_text("#app"))
    if SHOTS: page.screenshot(path=str(SHOTS / "1_message.png"))

    page.click("button.main")
    check("every sentence has a source", page.locator("ol.reply li").count() == 5 and page.locator("ol.reply li.bad").count() == 0)
    check("the reply names its approved answer", "approved answer BIL-01" in page.inner_text("#app"))
    page.click("button.main")
    check("the draft is editable and starts clean", page.is_visible("#draft") and page.locator("ol.reply li.bad").count() == 0)
    page.click("button[data-act='madeup']")
    check("a made-up sentence is caught", "Sending is locked" in page.inner_text("#result") and page.locator("ol.reply li.bad").count() == 1)
    if SHOTS: page.screenshot(path=str(SHOTS / "2_caught.png"))
    page.click("button.main")
    check("approval is locked on the edited reply", not page.is_enabled("button[data-act='approve']"))
    page.click("button[data-act='back']")
    page.fill("#draft", page.input_value("#draft") + " <img src=x onerror=alert(1)>.")
    check("typed markup stays text", page.locator("#app img").count() == 0)
    page.click("button[data-act='undo']")
    check("reset restores the draft", page.locator("ol.reply li.bad").count() == 0)
    page.click("button.main")
    check("approval is open on the real reply", page.is_enabled("button[data-act='approve']"))
    page.click("button[data-act='approve']")
    check("approving counts the ticket", "1 of 30 tickets decided" in page.inner_text("#app"))

    page.click("button[data-act='queue']")
    check("30 tickets listed", page.locator("#app .row").count() == 30)
    check("audit passes", "20 of 20" in page.inner_text("#app"))
    page.click("button[data-filter='FR']")
    check("French filter shows 15 tickets", page.locator("#app .row").count() == 15)
    page.click("button[data-filter='human']")
    check("needs a person filter shows 5 tickets", page.locator("#app .row").count() == 5)

    page.set_viewport_size({"width": 390, "height": 800})
    check("mobile has no horizontal scroll", page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))
    if SHOTS: page.screenshot(path=str(SHOTS / "3_mobile.png"))
    check("no network call leaves the page", outside == [])
    check("no console or page errors", errors == [])
    browser.close()

server.shutdown()
sys.exit(1 if failed else 0)
