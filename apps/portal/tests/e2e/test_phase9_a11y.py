import threading

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Page, expect
from werkzeug.serving import make_server


@pytest.fixture(scope="module")
def live_server_url(local_portal_database):
    from app import app

    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


@pytest.fixture(autouse=True)
def local_browser_requests(page, live_server_url):
    page.route("**/*", lambda route: route.continue_()
               if route.request.url.startswith(live_server_url + "/") else route.abort())


def test_a11y_homepage(page: Page, live_server_url):
    page.goto(live_server_url + "/")
    # Audit the rendered text after the staggered GSAP entrance has finished.
    page.evaluate("document.fonts.ready")
    for selector in (".hero-badge", ".hero h1", ".hero-sub", ".hero-cta-row",
                     ".hero-stat-badge", ".hero-visual-wrap"):
        # The four statistics enter in sequence after the buttons.
        targets = page.locator(selector)
        expect(targets.first).to_be_attached()
        for element in targets.all():
            expect(element).to_have_css("opacity", "1")
    results = Axe().run(page)
    violations = results.response.get("violations", [])
    assert not violations, [(v["id"], [(n["target"], n["failureSummary"]) for n in v["nodes"]])
                            for v in violations]


def test_a11y_admin_login(page: Page, live_server_url):
    page.goto(live_server_url + "/admin-login")
    page.wait_for_timeout(1000)
    results = Axe().run(page)
    violations = results.response.get("violations", [])
    assert len(violations) == 0, f"Found {len(violations)} accessibility violations on /admin-login"

def test_a11y_courses_catalog(page: Page, live_server_url):
    page.goto(live_server_url + "/courses")
    page.wait_for_timeout(1000)
    results = Axe().run(page)
    violations = results.response.get("violations", [])
    assert len(violations) == 0, f"Found {len(violations)} accessibility violations on /courses"
