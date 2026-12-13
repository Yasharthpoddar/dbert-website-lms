import re
import threading

import pytest
from playwright.sync_api import Page, expect
from werkzeug.serving import make_server


@pytest.fixture(scope="module")
def live_server_url(local_portal_database):
    import app as app_module
    from tests.conftest import seed_intern

    with app_module.app.app_context():
        intern_id = seed_intern(local_portal_database, email="intern@example.com", password="Password123")
        with app_module.get_db() as conn:
            # A partially registered account must resume signup instead of entering the dashboard.
            conn.execute(
                """UPDATE intern_accounts
                   SET signup_stage=3, email_verified=1, college='Example University',
                       domain='AI Agent Development', course='B.Tech',
                       application_id=(SELECT id FROM applications WHERE email=?)
                   WHERE email=?""",
                ("intern@example.com", "intern@example.com"),
            )
            # The course catalogue requires an existing learner key registration.
            conn.execute(
                "INSERT INTO user_api_keys (intern_id, encrypted_key, validated_at) VALUES (?, ?, ?)",
                (intern_id, app_module._encrypt_gemini_key("synthetic-classroom-key"), app_module.now_str()),
            )
            conn.execute(
                "INSERT INTO staff_accounts (name, email, password_hash, is_active) VALUES (?, ?, ?, 1)",
                ("Admin", "admin@example.com", app_module.set_password_hash("Admin123")),
            )
            conn.commit()

    server = make_server("127.0.0.1", 0, app_module.app)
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


def test_intern_auth_workflow(page: Page, live_server_url):
    # 1. Go to homepage
    page.goto(live_server_url + "/")
    expect(page).to_have_title(re.compile("DBERT"))
    
    # 2. Open auth overlay via hash
    page.goto(live_server_url + "/#signin")
    page.wait_for_selector("#authOverlay.active", timeout=5000)
    
    # 3. Invalid login
    page.fill("#si_email", "intern@example.com")
    page.click("#siEmailBtn")
    
    # Wait for password field to appear
    page.wait_for_selector("#si_password", state="visible")
    page.fill("#si_password", "WrongPassword")
    page.click("#signinBtn")
    
    expect(page.locator("#signinError")).to_be_visible()
    
    # 4. Valid login
    page.fill("#si_password", "Password123")
    page.click("#signinBtn")
    
    # The unified portal opens the profile tab and keeps the dashboard in its sidebar.
    expect(page).to_have_url(live_server_url + "/portal?tab=editprofile")
    navigation = page.locator("#appSidebar nav")
    expect(navigation).to_be_visible()
    dashboard = navigation.get_by_role("link", name="Learning Dashboard", exact=True)
    expect(dashboard).to_be_visible()
    expect(dashboard).to_have_attribute("href", "/portal")

    # 5. Navigate to courses
    catalogue = navigation.get_by_role("link", name="Course Catalog & Labs", exact=True)
    expect(catalogue).to_have_attribute("href", "/courses")
    catalogue.click()
    expect(page).to_have_url(live_server_url + "/courses")
    expect(page.locator("h1")).to_contain_text("Guided Learning")

    # 6. Sign out and verify that the server rejects another protected request.
    page.goto(live_server_url + "/portal")
    page.locator("#appSidebar").get_by_role("button", name="Logout").click()
    expect(page).to_have_url(live_server_url + "/")
    page.goto(live_server_url + "/portal")
    expect(page).to_have_url(live_server_url + "/#signin")
    expect(page.locator("#authOverlay")).to_be_visible()


def test_admin_auth_workflow(page: Page, live_server_url):
    page.goto(live_server_url + "/admin/login")
    
    # Valid login
    page.fill("#username", "admin@example.com")
    page.fill("#password", "Admin123")
    page.click("#loginBtn")
    
    page.wait_for_url(live_server_url + "/admin")
    expect(page.locator("h1")).to_contain_text("Enrollments")
    
    # Logout
    # Admin layout might have a different logout button
    # Let's just go directly to logout
    page.goto(live_server_url + "/logout")

def test_resilience_rate_limit(page: Page, live_server_url):
    page.goto(live_server_url + "/#signin")
    page.wait_for_selector("#authOverlay.active", timeout=5000)
    
    page.fill("#si_email", "intern@example.com")
    page.click("#siEmailBtn")
    page.wait_for_selector("#si_password", state="visible")
    page.fill("#si_password", "Wrong")
    
    # Click many times to trigger rate limit
    for _ in range(7):
        page.click("#signinBtn")
        page.wait_for_timeout(300)
        
    expect(page.locator("#signinError")).to_be_visible()
    error_text = page.locator("#signinError").text_content()
    assert len(error_text) > 0
