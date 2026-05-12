"""Phase 1 orchestrator — scrape top 5 SC users + their Top 10 Films into SQLite.

Usage:
    python main.py             # scrape top 5 (default)
    python main.py --limit 10  # scrape top 10
    python main.py --headless  # headless browser (default: visible)
"""

from __future__ import annotations

import argparse
import sys
import time

from playwright.sync_api import sync_playwright

import db
import scraper


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="SensCritique Phase 1 scraper")
    p.add_argument(
        "--limit", type=int, default=5,
        help="How many top users to scrape (default: 5)",
    )
    p.add_argument(
        "--headless", action="store_true",
        help="Run browser in headless mode (default: visible window)",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    print(f"[init] limit={args.limit}, headless={args.headless}")
    print("[init] initialising DB schema...")
    db.init_db()

    start = time.time()
    n_users_stored = 0
    n_movies_stored = 0

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=args.headless)
        try:
            with db.get_conn() as conn:
                for username, followers, list_url, films in (
                    scraper.iter_top_users_with_films(browser, limit=args.limit)
                ):
                    if not films:
                        print(f"  [skip] {username} returned 0 films from {list_url}")
                        continue
                    user_id = db.upsert_user(conn, username, followers)
                    db.replace_user_movies(conn, user_id, films)
                    n_users_stored += 1
                    n_movies_stored += len(films)
                    print(f"  [db] stored user_id={user_id} with {len(films)} films")
        finally:
            browser.close()

    elapsed = time.time() - start
    with db.get_conn() as conn:
        users_total, movies_total = db.count_rows(conn)

    print()
    print("=" * 60)
    print(f"Done in {elapsed:.1f}s")
    print(f"This run: {n_users_stored} users / {n_movies_stored} movies stored")
    print(f"DB total: {users_total} users / {movies_total} movies")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
