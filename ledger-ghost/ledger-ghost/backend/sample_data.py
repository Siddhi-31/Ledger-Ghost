"""Deterministic, realistic sample statement: subscriptions, a price hike, noise and income."""
from __future__ import annotations

import random
from datetime import date, timedelta

from .detector import add_months

# (description template, amount by age (0 = newest), days ago of newest charge, months per step, count)
SUBSCRIPTIONS = [
    ("NETFLIX.COM 866-579-7172 CA", lambda i: 17.99 if i < 4 else 15.49, 9, 1, 15),
    ("SPOTIFY*P{code}", lambda i: 11.99, 17, 1, 15),
    ("ADOBE CREATIVE CLOUD", lambda i: 64.99 if i < 1 else 59.99, 5, 1, 15),
    ("APPLE.COM/BILL", lambda i: 2.99, 23, 1, 15),
    ("GITHUB COPILOT", lambda i: 10.00, 12, 1, 15),
    ("CLIMB GYM #2231", lambda i: 49.00, 110, 1, 8),          # stopped charging
    ("AMAZON PRIME*MEMBERSHIP", lambda i: 139.00, 52, 12, 2),  # yearly
    ("NAMECHEAP.COM", lambda i: 13.98, 70, 12, 2),             # yearly
    ("ALLSTATE INSURANCE", lambda i: 86.40, 38, 3, 5),         # quarterly
]


def generate_transactions(end: date | None = None) -> list[tuple[date, str, float]]:
    end = end or date.today()
    rnd = random.Random(42)
    rows: list[tuple[date, str, float]] = []

    for tmpl, amount, ago, step, count in SUBSCRIPTIONS:
        newest = end - timedelta(days=ago)
        for i in range(count):
            desc = tmpl.format(code="".join(rnd.choices("A3C9F1D", k=6)))
            rows.append((add_months(newest, -step * i), desc, -amount(i)))

    start = end - timedelta(days=460)
    for n in range(461):                      # everyday noise that must NOT be flagged
        d = start + timedelta(days=n)
        if rnd.random() < 0.30:
            rows.append((d, f"WHOLE FOODS MKT #{rnd.randint(1000, 9999)}", -round(rnd.uniform(28, 140), 2)))
        if rnd.random() < 0.22:
            rows.append((d, "BLUE BOTTLE COFFEE", -round(rnd.uniform(4, 9), 2)))
        if rnd.random() < 0.10:
            rows.append((d, f"UBER *TRIP {rnd.randint(100, 999)}", -round(rnd.uniform(8, 38), 2)))
        if n % 14 == 0:
            rows.append((d, "PAYROLL ACME CORP", 3200.00))   # income is ignored
    return sorted(rows, key=lambda r: r[0])


def sample_csv(end: date | None = None) -> str:
    lines = ["Date,Description,Amount"]
    for d, desc, amt in generate_transactions(end):
        lines.append(f'{d.isoformat()},"{desc}",{amt:.2f}')
    return "\n".join(lines) + "\n"
