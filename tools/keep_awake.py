"""Opens the live app like a visitor would, and wakes it if Streamlit Community Cloud put it to sleep.

Community Cloud puts an app to sleep after about 12 hours with no visitors, and the next person sees a
"wake it back up" button and then waits for it to start. Run every few hours (keep_awake.yml), this
visit counts as traffic, so the app stays awake for real visitors.
Usage: python tools/keep_awake.py [url]
"""
import sys

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else 'https://coastal-erosion-tool.streamlit.app/'
WAKE = 'Yes, get this app back up'


def app_loaded(page):
    """True once the app itself is showing (it runs inside a frame on Community Cloud)."""
    return any(frame.query_selector('[data-testid="stApp"]') for frame in page.frames)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto(URL, timeout=120_000)
    page.wait_for_timeout(5_000)
    button = page.get_by_role('button', name=WAKE)
    if button.count():
        print('The app was asleep: waking it up.')
        button.first.click()
    else:
        print('The app was awake.')
    for _ in range(36):   # up to 3 minutes for it to start
        if app_loaded(page):
            print('The app is up.')
            page.wait_for_timeout(10_000)   # stay a moment, like a visitor
            break
        page.wait_for_timeout(5_000)
    else:
        print('The app did not finish loading within 3 minutes.')
        sys.exit(1)
    browser.close()
