# USATT Rating Graph — Project Instructions

## Code Style

- **Linter**: flake8 with `.flake8` config (`max-line-length = 100`, `max-complexity = 12`)
- Run `flake8` via `.venv/bin/flake8 usatt_rating_graph.py` before finishing any code change
- All code must be PEP 8 compliant and pass flake8 clean (zero warnings)

## Python Environment

- Virtual environment: `.venv/` — always use `.venv/bin/python` and `.venv/bin/flake8`
- Dependencies: `playwright`, `pandas`, `matplotlib`, `python-dotenv`, `plotly`
- Install: `pip install -r requirements.txt && playwright install chromium`

## Credentials

- Store in `.env` (not committed): `USATT_USERNAME` and `USATT_PASSWORD`
- No personal information (names, player IDs) hardcoded in source

## Usage

```
.venv/bin/python usatt_rating_graph.py --player "Full Name"
```

Outputs: `<slug>_rating_history.csv` and `<slug>_rating_history.html` (interactive Plotly graph)

## Architecture Notes

- **JustGo SPA**: Angular outer frame wraps an inner React iframe; use `window.location.href =` for all navigation (not `page.goto()`)
- **Frame access**: `get_content_frame(page)` re-fetches the live inner frame by URL on every call to avoid detachment errors
- **Search**: The Players tab search is live-filtered — fill the search box without pressing Enter, then poll until the player's name appears in body text below the `PLAYER LIST` heading
- **Data extraction**: No `<table>` elements; parse `document.body.innerText` from the React grid using the date pattern `^\d{1,2} \w{3} \d{4}$` as record anchors
- **Infinite scroll**: Scroll both the main page and all `overflow: scroll/auto` containers in the inner frame
- **Player validation**: After navigating to a profile, verify the resolved display name contains at least one word from the search term (`_validate_player_match`)
- **Chromium flags required**: `--disable-web-security --allow-running-insecure-content` (needed for the inner React frame to call the REST API cross-origin)

## Key Constraints

- `MAX_ROWS = 200` — scroll limit per player
- Graph title format: `USATT Rating History — {Name} (Most Recent: {X} Highest: {Y})`
- No screenshots generated during normal runs
