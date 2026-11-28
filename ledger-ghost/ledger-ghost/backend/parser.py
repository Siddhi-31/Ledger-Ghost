"""Bank-CSV parsing: flexible headers, date formats and amount conventions."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime


class ParseError(ValueError):
    """Raised when a file cannot be understood. The message is user-facing."""


@dataclass(frozen=True)
class Txn:
    date: date
    description: str
    amount: float  # always positive: money that left the account


DATE_FORMATS = (
    "%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%m-%d-%Y", "%Y/%m/%d",
    "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%d-%b-%Y", "%d-%b-%y",
    "%d/%m/%y", "%m/%d/%y",
)
DAY_MONTH_PAIRS = {"%d/%m/%Y": "%m/%d/%Y", "%d-%m-%Y": "%m-%d-%Y", "%d/%m/%y": "%m/%d/%y"}
DATE_H = {"date", "transaction date", "txn date", "posted date", "posting date", "value date"}
DESC_H = {"description", "details", "merchant", "narration", "payee", "name", "memo",
          "particulars", "transaction details"}
AMOUNT_H = {"amount", "amt", "transaction amount"}
DEBIT_H = {"debit", "withdrawal", "withdrawals", "debit amount", "money out"}
CREDIT_H = {"credit", "deposit", "deposits", "credit amount", "money in"}


def _find(header: list[str], names: set[str]) -> int | None:
    for i, h in enumerate(header):
        if re.sub(r"\s+", " ", h.strip().lower()) in names:
            return i
    return None


def parse_amount(raw: str) -> float | None:
    """'$1,234.50' -> 1234.5, '(12.00)' -> -12.0, '45.00 DR' -> -45.0. None if blank/invalid."""
    s = (raw or "").strip()
    if not s:
        return None
    neg = s.startswith("(") and s.endswith(")")
    if re.search(r"\bDR$", s, re.I):
        neg = True
    s = re.sub(r"(?i)\b(CR|DR)$", "", s)
    s = re.sub(r"[^\d.\-+]", "", s.replace(",", ""))
    if s.startswith("-"):
        neg = True
    try:
        value = abs(float(s.lstrip("+-")))
    except ValueError:
        return None
    return -value if neg else value


def _clean_date(v: str) -> str:
    return re.sub(r"[ T]\d{1,2}:\d{2}.*$", "", v.strip())


def _parses(values: list[str], fmt: str) -> int:
    ok = 0
    for v in values:
        try:
            datetime.strptime(v, fmt)
            ok += 1
        except ValueError:
            pass
    return ok


def _detect_date_format(values: list[str]) -> tuple[str, bool]:
    """Pick the format that parses the most values; ties go to day-first.
    Returns (format, ambiguous) where ambiguous means day/month order was a guess."""
    if not values:
        raise ParseError("No readable dates found.")
    scores = [(_parses(values, f), f) for f in DATE_FORMATS]
    best_ok, best = max(scores, key=lambda s: s[0])
    if best_ok < 0.8 * len(values):
        raise ParseError("Couldn't read the dates. Use a format like 2025-03-14 or 14/03/2025.")
    alt = DAY_MONTH_PAIRS.get(best)
    return best, bool(alt and _parses(values, alt) == best_ok)


def parse_csv(text: str) -> tuple[list[Txn], list[str]]:
    """Return (spending transactions, warnings). Credits/income are ignored."""
    text = text.lstrip("\ufeff")
    if not text.strip():
        raise ParseError("The file is empty.")
    delim = max(",;\t|", key=text[:4096].count)
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delim) if any(c.strip() for c in r)]

    cols, header_at = None, 0
    for hi, row in enumerate(rows[:15]):
        d, ds = _find(row, DATE_H), _find(row, DESC_H)
        a, db = _find(row, AMOUNT_H), _find(row, DEBIT_H)
        if d is not None and ds is not None and (a is not None or db is not None):
            cols, header_at = (d, ds, a, db), hi
            break
    if cols is None:
        raise ParseError("Couldn't find the columns. Expected headers like Date, Description and "
                         "Amount (or Debit/Credit).")
    d_i, ds_i, a_i, db_i = cols
    need = max(i for i in cols if i is not None)

    raw, skipped = [], 0
    for row in rows[header_at + 1:]:
        if len(row) <= need or not row[d_i].strip() or not row[ds_i].strip():
            skipped += 1
            continue
        if a_i is not None:
            amt = parse_amount(row[a_i])
        else:  # separate Debit / Credit columns: only debits are spending
            debit = parse_amount(row[db_i])
            amt = -abs(debit) if debit else None
        if amt is None:
            skipped += 1
            continue
        raw.append((_clean_date(row[d_i]), row[ds_i].strip(), amt))

    fmt, ambiguous = _detect_date_format([r[0] for r in raw])
    warnings = []
    if ambiguous:
        warnings.append("Dates could be day/month or month/day; they were read as day/month.")
    # Signed amounts: negatives are spending. If nothing is negative, positives are spending.
    has_neg = any(a < 0 for _, _, a in raw)
    txns = []
    for ds_, desc, amt in raw:
        spend = -amt if amt < 0 else (None if has_neg else amt)
        if not spend:
            continue
        try:
            txns.append(Txn(datetime.strptime(ds_, fmt).date(), desc, round(spend, 2)))
        except ValueError:
            skipped += 1
    if skipped:
        warnings.append(f"Skipped {skipped} row(s) that were blank or unreadable.")
    if not txns:
        raise ParseError("No spending transactions found in this file.")
    return txns, warnings
