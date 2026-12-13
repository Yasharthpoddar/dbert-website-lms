"""Reuse the pytest browser driver when the full suite has already started it."""

from contextlib import nullcontext

import pytest
from playwright.sync_api import sync_playwright


def playwright_runtime(request):
    try:
        driver = request.getfixturevalue("playwright")
    except pytest.FixtureLookupError:
        # The standalone verifier also supports Playwright without pytest-playwright.
        return sync_playwright()
    return nullcontext(driver)
