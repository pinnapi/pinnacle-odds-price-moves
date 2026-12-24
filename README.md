# Price moves at a sharp bookmaker: code and data

Code and data for the paper *Price Moves at a Sharp Bookmaker: Evidence from Pinnacle's
Live and Pre-Match Odds* (Ryan Kramer, 2026).

## Contents

| File | What it is |
|---|---|
| `data/scanner-bursts.csv.gz` | Dataset A, the alert log. 2,714,448 rows, 9 to 24 December 2026 (UTC). The paper uses the complete days 13 to 23 December. |
| `data/latency-probe-20261224.ndjson.gz` | Output of the timing probe run on the feed server (section 3.3). |
| `data/latency-ext-20261224.ndjson.gz` | Request timings from one client on the public internet (section 3.3). |
| `recorder.js` | The client that records Dataset B, the tick panel. |
| `latency-probe.js` | The timing probe. |
| `analyze.py` | Generates every number, table and figure of the paper from `data/`. |

### `scanner-bursts.csv.gz`

No header row. One row per burst, that is, per event update that produced at least one alert:

```
timestamp (UTC, ms), feed (live | prematch), sport id, event id, number of alerts
2026-12-09T23:00:37.739Z,live,3,1641935122,68
```

Sport ids: 1 soccer, 2 tennis, 3 basketball, 4 ice hockey, 5 American football, 6 baseball,
7 rugby, 10 volleyball/handball, 11 esports, 12 golf.

## What is not included

The tick recording (Dataset B) is not redistributed, because it consists of the bookmaker's
prices. `recorder.js` produces a recording in the same format; the line formats are described
at the top of that file.

## Running

Recording needs Node 20 or later and an API key for the feed:

```bash
PINNAPI_KEY=... node recorder.js data
```

The analysis needs Python 3.12 with pandas, numpy and matplotlib, and at least one
`data/ticks-*.ndjson.gz` file written by the recorder:

```bash
python analyze.py     # writes paper/gen (numbers, tables) and paper/fig (figures)
```
