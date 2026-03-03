# USATT Rating History Graph

Extracts your tournament rating history from the [USATT JustGo portal](https://usatt.justgo.com) and generates an interactive graph of your rating over time.

Currently the USATT JustGo app doesn't provide a graph of your rating history over time. This is fun project to try to generate that graph that we all loved from the old SimplyComplete version of the USATT ratings.

Of course, if the USATT site changes with a future version, this code may stop working and may need to be updated.

## Output

For each player you look up, the tool creates two files:

- **`<player-slug>_rating_history.csv`** — tournament date, name, and rating for every tournament found
- **`<player-slug>_rating_history.html`** — interactive line chart (open in any browser); hover over each point to see the tournament name, date, and rating

## Requirements

- Python 3.9+
- A valid USATT membership account on [usatt.justgo.com](https://usatt.justgo.com)

## Setup

**1. Clone or download this repository.**

**2. Create and activate a virtual environment:**

```bash
python3 -m venv .venv
source .venv/bin/activate   # macOS / Linux
.venv\Scripts\activate      # Windows
```

**3. Install dependencies:**

```bash
pip install -r requirements.txt
playwright install chromium
```

**4. Configure your credentials:**

Copy the example env file and fill in your USATT login details:

```bash
cp .env.example .env
```

Edit `.env`:

```
USATT_USERNAME=your_email_or_member_id
USATT_PASSWORD=your_password
```

> The credentials are only used to log in to the USATT portal. They are never stored anywhere beyond your local `.env` file.

## Usage

```bash
.venv/bin/python usatt_rating_graph.py --player "Full Name"
```

Replace `Full Name` with the player's name exactly as registered with USATT.

**Examples:**

```bash
.venv/bin/python usatt_rating_graph.py --player "John Smith"
.venv/bin/python usatt_rating_graph.py --player "John Doe"
```

The script will:

1. Log in to usatt.justgo.com
2. Search for the player by name
3. Scroll through their full tournament history (up to 200 tournaments)
4. Save results to a CSV file
5. Generate an interactive HTML graph

## Example Output

```
Searching for player: 'John Smith'
  ...
  On tournament history for: John Smith

Extracting tournament data with infinite scroll...
  Found 10 tournaments so far...
  Found 20 tournaments so far...
  Found 27 tournaments so far...

Extracted 27 tournament records
Saved 27 rows to john_smith_rating_history.csv
Saved interactive graph to john_smith_rating_history.html
```

Open the `.html` file in any browser to explore the interactive chart.

## Errors

| Message | Cause | Fix |
|---|---|---|
| `USATT_USERNAME and USATT_PASSWORD must be set in .env` | Missing credentials | Create `.env` from `.env.example` |
| `Player 'X' not found` | Name not found in USATT database | Check spelling; use the name as registered with USATT |
| `Login failed` | Wrong credentials or login page changed | Verify your username and password on usatt.justgo.com |
| `No tournament records extracted` | Player found but no rated tournaments | Confirm the player has played rated events |

## Notes

- The tool searches USATT's player database by name. If multiple players share the same name, it will use the first match returned.
- Tournaments are sorted by date in the CSV output.
- The graph title shows the player's most recent rating and their all-time highest rating.
- Runs headlessly (no browser window opens).

## License

MIT — see [LICENSE](LICENSE).
