"""Recurring-charge detection. No merchant database: timing and amounts only.

Pipeline: normalize merchant -> group -> measure gaps -> match a billing cycle ->
score confidence -> flag price hikes -> forecast.
"""
from __future__ import annotations

import calendar
import re
import statistics
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date, timedelta

from .parser import Txn

# (name, nominal days, tolerance in days, periods per year, calendar months per step)
CYCLES = (
    ("weekly", 7, 1.5, 52, 0),
    ("biweekly", 14, 2.5, 26, 0),
    ("monthly", 30.44, 4.0, 12, 1),
    ("quarterly", 91.31, 7.0, 4, 3),
    ("yearly", 365.25, 12.0, 1, 12),
)
MIN_CHARGES = {"weekly": 4, "biweekly": 3, "monthly": 3, "quarterly": 2, "yearly": 2}
HIKE_THRESHOLD = 0.05   # a step up of more than 5% counts as a price hike
MIN_CONFIDENCE = 0.6
HORIZON_DAYS = 60

_PREFIX = re.compile(r"^(?:POS|DEBIT CARD|CARD|PURCHASE|ACH|ECOM|UPI|SQ|TST|PP|PAYPAL|AUTOPAY|RECURRING)\b[\s*:\-]*")


def normalize_merchant(raw: str) -> str:
    """'NETFLIX.COM 866-579-7172 CA' and 'Netflix.com 0412' both become 'NETFLIX'."""
    s = raw.upper()
    s = re.sub(r"HTTPS?://\S+|WWW\.", " ", s)
    s = re.sub(r"\.(COM|NET|ORG|IN|CO)\b", " ", s)
    for _ in range(2):
        s = _PREFIX.sub("", s.strip())
    s = re.sub(r"\d{1,2}/\d{1,2}(/\d{2,4})?", " ", s)   # embedded dates
    s = re.sub(r"[#*]\S*", " ", s)                      # reference codes: #1234, *A1B2C3
    s = re.sub(r"\b\S*\d\S*\b", " ", s)                 # tokens containing digits
    s = re.sub(r"[^A-Z& ]", " ", s)
    tokens = s.split()
    tokens = [t for i, t in enumerate(tokens) if i == 0 or len(t) > 2][:2]  # drop state codes
    return " ".join(tokens) or raw.strip().upper()[:24]


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + months, 12)
    return date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def _step(d: date, cycle: tuple) -> date:
    _, days, _, _, months = cycle
    return add_months(d, months) if months else d + timedelta(days=round(days))


def _match_cycle(gaps: list[int]) -> tuple | None:
    median = statistics.median(gaps)
    best = min(CYCLES, key=lambda c: abs(c[1] - median))
    return best if abs(best[1] - median) <= best[2] else None


def _latest_hike(amounts: list[float]) -> tuple[float, float, int] | None:
    """Most recent step up of >5% that the later charges stayed at."""
    for i in range(len(amounts) - 1, 0, -1):
        prev, cur = amounts[i - 1], amounts[i]
        if cur > prev * (1 + HIKE_THRESHOLD) and all(abs(a - cur) / cur <= 0.03 for a in amounts[i:]):
            return prev, cur, i
    return None


@dataclass
class Subscription:
    merchant: str
    cycle: str
    amount: float
    annual_cost: float
    confidence: float
    charges: int
    first_seen: str
    last_charge: str
    next_charge: str | None
    status: str                    # "active" | "stopped"
    price_hike: dict | None


def _analyze_group(key: str, charges: list[Txn], as_of: date) -> Subscription | None:
    by_day: dict[date, float] = defaultdict(float)
    for t in charges:                      # same-day duplicates are merged
        by_day[t.date] += t.amount
    series = sorted(by_day.items())
    if len(series) < 2:
        return None
    dates = [d for d, _ in series]
    amounts = [round(a, 2) for _, a in series]
    gaps = [(b - a).days for a, b in zip(dates, dates[1:])]

    cycle = _match_cycle(gaps)
    if cycle is None or len(series) < MIN_CHARGES[cycle[0]]:
        return None
    name, days, tol, periods, _ = cycle

    regularity = sum(abs(g - days) <= tol for g in gaps) / len(gaps)
    med = statistics.median(amounts)
    mad_rel = statistics.mean(abs(a - med) for a in amounts) / med
    stability = max(0.0, 1 - mad_rel * 4)
    count_factor = min(1.0, (len(series) - 1) / 4)
    confidence = 0.45 * regularity + 0.35 * stability + 0.20 * count_factor
    if regularity < 0.6 or stability < 0.5 or confidence < MIN_CONFIDENCE:
        return None

    last_date, last_amount = dates[-1], amounts[-1]
    stopped = (as_of - last_date).days > days * 1.5
    nxt = None
    if not stopped:
        nxt = _step(last_date, cycle)
        while nxt <= as_of:
            nxt = _step(nxt, cycle)

    hike = None
    h = _latest_hike(amounts)
    if h:
        old, new, i = h
        hike = {"old": old, "new": new, "pct": round((new / old - 1) * 100, 1),
                "since": dates[i].isoformat(), "extra_per_year": round((new - old) * periods, 2)}

    return Subscription(
        merchant=key.title(), cycle=name, amount=last_amount,
        annual_cost=round(last_amount * periods, 2), confidence=round(confidence, 2),
        charges=len(series), first_seen=dates[0].isoformat(), last_charge=last_date.isoformat(),
        next_charge=nxt.isoformat() if nxt else None,
        status="stopped" if stopped else "active", price_hike=hike,
    )


def _forecast(subs: list[Subscription], as_of: date, horizon: int) -> list[dict]:
    cycles = {c[0]: c for c in CYCLES}
    end, out = as_of + timedelta(days=horizon), []
    for s in subs:
        if s.status != "active":
            continue
        d = date.fromisoformat(s.next_charge)
        while d <= end:
            out.append({"date": d.isoformat(), "merchant": s.merchant, "amount": s.amount})
            d = _step(d, cycles[s.cycle])
    return sorted(out, key=lambda f: (f["date"], f["merchant"]))


def analyze(txns: list[Txn], horizon: int = HORIZON_DAYS) -> dict:
    if not txns:
        raise ValueError("No transactions to analyze.")
    as_of = max(t.date for t in txns)
    groups: dict[str, list[Txn]] = defaultdict(list)
    for t in txns:
        groups[normalize_merchant(t.description)].append(t)

    subs = [s for k, v in groups.items() if (s := _analyze_group(k, v, as_of))]
    subs.sort(key=lambda s: (s.status != "active", -s.annual_cost))
    active = [s for s in subs if s.status == "active"]
    forecast = _forecast(subs, as_of, horizon)
    annual = round(sum(s.annual_cost for s in active), 2)
    return {
        "as_of": as_of.isoformat(),
        "horizon_days": horizon,
        "summary": {
            "annual_cost": annual,
            "monthly_cost": round(annual / 12, 2),
            "active": len(active),
            "stopped": len(subs) - len(active),
            "price_hikes": sum(1 for s in active if s.price_hike),
            "hike_extra_per_year": round(sum(s.price_hike["extra_per_year"] for s in active if s.price_hike), 2),
            "transactions": len(txns),
            "from": min(t.date for t in txns).isoformat(),
            "forecast_total": round(sum(f["amount"] for f in forecast), 2),
        },
        "subscriptions": [asdict(s) for s in subs],
        "forecast": forecast,
    }
