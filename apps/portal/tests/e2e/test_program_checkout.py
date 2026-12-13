"""Exercise the Fellowship enrollment UI with every network request intercepted."""
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, render_template
from playwright.sync_api import expect

from tests.browser_runtime import playwright_runtime


PORTAL = Path(__file__).resolve().parents[2]
ORIGIN = "https://portal.test"


def test_signed_fellowship_checkout_uses_saved_terms_and_waits_for_server_verification(request):
    app = Flask(__name__, template_folder=str(PORTAL / "templates"))
    app.jinja_env.filters["formatINR"] = lambda value: f"{value:,}"
    with app.test_request_context():
        html = render_template(
            "program.html", paid_amount=1999, SITE_ORIGIN=ORIGIN,
            csp_nonce=lambda: "fixture", csrf_token=lambda: "fixture",
        )
    order_requests = []
    confirmations = []
    fixture_response = {
        "razorpay_order_id": "order_test", "razorpay_payment_id": "pay_test",
        "razorpay_signature": "synthetic-gateway-proof",
    }

    def serve(route):
        url = urlsplit(route.request.url)
        if url.hostname == "checkout.razorpay.com" and url.path == "/v1/checkout.js":
            route.fulfill(content_type="application/javascript", body="""
                window.Razorpay = class {
                    constructor(options) { window.fixtureCheckout = options; }
                    open() { window.fixtureOpened = true; }
                };
            """)
        elif url.hostname != "portal.test":
            route.abort()
        elif url.path == "/program":
            route.fulfill(content_type="text/html; charset=utf-8", body=html)
        elif url.path == "/static/js/payment_gateway.js":
            route.fulfill(content_type="application/javascript", path=PORTAL / "static/js/payment_gateway.js")
        elif url.path == "/intern/me":
            route.fulfill(json={"status": "success", "intern": {}})
        elif url.path == "/upcoming-mondays":
            route.fulfill(json={"mondays": ["2027-01-04"]})
        elif url.path == "/api/payment/config":
            route.fulfill(json={"enabled": True})
        elif url.path == "/api/payment/razorpay/create-order":
            order_requests.append(route.request.post_data_json)
            route.fulfill(json={
                "status": "success", "amount": 199900, "currency": "INR", "key_id": "test",
                "order_id": "order_test",
            })
        elif url.path == "/api/payment/razorpay/verify-payment":
            confirmations.append(route.request.post_data_json)
            if len(confirmations) == 1:
                route.fulfill(status=400, json={"status": "error", "message": "Unconfirmed"})
            else:
                route.fulfill(json={"status": "success", "redirect": "/portal"})
        elif url.path == "/portal":
            route.fulfill(content_type="text/html", body="<h1>My portal</h1>")
        else:
            route.abort()

    with playwright_runtime(request) as playwright:
        browser = playwright.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND"])
        page = browser.new_page(service_workers="block")
        page.route("**/*", serve)
        page.goto(ORIGIN + "/program?domain=Data%20Analyst")
        button = page.locator("#payOnline")
        expect(button).to_be_visible()
        button.click()
        expect(page.locator("#paidErr")).to_contain_text("accept the terms")
        assert order_requests == []
        page.locator("#paidJoining").select_option("2027-01-04")
        page.locator("#paidAgree").check()
        button.click()
        page.wait_for_function("window.fixtureOpened === true")
        assert order_requests == [{
            "product_type": "paid_program", "product_id": None, "domain": "Data Analyst",
            "joining_date": "2027-01-04",
        }]
        assert page.evaluate("window.fixtureCheckout.amount") == 199900
        assert page.evaluate("window.fixtureCheckout.order_id") == "order_test"
        page.evaluate("response => window.fixtureCheckout.handler(response)", fixture_response)
        assert confirmations == [fixture_response]
        assert urlsplit(page.url).path == "/program"
        page.evaluate("response => { void window.fixtureCheckout.handler(response); }", fixture_response)
        expect(page).to_have_url(ORIGIN + "/portal")
        assert confirmations == [fixture_response, fixture_response]
        browser.close()
