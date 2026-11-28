# 👻 Ledger Ghost

**Find the subscriptions quietly haunting your bank statement.**

Drop in a bank CSV and Ledger Ghost detects recurring charges using only timing and amount patterns (no merchant database), flags silent price hikes, forecasts the next 60 days of charges, and shows your yearly "ghost cost". Everything runs locally and nothing is stored.

<!-- Add screenshots to docs/ and uncomment:
![Dashboard](docs/dashboard.png)
![Forecast calendar](docs/forecast.png)
-->

## Features

- **Recurring-charge detection** from intervals alone: weekly, bi-weekly, monthly, quarterly and yearly cycles.
- **Messy merchant names handled**: `NETFLIX.COM 866-579-7172 CA` and `SPOTIFY*P3A8C1` collapse to one merchant each.
- **Confidence score** per subscription, from timing regularity, amount stability and number of observations.
- **Price-hike alerts**: a sustained step up of more than 5%, with the extra cost per year.
- **60-day forecast calendar** with exact next-charge dates (calendar-aware, so Jan 31 + 1 month is Feb 28).
- **"Stopped charging" list** for patterns that went quiet, which is useful for checking cancellations.
- **Flexible CSV import**: many header names, `;`/tab delimiters, day-first or ISO dates, signed amounts, `(12.00)`, `DR/CR`, separate Debit/Credit columns.
- **Privacy by design**: stateless API, no database, no third-party requests, no CDN.
- Built-in sample statement, currency switcher (USD/INR/EUR/GBP), dark mode, responsive layout.

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.10+, FastAPI, Uvicorn |
| Frontend | Vanilla JS, HTML, CSS (no build step, no dependencies) |
| Tests | pytest, FastAPI TestClient |

## Getting started

```bash
git clone https://github.com/<you>/ledger-ghost.git
cd ledger-ghost
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn backend.main:app --reload
```

Open <http://127.0.0.1:8000> and click **Try sample data**.

Run the tests:

```bash
pip install -r requirements-dev.txt
pytest
```

## How detection works

1. **Normalize** merchant text: strip prefixes (`POS`, `SQ *`), URLs, reference codes, digits and state codes.
2. **Group** transactions by merchant and merge same-day duplicates.
3. **Measure gaps** between charges and match the median to a billing cycle with a tolerance (monthly = 30.4 ± 4 days).
4. **Score** `confidence = 0.45 × regularity + 0.35 × amount stability + 0.20 × observation count`. Candidates need regularity ≥ 0.6, stability ≥ 0.5 and confidence ≥ 0.6.
5. **Flag hikes**: the latest step up of more than 5% that later charges stayed at.
6. **Forecast** forward from the last charge using calendar-aware steps.

Core logic lives in [`backend/detector.py`](backend/detector.py).

## Architecture

```mermaid
flowchart LR
    U[Browser UI<br/>HTML + JS + CSS] -->|POST /api/analyze<br/>CSV file| API[FastAPI<br/>main.py]
    U -->|GET /api/sample| API
    API --> P[parser.py<br/>headers, dates, amounts]
    P --> D[detector.py<br/>normalize, cycle match,<br/>confidence, hikes, forecast]
    S[sample_data.py<br/>synthetic statement] --> P
    D -->|JSON| API
    API -->|JSON| U
```

## API

| Method | Path | Description |
|---|---|---|
| POST | `/api/analyze` | Multipart upload (`file`), max 5 MB. Returns summary, subscriptions and forecast |
| GET | `/api/sample` | Analysis of a generated sample statement |
| GET | `/api/sample.csv` | The sample statement as a CSV download |

Interactive docs are at `/docs`.

## Project structure

```
backend/
  main.py          FastAPI routes + static hosting
  parser.py        CSV parsing and validation
  detector.py      Recurring-charge algorithm
  sample_data.py   Deterministic sample statement
  tests/           pytest suite
frontend/          index.html, styles.css, app.js
```

## Limitations

- Needs enough history: 3 charges for weekly/monthly cycles, 2 for quarterly/yearly.
- Merchants whose descriptions change between charges can be split into separate groups.
- Same-day charges from one merchant are summed, so two plans billed together look like one.
- Skipped months break regularity, which lowers confidence.

## Ideas for next steps

Merchant-category tagging, an iCal export of upcoming charges, a "cancel this" checklist, user-tunable thresholds, and Docker packaging.

## License

[MIT](LICENSE)

## Suggested GitHub topics
//Author: Siddhi 

`fintech` `personal-finance` `subscription-tracker` `fastapi` `python` `pattern-detection` `csv` `data-analysis` `vanilla-js` `privacy-first`
