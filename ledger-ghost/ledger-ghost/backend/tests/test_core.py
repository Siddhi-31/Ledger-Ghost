from datetime import date, timedelta

import pytest

from backend.detector import add_months, analyze, normalize_merchant
from backend.parser import ParseError, parse_amount, parse_csv
from backend.sample_data import sample_csv
from backend.parser import Txn

END = date(2026, 6, 15)


def monthly(desc, amounts, last=date(2026, 6, 10)):
    """Oldest-first list of monthly charges ending on `last`."""
    n = len(amounts)
    return [Txn(add_months(last, -(n - 1 - i)), desc, a) for i, a in enumerate(amounts)]


def test_normalize_merchant():
    assert normalize_merchant("NETFLIX.COM 866-579-7172 CA") == "NETFLIX"
    assert normalize_merchant("SPOTIFY*P3A8C1") == "SPOTIFY"
    assert normalize_merchant("SQ *BLUE BOTTLE COFFEE") == "BLUE BOTTLE"
    assert normalize_merchant("WHOLE FOODS MKT #1234") == "WHOLE FOODS"
    assert normalize_merchant("12345") == "12345"


def test_add_months_clamps_day():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 11, 30), 3) == date(2027, 2, 28)


def test_detects_monthly_and_forecasts():
    r = analyze(monthly("GYM", [30.0] * 6) + [Txn(END, "OTHER", 5.0)])
    sub = r["subscriptions"][0]
    assert (sub["cycle"], sub["status"], sub["amount"]) == ("monthly", "active", 30.0)
    assert sub["annual_cost"] == 360.0
    assert all(f["merchant"] == "Gym" for f in r["forecast"])
    assert 1 <= len(r["forecast"]) <= 3


def test_price_hike_flagged_with_impact():
    r = analyze(monthly("STREAM", [10.0, 10.0, 10.0, 10.0, 12.0, 12.0]) + [Txn(END, "X", 1.0)])
    hike = r["subscriptions"][0]["price_hike"]
    assert hike["old"] == 10.0 and hike["new"] == 12.0 and hike["pct"] == 20.0
    assert hike["extra_per_year"] == 24.0


def test_small_change_is_not_a_hike():
    r = analyze(monthly("STREAM", [10.0, 10.0, 10.0, 10.3]))
    assert r["subscriptions"][0]["price_hike"] is None


def test_yearly_needs_two_charges_and_is_found():
    last = date(2026, 4, 1)
    r = analyze([Txn(last - timedelta(days=365), "DOMAIN", 14.0), Txn(last, "DOMAIN", 14.0), Txn(END, "Z", 1)])
    assert r["subscriptions"][0]["cycle"] == "yearly"


def test_irregular_spending_is_ignored():
    days = [0, 3, 11, 40, 41, 90, 100, 150]
    r = analyze([Txn(END - timedelta(days=d), "WHOLE FOODS", 20 + d % 7 * 9) for d in days])
    assert r["subscriptions"] == []


def test_stopped_subscription_not_in_cost_or_forecast():
    r = analyze(monthly("OLDGYM", [40.0] * 5, last=date(2026, 1, 5)) + [Txn(END, "X", 1.0)])
    sub = r["subscriptions"][0]
    assert sub["status"] == "stopped" and sub["next_charge"] is None
    assert r["summary"]["annual_cost"] == 0 and r["forecast"] == []


def test_sample_data_end_to_end():
    txns, _ = parse_csv(sample_csv(END))
    r = analyze(txns)
    found = {s["merchant"]: s for s in r["subscriptions"]}
    for name in ("Netflix", "Spotify", "Adobe Creative", "Github Copilot", "Amazon Prime",
                 "Namecheap", "Allstate Insurance", "Apple Bill", "Climb Gym"):
        assert name in found, name
    assert found["Climb Gym"]["status"] == "stopped"
    assert found["Netflix"]["price_hike"]["pct"] == pytest.approx(16.1, abs=0.1)
    assert not any(n in found for n in ("Whole Foods", "Blue Bottle", "Uber", "Payroll Acme"))
    assert r["summary"]["price_hikes"] == 2


def test_parse_amount_variants():
    assert parse_amount("$1,234.50") == 1234.5
    assert parse_amount("(12.00)") == -12.0
    assert parse_amount("45.00 DR") == -45.0
    assert parse_amount("abc") is None and parse_amount("") is None


def test_parse_debit_credit_columns_and_semicolons():
    text = "Txn Date;Narration;Withdrawal;Deposit\n05/03/2026;GYM;30.00;\n06/03/2026;SALARY;;900\n"
    txns, _ = parse_csv(text)
    assert len(txns) == 1 and txns[0].amount == 30.0 and txns[0].date == date(2026, 3, 5)


def test_positive_only_amounts_are_spending():
    txns, _ = parse_csv("Date,Description,Amount\n2026-01-01,A,10\n2026-01-02,B,5\n")
    assert [t.amount for t in txns] == [10.0, 5.0]


def test_parse_errors_are_friendly():
    for bad in ("", "foo,bar\n1,2\n", "Date,Description,Amount\nnot-a-date,X,5\n"):
        with pytest.raises(ParseError):
            parse_csv(bad)
