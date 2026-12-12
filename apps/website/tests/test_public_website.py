"""Rendered website checks. Point WEB_BASE_URL at the running Next.js server."""

import json
import os
import re
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright


SITE = os.environ.get("WEB_BASE_URL", "http://127.0.0.1:3000").rstrip("/")


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch()
        yield instance
        instance.close()


@pytest.fixture
def page(browser):
    context = browser.new_context(
        base_url=SITE, viewport={"width": 1440, "height": 900}, service_workers="block",
    )
    context.route(
        "**/*",
        lambda route: route.continue_() if urlsplit(route.request.url).netloc == urlsplit(SITE).netloc
        else route.abort(),
    )
    yield context.new_page()
    context.close()


def test_home_and_responsive_navigation(page):
    page.goto("/")
    home = page.get_by_role("navigation", name="Popular destinations")
    expect(home.get_by_role("link", name="Browse courses")).to_have_attribute("href", "/learners/courses")
    expect(home.get_by_role("link", name="Find internships")).to_have_attribute("href", "/internships")
    expect(home.get_by_role("link", name="Verify a certificate")).to_have_attribute("href", "/verify")
    expect(page.get_by_text("100% IP Retained", exact=True).first).to_be_visible()

    header = page.get_by_role("banner").first
    learners = header.get_by_role("button", name="For Learners")
    learners.click()
    expect(header.get_by_role("link", name="Browse all courses")).to_be_visible()
    page.keyboard.press("Escape")
    expect(learners).to_be_focused()
    expect(learners).to_have_attribute("aria-expanded", "false")
    expect(header.get_by_role("link", name="Search website")).to_be_visible()

    page.set_viewport_size({"width": 390, "height": 844})
    menu = header.get_by_role("button", name="Open menu")
    menu.click()
    drawer = page.get_by_role("dialog", name="Menu")
    expect(drawer).to_be_visible()
    hrefs = set(drawer.locator('a[href^="/"]').evaluate_all("(links) => links.map(link => link.pathname)"))
    assert {"/search", "/learners/courses", "/internships"} <= hrefs
    for href in sorted(hrefs):
        response = page.request.head(href)
        assert response.ok, f"{href} returned {response.status}"

    drawer.get_by_role("link", name="Search website").click()
    expect(page.get_by_role("heading", name="Search DBERT")).to_be_visible()
    expect(drawer).to_be_hidden()


def test_search_returns_each_published_course_at_its_canonical_url(page):
    page.goto("/learners/courses")
    catalogue = page.locator('main script[type="application/ld+json"]').first
    records = json.loads(catalogue.text_content())["itemListElement"]
    expected = {urlsplit(row["item"]["url"]).path: row["item"]["name"] for row in records}
    assert expected["/learners/courses/python-automation"] == "Python Automation"
    assert len(expected) == len(records)

    page.goto("/search")
    page.get_by_role("searchbox").fill("course")
    page.get_by_role("button", name="Search", exact=True).click()
    courses = page.locator("main li").filter(has=page.get_by_text("Course", exact=True)).get_by_role("link")
    expect(courses).to_have_count(len(expected))
    results = courses.evaluate_all("(links) => Object.fromEntries(links.map(a => [a.pathname, a.textContent]))")
    assert results == expected
    courses.filter(has_text="Python Automation").click()
    expect(page).to_have_url(SITE + "/learners/courses/python-automation")
    expect(page.get_by_role("heading", level=1)).to_contain_text("Python Automation")


def test_program_prices_and_enrollment_destinations(page):
    page.goto("/pricing")
    programs = [
        ("Launchpad", "₹7,999", "/learners/launchpad"),
        ("Accelerate", "₹4,999", "/learners/accelerate"),
        ("Fellowship", "₹1,999", "/enroll/1999"),
    ]
    for name, price, href in programs:
        card = page.locator(".card").filter(has=page.get_by_role("heading", name=f"DBERT {name}", exact=True))
        expect(card.get_by_text(f"{price} {name} Program", exact=True)).to_be_visible()
        expect(card.get_by_role("link")).to_have_attribute("href", href)
        assert page.request.head(href).ok


def test_first_time_fellowship_enrollment_and_returning_balance_paths(page):
    page.goto("/enroll/1999?domain=Python%20Automation")
    full = page.get_by_role("link", name="Enroll in the ₹1,999 Fellowship")
    expect(full).to_be_visible()
    signed_checkout = urlsplit(full.get_attribute("href"))
    assert (signed_checkout.scheme, signed_checkout.netloc, signed_checkout.path) == (
        "https", "lms.dbert.in", "/program",
    )
    balance = page.get_by_role("link", name="Pay the ₹1,500 balance")
    assert parse_qs(urlsplit(balance.get_attribute("href")).query) == {
        "domain": ["Python Automation"], "payment": ["balance"],
    }
    balance.click()
    expect(page.get_by_text("Pay the ₹1,500 Balance", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name=re.compile("Submit ₹1,500 Balance Claim"))).to_be_visible()


def test_city_internship_tracks_and_blog_stipend_eligibility(page):
    page.goto("/internships/python-automation/remote")
    expect(page.get_by_role("navigation", name="Breadcrumb")).to_be_visible()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Python Automation")
    deposit = page.get_by_role("link", name="Apply on LMS (₹499 Track)").first
    signup = urlsplit(deposit.get_attribute("href"))
    assert (signup.netloc, signup.fragment) == ("lms.dbert.in", "signup")
    assert parse_qs(signup.query) == {"domain": ["python-automation"], "next": ["/internships/python-automation/remote"]}
    full = page.get_by_role("link", name=re.compile("Confirm Fellowship Seat.*₹1,999")).first
    assert urlsplit(full.get_attribute("href")).path == "/enroll/1999"
    expect(page.get_by_role("link", name=re.compile("Browse openings in"))).to_have_attribute(
        "href", "https://lms.dbert.in/internships/python-automation/remote",
    )

    page.goto("/blog/inside-dbert-engineering-sprints-rag-saas-security-qa-ocr-bots")
    expect(page.get_by_role("heading", level=2, name=re.compile("Certificate.*₹5,000 Stipend.*Placement"))).to_be_visible()
    expect(page.get_by_text(re.compile("Unlock ₹5,000.*75 tasks.*approved capstone"))).to_be_visible()
