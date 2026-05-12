"""Playwright-based scraper for SensCritique.

Exposes three functions:
    scrape_top_users(browser, limit) -> [(username, profile_path, followers), ...]
    scrape_top10_list_url(browser, profile_path) -> str | None
    scrape_top10_films(browser, list_url) -> [(title, year_or_None), ...]

Each call uses a fresh browser context with a randomized User-Agent.
Random delays (2-5s) are inserted before each navigation.
"""

from __future__ import annotations

import random
import re
import time
from typing import Iterable

from fake_useragent import UserAgent
from playwright.sync_api import Browser, BrowserContext, Page, TimeoutError as PWTimeout

BASE_URL = "https://www.senscritique.com"
SEARCH_URL = f"{BASE_URL}/searchUser?page=1"

# Min/max delay between page navigations, in seconds.
MIN_DELAY = 2.0
MAX_DELAY = 5.0

# Patterns
FILM_TITLE_RE = re.compile(r"^(.+?)\s+\((\d{4})\)\s*$")
FILM_HREF_RE = re.compile(r"^/film/[^/]+/\d+$")  # excludes /critique/ paths


_ua_pool = UserAgent(platforms=["pc"])  # desktop UAs only


def _random_delay() -> None:
    """Sleep a random 2-5s interval to look human-ish."""
    time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))


def _new_context(browser: Browser) -> BrowserContext:
    """Create a fresh context with a randomized desktop User-Agent."""
    ua = _ua_pool.random
    print(f"  [context] new context with UA: {ua[:60]}...")
    return browser.new_context(user_agent=ua, locale="fr-FR")


def _dismiss_consent(page: Page) -> None:
    """Click the Didomi 'Continue without agreeing' button if it appears."""
    try:
        page.locator(".didomi-continue-without-agreeing").click(timeout=3000)
    except PWTimeout:
        pass
    except Exception:
        pass


def scrape_top_users(
    browser: Browser, limit: int = 5
) -> list[tuple[str, str, int]]:
    """Return the top `limit` users from searchUser?page=1 (sorted by followers).

    Each item is (username, profile_path, followers).
    """
    _random_delay()
    context = _new_context(browser)
    try:
        page = context.new_page()
        print(f"  [GET] {SEARCH_URL}")
        page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=30000)
        _dismiss_consent(page)

        # Wait for the user cards to mount
        page.locator("[data-testid='member-overview']").first.wait_for(
            state="visible", timeout=15000
        )
        # Small settling delay so all `limit` cards are rendered
        page.wait_for_timeout(1500)

        cards = page.locator("[data-testid='member-overview']")
        n = min(limit, cards.count())
        results: list[tuple[str, str, int]] = []
        for i in range(n):
            card = cards.nth(i)
            link = card.locator("[data-testid='username'] a").first
            profile_path = link.get_attribute("href") or ""
            # Use the URL slug as the canonical username — it's the true
            # unique identifier on SC (display names can collide).
            username = profile_path.lstrip("/")
            followers_text = (
                card.locator("[data-testid='icon-number'] p")
                .first.text_content()
                or "0"
            )
            try:
                followers = int(followers_text.replace(" ", "").replace(",", ""))
            except ValueError:
                followers = 0
            results.append((username, profile_path, followers))
        return results
    finally:
        context.close()


def scrape_top10_list_url(browser: Browser, profile_path: str) -> str | None:
    """Visit a user profile and return their Top 10 Films list URL, or None.

    The profile page is heavy and the TOPS 10 section is lazy-rendered as you
    scroll. We give it generous time + scroll the page to trigger rendering.
    """
    _random_delay()
    context = _new_context(browser)
    try:
        page = context.new_page()
        url = f"{BASE_URL}{profile_path}"
        print(f"  [GET] {url}")
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        _dismiss_consent(page)
        page.wait_for_timeout(3000)

        # Scroll down in chunks until height stops growing — triggers
        # lazy-rendering of the TOPS 10 section.
        prev_height = 0
        for _ in range(15):
            page.evaluate("window.scrollBy(0, 800)")
            page.wait_for_timeout(600)
            height = page.evaluate("document.body.scrollHeight")
            if height == prev_height:
                break
            prev_height = height
        # Final settling time
        page.wait_for_timeout(2000)

        # Wait up to 8s for the link to appear in the DOM
        link = page.locator("a[href*='liste/top_10_films']").first
        try:
            link.wait_for(state="attached", timeout=8000)
            href = link.get_attribute("href")
        except PWTimeout:
            return None
        if not href:
            return None
        if href.startswith("/"):
            href = f"{BASE_URL}{href}"
        return href
    finally:
        context.close()


def scrape_top10_films(
    browser: Browser, list_url: str
) -> list[tuple[str, int | None]]:
    """Scrape all film entries from a Top 10 Films list page.

    Returns a list of (title, year). Year is int or None if unparseable.
    """
    _random_delay()
    context = _new_context(browser)
    try:
        page = context.new_page()
        print(f"  [GET] {list_url}")
        page.goto(list_url, wait_until="domcontentloaded", timeout=30000)
        _dismiss_consent(page)
        page.wait_for_timeout(2500)

        # Each film appears twice in the DOM: once as a poster/image anchor
        # (empty text) and once as a title anchor (text="Title (YYYY)"). We
        # want the latter — skip empty-text entries *before* deduping by href.
        raw = page.eval_on_selector_all(
            "a[href*='/film/']",
            """els => els.map(a => ({
                href: new URL(a.href).pathname,
                text: a.textContent.trim()
            }))"""
        )
        films: list[tuple[str, int | None]] = []
        seen: set[str] = set()
        for item in raw:
            href = item["href"]
            text = item["text"]
            if not text:
                continue
            if not FILM_HREF_RE.match(href):
                continue
            if href in seen:
                continue
            m = FILM_TITLE_RE.match(text)
            if not m:
                # Skip entries without a (YYYY) suffix — these come from
                # related-films widgets, not the Top 10 list itself.
                continue
            seen.add(href)
            title = m.group(1).strip()
            year = int(m.group(2))
            if title:
                films.append((title, year))
            if len(films) >= 10:
                break  # safety cap — a Top 10 should never exceed 10
        return films
    finally:
        context.close()


def iter_top_users_with_films(
    browser: Browser, limit: int = 5
) -> Iterable[tuple[str, int, str, list[tuple[str, int | None]]]]:
    """Generator: yield (username, followers, list_url, films) for each top user.

    Users without a top_10_films list are skipped (not yielded).
    """
    users = scrape_top_users(browser, limit=limit)
    print(f"  [info] {len(users)} top users picked up")

    for username, profile_path, followers in users:
        print(f"\n--- User: {username} ({followers} followers) ---")
        list_url = scrape_top10_list_url(browser, profile_path)
        if not list_url:
            print(f"  [skip] {username} has no Top 10 Films list")
            continue
        films = scrape_top10_films(browser, list_url)
        print(f"  [ok] {len(films)} films scraped from {list_url}")
        yield username, followers, list_url, films
