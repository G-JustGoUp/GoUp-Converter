#!/usr/bin/env python3
"""The app's page (dashboard.html) with the app's real Api behind it, in a headless browser:
python -m pytest tests/test_page.py   (needs: pip install playwright, and a Chromium)

The page talks to the Api over a small local bridge instead of pywebview; the watch and
JustDoStuff.eu are simulated as in test_triggers.py. Test names carry the test plan's IDs."""
import glob
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_triggers import App  # noqa: E402
from goupconverter import dashboard, whatsnew  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")
HTML = (Path(dashboard.__file__).with_name("dashboard.html")).read_text(encoding="utf-8")
BRIDGE = """
window.pywebview = {api: new Proxy({}, {get: (t, name) => async (...args) => {
  const r = await fetch('/call/' + name, {method: 'POST', body: JSON.stringify(args)});
  return r.json();
}})};
window.addEventListener('DOMContentLoaded', () => setTimeout(() => window.dispatchEvent(new Event('pywebviewready')), 0));
"""


def chromium():
    found = sorted(glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome"))
    return {"executable_path": found[-1]} if found else {}


class Page:
    """The app (App from test_triggers) behind a local bridge, and its page in Chromium."""
    def __init__(self, app):
        self.app = app
        api = app.api

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = HTML.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                args = json.loads(self.rfile.read(int(self.headers["Content-Length"] or 0)) or b"[]")
                fn = getattr(api, self.path.rsplit("/", 1)[1], None)
                out = fn(*args) if callable(fn) and not self.path.rsplit("/", 1)[1].startswith("_") else ""
                body = json.dumps(out).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.pw = pw.sync_playwright().start()
        self.browser = self.pw.chromium.launch(**chromium())
        self.page = self.browser.new_page(viewport={"width": 1180, "height": 900})
        self.page.add_init_script(BRIDGE)
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/")
        self.page.wait_for_function("typeof ST === 'object' && ST.version !== undefined && stamp !== null")
        time.sleep(0.3)        # the first load's own stamp: an import during that load can be missed (see the plan)

    def close(self):
        self.browser.close()
        self.pw.stop()
        self.server.shutdown()

    def modal(self):
        return self.page.inner_text("#mtext") if self.page.is_visible("#modal") else None

    def job_shown(self):
        return self.page.is_visible("#job")


@pytest.fixture
def page():
    made = []

    def _make(**k):
        a = App(**k)
        p = Page(a)
        made.append(p)
        return p
    yield _make
    for p in made:
        p.close()
        p.app.stop()


def test_M1_import_click_shows_progress(page):
    p = page()
    p.page.click("#importBtn")
    p.page.wait_for_selector("#job", state="visible", timeout=5000)
    p.page.wait_for_function("document.querySelector('#job').innerText.includes('done')", timeout=10000)
    assert "Importing from the watch: done" in p.page.inner_text("#job")


def test_A1_A4_automatic_import_shows_progress(page):
    p = page()
    gate, real = threading.Event(), dashboard.core.run
    with mock.patch.object(dashboard.core, "run", lambda *x, **k: (gate.wait(5), real(*x, **k))[1]):
        p.app.api.start_import()            # what the USB check calls when the watch is plugged in
        time.sleep(1.5)                     # a real import takes longer than the page's 1 s check
        gate.set()
        p.app.wait()
    p.page.wait_for_function("document.querySelector('#job').innerText.includes('done')", timeout=5000)
    assert p.job_shown()


def test_A5_retry_shown_in_the_progress_card(page):
    p = page()
    p.app.watch.broken = "the watch didn't answer within 30 s"
    p.app.usb([False, True, True])
    p.page.evaluate("jobHidden = false")
    p.page.wait_for_function("document.querySelector('#job').innerText.includes('Trying again in 1 minute')", timeout=5000)
    assert "try 2 of 3" in p.page.inner_text("#job")


def test_A26_new_session_appears_without_a_click(page):
    p = page()
    assert not p.page.evaluate("D && D.has")
    p.app.api.start_import()
    p.app.wait()
    p.page.wait_for_function("D && D.has", timeout=5000)


def test_A6_import_button_off_outside_dashboards_but_auto_import_runs(page):
    p = page()
    p.page.click("[aria-label=Settings]")
    p.page.wait_for_function("view === 'settings'")
    p.page.wait_for_function("document.querySelector('#importBtn').disabled", timeout=3000)
    p.app.api.start_import()
    p.app.wait()
    p.page.evaluate("leaveView()")
    p.page.wait_for_function("D && D.has", timeout=5000)


def test_M10_range_change_reloads(page):
    p = page()
    p.app.api.start_import()
    p.app.wait()
    p.page.wait_for_function("D && D.has && ST.stamp === stamp", timeout=5000)
    time.sleep(0.3)                         # a reload the new stamp started can still be on its way
    p.page.click("#slider .presets button[data-i='0']")
    p.page.wait_for_function("range === 0 && D.range === 0", timeout=5000)


def test_A24_update_question_once_at_start():
    a = App(start=False)
    info = {"version": "9.9.9", "url": "", "size": 0, "sha256": "", "page": "https://example.invalid"}
    with mock.patch.object(dashboard.updater, "check", lambda timeout=10: info):
        a.api = dashboard.Api()
        time.sleep(0.2)
    p = Page(a)
    try:
        p.page.wait_for_selector("#modal", state="visible", timeout=5000)
        assert "9.9.9" in p.modal() and "Later" in p.page.inner_text("#mbtns")
        p.page.click("#mbtns button:has-text('Later')")
        time.sleep(2.5)
        assert p.modal() is None                              # asked once per start
    finally:
        p.close()
        a.stop()


def test_W1_whats_new_once():
    a = App()
    (a.dir / "imported.json").write_text("[]")
    (a.dir / whatsnew.SEEN).write_text("0.4.0")
    with mock.patch.object(dashboard, "__version__", "0.4.1"):
        p = Page(a)
        try:
            p.page.wait_for_selector("#modal", state="visible", timeout=5000)
            assert p.modal().startswith("What's new, and why: version 0.4.1")
            p.page.click("#mbtns button")
            p.page.reload()
            p.page.wait_for_function("typeof ST === 'object' && ST.version !== undefined")
            time.sleep(1)
            assert p.modal() is None
        finally:
            p.close()
            a.stop()


def test_W3_recovery_code_shown_once_when_turned_on(page):
    p = page()
    p.page.click("[aria-label=Settings]")
    p.page.wait_for_selector("#syMain", state="attached")
    p.page.click("label.sw:has(#syMain)")
    p.page.wait_for_selector("#modal", state="visible", timeout=5000)
    assert p.modal().startswith("Sync2Stuff is on. Save your recovery code now:")
    p.page.click("#mbtns button:has-text('Done')")
    p.app.wait()
    p.page.click("label.sw:has(#syMain)")                  # off ("Yes"), then on again: no second reminder
    p.page.click("#mbtns button:has-text('Yes')")
    time.sleep(0.5)
    p.page.click("label.sw:has(#syMain)")
    time.sleep(2.5)
    assert p.modal() is None


def test_W2_watch_chip_follows_usb(page):
    p = page()
    p.app.api._attached = True
    p.page.wait_for_function("document.querySelector('#watch').innerText.includes('Watch')", timeout=3000)
    assert "connected" in p.page.inner_text("#watch") and "No watch" not in p.page.inner_text("#watch")
    p.app.api._attached = False
    p.page.wait_for_function("document.querySelector('#watch').innerText.includes('No watch')", timeout=3000)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
