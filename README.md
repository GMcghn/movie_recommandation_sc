# Movie Recommendation — SensCritique

A collaborative-filtering movie recommender, built as a learning project.

**Data source:** [senscritique.com](https://www.senscritique.com)
**Recommendation idea:** given an input film, rank others by how often they co-appear in users' Top 10 Films lists.

---

## Status

| Phase | Scope | Status |
|---|---|---|
| 1 | Scrape SensCritique users + their Top 10 Films into SQLite | **In progress** |
| 2 | Build the co-occurrence recommendation algorithm | not started |
| 3 | FastAPI backend exposing the recommender as an HTTP endpoint | not started |
| 4 | Streamlit frontend (POC) | not started |
| 5 | Migrate SQLite → PostgreSQL, Streamlit → React | not started |

---

## Phase 1 — what we're building

A Python script that:

1. Visits `senscritique.com/searchUser?page=1` (users sorted by followers, descending).
2. Picks the **top 5** users.
3. For each one, visits their profile and looks for a "TOPS 10 / FILMS" section.
4. If present, follows the link to their dedicated Top 10 Films list URL (`/liste/top_10_films/<id>`).
5. Scrapes each film's **title** and **year**.
6. Stores everything in a SQLite database.

Users without a Top 10 Films list are skipped silently.

---

## Tech stack (Phase 1)

| Tool | Role | Why this choice |
|---|---|---|
| **Python 3.14.4** | Language | What you've got installed |
| **venv** | Isolated environment | Keeps deps from polluting the system Python |
| **Playwright** | Browser automation | SensCritique is a JS-rendered SPA; raw `requests`/`BeautifulSoup` won't see the user list or film entries — they need a real browser to execute the JS |
| **fake-useragent** | UA rotation | Cheap anti-bot hygiene — sends a different real-world User-Agent string per request |
| **SQLite** (stdlib) | Database | Zero-server, one-file DB — perfect for POC. Will migrate to PostgreSQL later |

---

## Database schema

Two tables, no dedup. The same movie can appear in multiple rows (once per user who has it in their top 10) — the recommendation logic will group by `(title, year)` at query time.

```sql
CREATE TABLE users (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    username  TEXT    NOT NULL UNIQUE,
    followers INTEGER NOT NULL
);

CREATE TABLE movies (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id  INTEGER NOT NULL REFERENCES users(id),
    title    TEXT    NOT NULL,
    year     INTEGER
);
```

The source is fixed (`senscritique`) so it's not modeled as a column for now.

---

## Project layout

```
movie_recommandation_sc/
├── .gitignore
├── README.md
├── requirements.txt
├── docs/
│   └── concepts.md       # Deeper concept explanations
├── db.py                 # SQLite schema + connection helper
├── scraper.py            # Playwright scraping functions
├── main.py               # Orchestrator: scrape → DB
└── senscritique.db       # Created at runtime, gitignored
```

---

## How to run (once setup is done)

```powershell
.\venv\Scripts\Activate.ps1
python main.py
```

---

## Scraping hygiene

- **Random delay 2–5s** between requests
- **Rotating User-Agent** per request
- **Visible browser** (`headless=False`) for the first runs, so we can watch and debug
- If we get blocked (CAPTCHA / IP ban), escalate to `undetected-chromedriver`
