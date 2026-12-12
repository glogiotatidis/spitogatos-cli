"""Optional Playwright bootstrap for the Imperva `reese84` cookie.

Lazy-imported: read commands never require Playwright. Only
`spitogatos session bootstrap` uses this module. The cookie is earned
by a real Chromium; it is never read from the user's other browsers.
"""

from __future__ import annotations

import time
from typing import Optional


class BrowserUnavailable(RuntimeError):
    """Playwright (or its Chromium) is not installed."""


def bootstrap_cookie(
    base_url: str,
    *,
    timeout: float = 60.0,
    headed: bool = False,
) -> Optional[str]:
    """Open the homepage in Chromium until Imperva sets `reese84`.

    Returns the cookie value, or None if the challenge did not clear
    within `timeout` seconds (the IP may be flagged; wait and retry).
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise BrowserUnavailable(
            "Playwright is not installed; run: pip install '.[browser]' "
            "&& playwright install chromium"
        ) from exc

    deadline = time.monotonic() + timeout
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(headless=not headed)
        except Exception as exc:
            raise BrowserUnavailable(
                f"Chromium launch failed ({exc}); run: playwright install chromium"
            ) from exc
        try:
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/149.0.0.0 Safari/537.36"
                )
            )
            page = context.new_page()
            page.goto(base_url + "/", wait_until="domcontentloaded", timeout=45000)
            while time.monotonic() < deadline:
                for cookie in context.cookies(base_url):
                    if cookie.get("name") == "reese84" and cookie.get("value"):
                        return str(cookie["value"])
                time.sleep(1.5)
            return None
        finally:
            browser.close()
