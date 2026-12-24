# Price moves at a sharp bookmaker: code and data

Code and data for the paper *Price Moves at a Sharp Bookmaker: Evidence from Pinnacle's
Live and Pre-Match Odds* (Ryan Kramer, 2026).

Paper: https://doi.org/10.5281/zenodo.25610654

## Contents

| File | What it is |
|---|---|
| `data/scanner-bursts.csv.gz` | The alert log. 2,714,448 rows, 9 to 24 December 2026 (UTC). The paper uses the complete days 13 to 23 December. |
| `data/latency-probe-20261224.ndjson.gz` | Output of the timing probe run on the feed server (section 3.3). |
| `data/latency-ext-20261224.ndjson.gz` | Request timings from one client on the public internet (section 3.3). |
| `analyze.py` | Generates every number, the table and the figures of the paper from `data/`. |
| `latency-probe.js` | The timing probe. |
| `recorder.js` | A recorder of individual price changes, written for follow-up work. Not used in the paper. |

### `scanner-bursts.csv.gz`

No header row. One row per burst, that is, per event update that produced at least one alert:

```
timestamp (UTC, ms), feed (live | prematch), sport id, event id, number of alerts
2026-12-09T23:00:37.739Z,live,3,1641935122,68
```

Sport ids: 1 soccer, 2 tennis, 3 basketball, 4 ice hockey, 5 American football, 6 baseball,
7 rugby, 10 volleyball/handball, 11 esports, 12 golf.

## Reproducing the paper

Python 3.12 with pandas, numpy and matplotlib:

```bash
python analyze.py     # writes paper/gen (numbers, table) and paper/fig (figures)
```

With only the files in this repository the script analyses the alert log and the timing
probe, which is everything the paper reports. If `data/` also holds tick recordings made
with `recorder.js`, it adds a tick-level analysis that is not part of the paper.

## Recording price changes

No price recording is distributed here, because it would consist of the bookmaker's prices.
`recorder.js` makes one from the pinnapi API; it needs Node 20 or later and an API key, and
its line formats are described at the top of the file:

```bash
PINNAPI_KEY=... node recorder.js data
```
