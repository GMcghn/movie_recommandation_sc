# Concepts — Phase 1

Reference notes for the concepts used in the scraping + DB phase.

---

## 1. What is collaborative filtering?

A recommendation technique that uses **patterns across many users** rather than analysing the items themselves (no genre tags, no NLP on plot summaries, no actor metadata).

Two main flavours:

| Flavour | Idea | Example |
|---|---|---|
| **User-based** | Find users similar to you → recommend what *they* liked | "People who watch what you watch also like X" |
| **Item-based** | Find items similar to the one you like → recommend those | "People who like Item A also like Item B" — **this is our approach** |

Our recommender is item-based: for an input film, we look at every user's Top 10 list, find lists that contain the input film, count how often each other film appears in those same lists, and rank by that count.

**Why this works on senscritique data specifically:** a "Top 10" is a strong, curated signal — much more reliable than a 1–5 star rating. If two films keep showing up together in users' best-of-all-time lists, that's meaningful overlap.

---

## 2. Why Playwright and not `requests` + `BeautifulSoup`?

The classic Python web-scraping stack is `requests` (fetch HTML) + `BeautifulSoup` (parse it). It's fast, light, and perfect — when the page returns useful HTML.

But SensCritique is a **Single-Page Application (SPA)** built with React. The initial HTML server response is roughly:

```html
<div id="__next"></div>
<script src="bundle.js"></script>
```

The actual user list, film titles, follower counts — none of that exists until **JavaScript executes in the browser** and fetches data from internal APIs. `requests` only fetches the raw response and stops; it never runs JS. So `BeautifulSoup` would see an empty `<div>`.

We need a real browser to:
1. Execute the JavaScript bundle
2. Wait for XHR/fetch requests to complete
3. Wait for the DOM to be populated
4. Then read the elements

That's what **Playwright** does — it controls a real Chromium instance and exposes a Python API to interact with it.

### Comparison: browser automation tools

| Tool | Status | Notes |
|---|---|---|
| **Selenium** | Mature, widespread | Older API, more verbose, slower auto-wait behaviour. The previous failed notebook used Selenium |
| **Playwright** | Modern (Microsoft, 2020) | Built-in auto-wait, async-first, faster, cleaner API. **Our choice** |
| **Puppeteer** | Modern (Google) | Node.js only — no first-class Python support |
| **undetected-chromedriver** | Selenium wrapper | Patches the Chrome driver to evade common bot-detection signals (`navigator.webdriver`, etc.). **Escalation path if Playwright gets blocked** |

---

## 3. Why a "visible" browser for the first run?

Playwright can run in two modes:

| Mode | What you see | When to use |
|---|---|---|
| `headless=True` | Nothing — runs invisibly in the background | Production / scheduled jobs |
| `headless=False` | A real Chromium window pops up and you watch it click around | **Learning, debugging, building selectors** |

For Phase 1 we'll use `headless=False`. Reasons:
- You can **watch** the consent popup show up and confirm it's being dismissed.
- If a selector is wrong, you can see *what page state* the browser was in when it failed.
- It builds intuition: "ah, the page loads in 2 stages, that's why my selector missed it."

Once everything works, flip to `headless=True` for speed.

---

## 4. Why random delays + User-Agent rotation?

Anti-bot systems look at two main signals from the **network layer** (before any JS-level fingerprinting):

| Signal | Bot pattern | What we do |
|---|---|---|
| Request rate | Robotic — exact 1s between requests, or no delay at all | Random 2–5s delay |
| `User-Agent` header | Always the same → looks like one client hammering the server | Rotate per request, pulling from a pool of real browser UAs |

These won't defeat serious anti-bot (Cloudflare, Akamai with JS-fingerprinting). But SensCritique appears to use only basic protection, and being a polite scraper is also a courtesy — we don't want to overload their servers.

If we still get blocked, the escalation is **`undetected-chromedriver`**, which patches deeper browser-level fingerprints (`navigator.webdriver`, Chrome runtime hints, etc.).

---

## 5. Why SQLite for the POC?

| Database | Setup cost | Concurrency | Best for |
|---|---|---|---|
| **SQLite** | None — built into Python | Single-writer | POCs, local scripts, embedded apps — **our case** |
| **PostgreSQL** | Run a server, manage users, etc. | Multi-writer | Production web apps |
| **DuckDB** | None | Single-writer | Analytics on local files |

SQLite is just a file. `sqlite3` is in the Python standard library — zero install. We can poke at the DB with any GUI (DB Browser for SQLite, DBeaver, VSCode extensions). When we outgrow it, the SQL we write will mostly carry over to Postgres.

---

## 6. Why a virtual environment (venv)?

A Python venv is an isolated folder containing its own Python interpreter and `site-packages` directory. When you `pip install playwright` inside it, the package lands inside the venv — *not* in the system Python.

| Without venv | With venv |
|---|---|
| Every project shares one global Python | Each project has its own deps |
| Version conflicts between projects | No conflicts — each venv is independent |
| Hard to share a project with someone else | `pip freeze > requirements.txt` is enough to reproduce |

The activation script just prepends the venv's `Scripts/` to `PATH` so `python` and `pip` point at the venv's binaries instead of the system ones.

---

## 7. Database schema rationale

```sql
users  (id, username, followers)
movies (id, user_id, title, year)
```

**Why no separate junction table** like `user_top10(user_id, movie_id)`?

A normalized schema would dedup movies (one row per unique movie) and use a junction table for the many-to-many. That's more "correct" academically but adds complexity:
- You need to look up "does this movie already exist?" before each insert
- Two slightly different titles ("The Godfather" vs "Le Parrain") become a dedup nightmare

For the POC we **denormalize**: each user's top-10 entry is its own row in `movies`. Duplicates are fine. The recommendation query later just does:

```sql
SELECT title, year, COUNT(*) AS popularity
FROM movies
WHERE user_id IN (
    SELECT user_id FROM movies WHERE title = ? AND year = ?
)
GROUP BY title, year
ORDER BY popularity DESC;
```

Simple. Will revisit when we move to PostgreSQL.
