"""
USATT Rating History Graph
Extracts tournament rating history from usatt.justgo.com and generates an interactive HTML graph.

Usage:
    python usatt_rating_graph.py --player "John Smith"
"""

import argparse
import os
import re
import sys
import time
import pandas as pd
import plotly.graph_objects as go
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

load_dotenv()

USERNAME = os.getenv("USATT_USERNAME")
PASSWORD = os.getenv("USATT_PASSWORD")

LOGIN_URL = "https://usatt.justgo.com"
WORKBENCH_BASE = (
    "https://usatt.justgo.com/Workbench/i/r/Result/"
    "AA8491C6-C0EF-408E-9DE4-D141BCB42637"
)
RANKING_URL = f"{WORKBENCH_BASE}/ranking"

MAX_ROWS = 200

# Date pattern: "3 Jan 2026", "20 Dec 2025", etc.
_DATE_RE = re.compile(r'^\d{1,2} \w{3} \d{4}$')


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------

def login(page):
    print("Navigating to login page...")
    page.goto(LOGIN_URL, wait_until="networkidle")

    for selector in [
        'input[type="email"]', 'input[name="username"]',
        'input[name="email"]', 'input[id="username"]',
        'input[placeholder*="email" i]', 'input[placeholder*="user" i]',
    ]:
        if page.locator(selector).count() > 0:
            page.fill(selector, USERNAME)
            print(f"  Filled username with selector: {selector}")
            break
    else:
        raise RuntimeError("Could not find username/email input field on login page")

    page.get_by_placeholder("Password").fill(PASSWORD)
    print("  Filled password")

    login_btn = page.get_by_role("button", name="Log In")
    if login_btn.count() > 0:
        login_btn.first.click()
        print("  Clicked 'Log In' button via role")
    else:
        page.get_by_placeholder("Password").press("Enter")
        print("  Submitted via Enter key")

    print("Waiting for post-login redirect to Workbench...")
    try:
        page.wait_for_url("**/Workbench/**", timeout=20000)
        print(f"  Login confirmed — URL: {page.url}")
    except PlaywrightTimeoutError:
        page.wait_for_load_state("networkidle", timeout=10000)
        if page.url.rstrip("/") == LOGIN_URL.rstrip("/") or "ReturnUrl" in page.url:
            raise RuntimeError(f"Login failed — still on login page: {page.url}")
        print(f"  Login confirmed (fallback) — URL: {page.url}")
    print(f"  Current URL after login: {page.url}")


# ---------------------------------------------------------------------------
# Frame helpers
# ---------------------------------------------------------------------------

def get_content_frame(page):
    """Return the current inner React content frame (non-detached)."""
    for frame in page.frames:
        if '/Workbench/r/Result/' in frame.url and not frame.is_detached():
            return frame
    return page.main_frame


def frame_body_text(page):
    """Get body innerText from the content frame, re-finding if detached."""
    frame = get_content_frame(page)
    try:
        return frame.evaluate("() => document.body.innerText")
    except Exception:
        time.sleep(1)
        frame = get_content_frame(page)
        return frame.evaluate("() => document.body.innerText")


def spa_goto(page, url, wait_pattern=None, settle=3):
    """Navigate within the JustGo SPA via window.location.href."""
    page.evaluate(f"window.location.href = '{url}'")
    if wait_pattern:
        try:
            page.wait_for_url(wait_pattern, timeout=15000)
        except PlaywrightTimeoutError:
            pass
    page.wait_for_load_state("networkidle", timeout=30000)
    time.sleep(settle)


# ---------------------------------------------------------------------------
# Player search helpers
# ---------------------------------------------------------------------------

def _click_text(page, texts, context=""):
    """Try to click an element with any of the given texts, on main page or inner frame."""
    for search_in in [page, get_content_frame(page)]:
        for text in texts:
            loc = search_in.get_by_text(text, exact=True)
            if loc.count() > 0 and loc.first.is_visible():
                loc.first.click()
                print(f"  Clicked '{text}' ({context})")
                return True
    print(f"  WARNING: Could not find element to click ({context}): {texts}")
    return False


def _fill_search_box(page, player_name):
    """Find the search input on the Players tab and submit the player name."""
    selectors = [
        'input[type="search"]',
        'input[placeholder*="search" i]',
        'input[placeholder*="player" i]',
        'input[placeholder*="name" i]',
        'input[placeholder*="filter" i]',
        'input[type="text"]',
    ]
    for search_in in [get_content_frame(page), page]:
        for selector in selectors:
            loc = search_in.locator(selector)
            if loc.count() > 0 and loc.first.is_visible():
                loc.first.fill(player_name)
                print(f"  Entered player name in search box ({selector})")
                return True
    return False


def _wait_for_search_results(page, player_name, timeout=25):
    """
    Wait for the live-filtered player search results to reflect the entered query.

    After the search box is filled, the React app filters the PLAYER LIST live.
    Polls the body text below the 'PLAYER LIST' heading:
    - If any word (> 2 chars) from `player_name` appears → results loaded, return.
    - If 'of 0' is found → no player matched; raise RuntimeError immediately.

    Raises RuntimeError after the timeout if results never appear.
    """
    search_words = [w for w in player_name.lower().split() if len(w) > 2]

    for _ in range(timeout):
        try:
            body = get_content_frame(page).evaluate("() => document.body.innerText")
            if 'PLAYER LIST' not in body:
                time.sleep(1)
                continue
            after_list = body.split('PLAYER LIST', 1)[1]
            if re.search(r'of[\s\xa0]*0\b', after_list):
                raise RuntimeError(
                    f"Player {player_name!r} not found. "
                    "Check that the name is spelled correctly."
                )
            after_lower = after_list.lower()
            if search_words and all(w in after_lower for w in search_words):
                return
        except RuntimeError:
            raise
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError(
        f"Search timed out waiting for results for {player_name!r}. "
        "Check that the name is spelled correctly."
    )


def _validate_player_match(search_name, resolved_name):
    """
    Verify the resolved profile name relates to the searched name.

    Raises RuntimeError if no word (> 2 chars) from `search_name` appears in
    `resolved_name`, which indicates the search returned a completely unrelated player.
    """
    search_words = [w for w in re.split(r'\W+', search_name.lower()) if len(w) > 2]
    resolved_lower = resolved_name.lower()
    if search_words and not any(w in resolved_lower for w in search_words):
        raise RuntimeError(
            f"Player {search_name!r} not found — "
            f"search returned {resolved_name!r} instead. "
            "Check that the name is spelled correctly."
        )


def _navigate_via_profile_link(page, frame, player_name=""):
    """
    Click the player-profile anchor link whose visible text best matches the
    searched player name. Falls back to the first player-profile link.
    Returns True on success.
    """
    try:
        # Prefer a link whose visible text contains a word from the player name
        search_words = [w for w in player_name.lower().split() if len(w) > 2]
        target_link = None
        target_seg = ""

        all_profile_links = frame.locator("a[href*='player-profile']")
        count = all_profile_links.count()
        if count == 0:
            return False

        for idx in range(count):
            link = all_profile_links.nth(idx)
            text = (link.inner_text() or "").lower()
            href = link.get_attribute("href") or ""
            if search_words and any(w in text for w in search_words):
                seg = href.split('player-profile/')[1].split('/')[0] \
                    if 'player-profile/' in href else ""
                target_link = link
                target_seg = seg
                break

        if target_link is None:
            # Fallback: first player-profile link
            target_link = all_profile_links.first
            href = target_link.get_attribute("href") or ""
            target_seg = href.split('player-profile/')[1].split('/')[0] \
                if 'player-profile/' in href else ""

        print(f"  Clicking player profile link (player id: {target_seg})")
        target_link.click()
        try:
            page.wait_for_url("**/player-profile/**", timeout=15000)
        except PlaywrightTimeoutError:
            pass
        page.wait_for_load_state("networkidle", timeout=20000)
        time.sleep(3)

        # Navigate to tournament tab
        _click_text(page, ["Tournament", "Tournaments"], context="Tournament tab on profile")
        time.sleep(4)
        return True
    except Exception as exc:
        print(f"  WARNING: Could not click player profile link: {exc}")
        return False


def _click_player_card_fallback(page, frame):
    """Fallback: click the first visible player card when no profile link is found."""
    for search_in in [frame, page]:
        for selector in [
            "a",
            "[class*='card'] a",
            "[class*='player']",
            "[class*='item']",
            "div[class] > div > div",
        ]:
            loc = search_in.locator(selector)
            if loc.count() > 0 and loc.first.is_visible():
                loc.first.click()
                print(f"  Clicked first result via fallback ({selector})")
                return True
    return False


def _resolve_display_name(page, fallback_name):
    """Read the player's display name from the profile page body text."""
    skip = {
        "Player Profile", "Overview", "Tournament", "League",
        "Win Loss %", "Tournaments", "Matches", "Wins", "Refresh",
        "PLAYER LIST", "Event", "Players", "Search",
    }
    try:
        body = frame_body_text(page)
        for line in body.split('\n'):
            line = line.strip()
            if (line and len(line.split()) >= 2 and line[0].isupper()
                    and line not in skip
                    and not line.startswith('#')
                    and not line.startswith('USATT')):
                return line
    except Exception:
        pass
    return fallback_name


# ---------------------------------------------------------------------------
# Player search
# ---------------------------------------------------------------------------

def navigate_to_player_by_name(page, player_name):
    """
    Navigate: Ratings → Tournaments tab → Players tab → search → first result
    → Tournament tab. Returns the resolved display name for output file naming.
    """
    print(f"\nSearching for player: {player_name!r}")

    spa_goto(page, RANKING_URL, wait_pattern="**/ranking*", settle=4)
    print(f"  Rankings URL: {page.url}")

    _click_text(page, ["Tournaments", "Tournament"], context="Tournaments sub-tab")
    time.sleep(2)

    _click_text(page, ["Players", "Player"], context="Players sub-tab")
    time.sleep(2)

    if not _fill_search_box(page, player_name):
        raise RuntimeError("Could not find a search box on the Players tab.")
    time.sleep(2)

    _wait_for_search_results(page, player_name)
    frame = get_content_frame(page)

    if not _navigate_via_profile_link(page, frame, player_name):
        if not _click_player_card_fallback(page, frame):
            raise RuntimeError("Could not navigate to player profile.")
        time.sleep(4)
        _click_text(page, ["Tournament", "Tournaments"], context="Tournament tab (fallback)")
        time.sleep(4)

    resolved_name = _resolve_display_name(page, player_name)
    _validate_player_match(player_name, resolved_name)
    print(f"  On tournament history for: {resolved_name}")
    return resolved_name


# ---------------------------------------------------------------------------
# Data extraction (infinite scroll + body text parsing)
# ---------------------------------------------------------------------------

def parse_body_text(text):
    """
    Parse tournament records from the React grid's innerText.

    Block format per tournament:
        <DD Mon YYYY>
        <Tournament Name>
        [<Category>]           optional
        Rating
        <pre_rating or "Unrated">
        <end_rating>           ← post-tournament rating we want
        <change>
        <N> played / won / lost
    """
    records = []
    lines = [ln.strip() for ln in text.split('\n') if ln.strip()]

    i = 0
    while i < len(lines):
        if not _DATE_RE.match(lines[i]):
            i += 1
            continue

        date_str = lines[i]
        i += 1
        if i >= len(lines):
            break

        name = lines[i]
        i += 1

        # Scan up to 6 lines ahead for the "Rating" label
        end_rating = None
        j = i
        while j < len(lines) and j < i + 6:
            if lines[j] == 'Rating':
                j += 1
                # pre_rating — numeric or "Unrated"
                if j < len(lines) and (lines[j].lstrip('-').isdigit() or lines[j] == 'Unrated'):
                    j += 1
                # end_rating
                if j < len(lines) and lines[j].lstrip('-').isdigit():
                    end_rating = int(lines[j])
                    j += 1
                # change — skip
                if j < len(lines) and lines[j].lstrip('-').isdigit():
                    j += 1
                break
            j += 1

        i = j

        if end_rating is not None:
            try:
                date = pd.to_datetime(date_str, format='%d %b %Y')
                records.append({
                    'tournament_date': date,
                    'tournament_name': name,
                    'rating': end_rating,
                })
            except Exception:
                pass

    return records


def _wait_for_initial_data(page):
    """Poll until tournament data appears in the content frame (up to 30 seconds)."""
    for _ in range(30):
        try:
            body_text = frame_body_text(page)
            if "events found" in body_text or _DATE_RE.search(body_text):
                return
        except Exception:
            pass
        time.sleep(1)


def _scroll_frame(page):
    """Scroll the main page and all overflow-scrollable containers in the content frame."""
    try:
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        frame = get_content_frame(page)
        frame.evaluate("""() => {
            window.scrollTo(0, document.body.scrollHeight);
            for (const el of document.querySelectorAll('*')) {
                const ov = window.getComputedStyle(el).overflowY;
                if ((ov === 'scroll' || ov === 'auto') && el.scrollHeight > el.clientHeight) {
                    el.scrollTop = el.scrollHeight;
                }
            }
        }""")
    except Exception:
        pass


def scroll_and_extract(page, max_rows=50):
    """Scroll the inner React iframe to trigger infinite scroll, collecting all tournaments."""
    max_stalls = 6
    last_count = -1
    stall_count = 0

    print("  Waiting for tournament data to appear...")
    _wait_for_initial_data(page)

    while stall_count < max_stalls:
        try:
            body_text = frame_body_text(page)
        except Exception:
            time.sleep(1)
            continue

        records = parse_body_text(body_text)
        current_count = len(records)

        if current_count == last_count:
            stall_count += 1
            print(
                f"  No new data after scroll ({stall_count}/{max_stalls}),"
                f" {current_count} tournaments found"
            )
        else:
            stall_count = 0
            last_count = current_count
            print(f"  Found {current_count} tournaments so far...")

        if current_count >= max_rows:
            print(f"  Reached {max_rows} tournament limit")
            break

        _scroll_frame(page)
        time.sleep(2)

    try:
        records = parse_body_text(frame_body_text(page))
    except Exception:
        records = []
    return records[:max_rows]


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def save_csv(records, path):
    df = pd.DataFrame(records, columns=["tournament_date", "tournament_name", "rating"])
    df.sort_values("tournament_date", inplace=True)
    df.reset_index(drop=True, inplace=True)
    df.to_csv(path, index=False)
    print(f"\nSaved {len(df)} rows to {path}")
    print(df.to_string(index=False))
    return df


def generate_html_graph(df, player_name, html_path):
    """Generate an interactive Plotly HTML graph."""
    hover_text = [
        f"<b>{row.tournament_name}</b><br>"
        f"{row.tournament_date.strftime('%d %b %Y')}<br>"
        f"Rating: <b>{row.rating}</b>"
        for row in df.itertuples()
    ]

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df["tournament_date"],
        y=df["rating"],
        mode="lines+markers",
        line=dict(color="#1f77b4", width=2),
        marker=dict(size=9, color="#1f77b4"),
        hovertemplate="%{customdata}<extra></extra>",
        customdata=hover_text,
    ))

    fig.update_layout(
        title=dict(
            text=(
                f"USATT Rating History — {player_name}"
                f" (Most Recent: {df['rating'].iloc[-1]}"
                f" Highest: {df['rating'].max()})"
            ),
            font=dict(size=18),
        ),
        xaxis=dict(title="Tournament Date", tickformat="%b %Y"),
        yaxis=dict(title="Rating"),
        hovermode="closest",
        plot_bgcolor="white",
        paper_bgcolor="white",
        xaxis_showgrid=True,
        yaxis_showgrid=True,
        xaxis_gridcolor="#e0e0e0",
        yaxis_gridcolor="#e0e0e0",
    )

    fig.write_html(html_path, include_plotlyjs="cdn")
    print(f"Saved interactive graph to {html_path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="USATT rating history scraper")
    parser.add_argument(
        "--player", metavar="NAME", required=True,
        help="Full name of the player to look up (e.g. 'John Smith')."
    )
    args = parser.parse_args()

    if not USERNAME or not PASSWORD:
        print("ERROR: USATT_USERNAME and USATT_PASSWORD must be set in .env")
        sys.exit(1)

    player_name = args.player

    records = []
    resolved_name = ""
    csv_path = ""
    html_path = ""

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--disable-web-security", "--allow-running-insecure-content"]
            )
            context = browser.new_context(viewport={"width": 1280, "height": 900})
            page = context.new_page()

            try:
                login(page)

                resolved_name = navigate_to_player_by_name(page, player_name)
                slug = re.sub(r'[^a-z0-9]+', '_', player_name.lower()).strip('_')

                csv_path = f"{slug}_rating_history.csv"
                html_path = f"{slug}_rating_history.html"

                print(f"\nFrames: {[f.url for f in page.frames if not f.is_detached()]}")
                for frame in page.frames:
                    if '/Workbench/r/Result/' in frame.url:
                        print(f"  Content frame: {frame.url}")

                print("\nExtracting tournament data with infinite scroll...")
                records = scroll_and_extract(page, max_rows=MAX_ROWS)

            finally:
                browser.close()

    except RuntimeError as exc:
        print(f"\nERROR: {exc}")
        sys.exit(1)

    if not records:
        print("\nERROR: No tournament records extracted.")
        sys.exit(1)

    print(f"\nExtracted {len(records)} tournament records")
    df = save_csv(records, csv_path)
    generate_html_graph(df, resolved_name, html_path)


if __name__ == "__main__":
    main()
