import pytest
from app import AUTH_COOKIE, LEGACY_AUTH_COOKIE, app, create_session, get_db
from tests.conftest import seed_staff


@pytest.fixture
def client(local_portal_database):
    with app.test_client() as client:
        yield client


def test_staff_logout_get_clears_cookies_and_redirects(client):
    """Test GET /staff/logout clears auth cookies and redirects to /staff/login."""
    client.set_cookie("dbert_auth", "test-token-12345")
    client.set_cookie("dbert_session", "test-token-12345")
    with client.session_transaction() as sess:
        sess["staff_id"] = 1
        sess["staff_email"] = "staff@dbert.test"
        sess["staff_name"] = "Test Staff"

    resp = client.get("/staff/logout", follow_redirects=False)
    assert resp.status_code == 302
    assert "/staff/login" in resp.headers.get("Location", "")

    assert client.get_cookie(AUTH_COOKIE) is None
    assert client.get_cookie(LEGACY_AUTH_COOKIE) is None
    with client.session_transaction() as sess:
        assert {"staff_id", "staff_email", "staff_name"}.isdisjoint(sess)


@pytest.mark.parametrize("cookie_name", [AUTH_COOKIE, LEGACY_AUTH_COOKIE])
def test_staff_logout_invalidates_database_session(client, local_portal_database, cookie_name):
    """Test /staff/logout deletes token from user_sessions table."""
    email = "staff@dbert.test"
    seed_staff(local_portal_database, email=email)
    token = create_session(email, "staff")
    other_device = create_session(email, "staff")

    # Confirm token is inserted
    with get_db() as conn:
        row = conn.execute("SELECT 1 FROM user_sessions WHERE session_token = ?", (token,)).fetchone()
        assert row is not None

    # Call logout with cookie set
    client.set_cookie(cookie_name, token)
    assert client.get("/staff/login").headers["Location"] == "/staff/dashboard"
    resp = client.get("/staff/logout", follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/staff/login"

    # Verify session is deleted from user_sessions
    with get_db() as conn:
        row = conn.execute("SELECT 1 FROM user_sessions WHERE session_token = ?", (token,)).fetchone()
        assert row is None
        assert conn.execute("SELECT 1 FROM user_sessions WHERE session_token = ?", (other_device,)).fetchone()

    client.set_cookie(cookie_name, token)
    denied = client.get("/staff/dashboard")
    assert denied.status_code == 302
    assert denied.headers["Location"] == "/staff/login"


def test_staff_dashboard_redirects_unauthenticated(client):
    """Test unauthenticated request to /staff/dashboard redirects to /staff/login."""
    resp = client.get("/staff/dashboard", follow_redirects=False)
    assert resp.status_code == 302
    assert "/staff/login" in resp.headers.get("Location", "")
