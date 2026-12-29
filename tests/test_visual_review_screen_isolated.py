"""Local screen tests; only fabricated observations and an isolated verifier."""

import shutil

import pytest
from tools.visual_review_screen import review_html
import test_visual_review_isolated as support

archive = support.archive


def test_render_contains_no_private_metadata(archive):
    db, witness, _ = archive
    html = review_html(db, None, witness, permitted=lambda: True)
    assert "Resultado físico: abstención." in html
    assert "secret-media" not in html and "secret-pixels" not in html
    assert witness.attempt not in html
    assert "<script src=" not in html and "fetch(" not in html


def test_render_rechecks_before_return(archive):
    db, witness, _ = archive
    n = 0

    def permitted():
        nonlocal n
        n += 1
        return n < 5

    with pytest.raises(PermissionError):
        review_html(db, None, witness, permitted=permitted)
    assert n == 5


@pytest.mark.parametrize("width,height", [(390, 844), (1440, 900)])
def test_chromium_navigation_without_network(archive, width, height):
    pw = pytest.importorskip("playwright.sync_api")
    browser_path = shutil.which("chromium") or shutil.which("google-chrome")
    if not browser_path:
        pytest.skip("Local Chromium is not installed")
    db, witness, _ = archive
    html = review_html(db, None, witness, permitted=lambda: True)
    with pw.sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=browser_path)
        try:
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            requests = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda request: requests.append(request.url))
            page.set_content(html)
            assert "Llamada sin detecciones" in page.locator("#status").inner_text()
            assert page.locator("#prev").is_disabled()
            page.locator("#next").click()
            assert "no hubo llamada" in page.locator("#status").inner_text()
            page.locator("#next").click()
            assert "otras detecciones" in page.locator("#status").inner_text()
            page.locator("#next").click()
            assert page.locator("#grid rect").count() == 1
            assert page.locator("#next").is_disabled()
            assert page.locator("#ns").inner_text() == "9007199374740993"
            page.locator("#seek").focus()
            page.keyboard.press("Home")
            assert page.locator("#prev").is_disabled()
            assert page.locator("#grid rect").count() == 0
            assert page.locator("#spans tr").count() == 1
            assert page.locator("#spans").inner_text().find("EOF") >= 0
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors and not requests
        finally:
            browser.close()
