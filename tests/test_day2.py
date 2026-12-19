"""Run with python -m pytest -q tests/test_day2.py from BankSphere."""

import csv
import json
from datetime import datetime
from decimal import Decimal

import pyarrow.parquet as pq
import pytest

from ingestion import day2_profile as app


def test_year_variants():
    assert [app.fiscal_year(x) for x in (2025, "2024-25  ", datetime(2025, 3, 31))] == [2025] * 3
    with pytest.raises(ValueError):
        app.fiscal_year("2024-26")


def test_missing_markers_and_numeric_zero():
    assert app.measure("-") == (None, "dash")
    assert app.measure("..") == (None, "double_dot")
    assert app.measure(" ") == app.measure(None) == (None, "blank")
    assert app.measure(0) == (0, "number")
    assert app.measure(-12.5) == (Decimal("-12.5"), "number")
    with pytest.raises(ValueError):
        app.measure(1.1, integer=True)


def test_duplicate_identities_and_conflicts():
    spec = {"table": "example", "columns": {"amount": ["Amount"]}}
    first = {
        "row_type": "bank",
        "fy_end_year": 2025,
        "bank_name": "Example",
        "amount": 0,
        "excel_row": 8,
    }
    rows = [first, dict(first, excel_row=9), dict(first, excel_row=10, amount=1)]
    assert [flag[-1] for flag in app.duplicates(spec, rows)] == [True, False]


def test_two_header_rows_and_merged_year():
    spec = {
        "table": "example",
        "workbook": "sample.xlsx",
        "sheet": "A",
        "year_cell": "B1",
        "first_row": 3,
        "header_rows": [1, 2],
        "columns": {"gross": ["Loans", "Gross"]},
    }
    rows = [
        [None, "Year", "Bank", "Loans"],
        [None, None, None, "Gross"],
        [None, 2025, "Example*", 2],
        [None, None, "Another", "-"],
        [None, None, "FOREIGN BANKS", 2],
        [None, "See Notes on Tables", None, None],
    ]
    records, skips, stats = app.extract(spec, rows)
    assert [r["fy_end_year"] for r in records] == [2025] * 3
    assert records[0]["source_label"] == "Example*" and records[0]["bank_name"] == "Example"
    assert records[2]["row_type"] == "group_total" and len(skips) == 1
    assert stats["gross"]["dash"] == 1
    rows[1][-1] = "Net"
    with pytest.raises(ValueError, match="header changed"):
        app.extract(spec, rows)


def test_all_layouts():
    specs = json.loads(app.CONFIG.read_text(encoding="utf-8"))
    assert len({s["workbook"] for s in specs}) == 13
    assert len(specs) == len({s["table"] for s in specs}) == 16
    assert sum(len(s["columns"]) for s in specs) == 280


@pytest.fixture
def exported():
    if not (app.DATA / "excel").exists() and not app.OUTPUT.exists():
        pytest.skip("Local RBI data is excluded from the repository")
    assert (app.OUTPUT / "assets.parquet").exists(), "Run python ingestion/day2_profile.py first"
    return app.OUTPUT


def test_exported_snapshot(exported):
    files = sorted(exported.glob("*.parquet"))
    assert len(files) == 16
    assert sum(pq.read_metadata(p).num_rows for p in files) == 27819
    with (app.REPORT / "sheet_summary.csv").open(encoding="utf-8") as f:
        stats = list(csv.DictReader(f))
    assert len(stats) == 16
    for row in stats:
        assert int(row["rows"]) == sum(
            int(row[t]) for t in ("banks", "group_ratios", "group_totals")
        )
        assert int(row["duplicate_keys"]) == 0
    assert set(pq.read_table(exported / "group_ratios.parquet")["row_type"].to_pylist()) == {
        "group_ratio"
    }


def test_bank_of_baroda(exported):
    def read_value(table, field):
        t = pq.read_table(
            exported / f"{table}.parquet",
            columns=[field],
            filters=[("bank_name", "=", "BANK OF BARODA"), ("fy_end_year", "=", 2025)],
        )
        assert t.num_rows == 1
        return t[field][0].as_py()

    earned = read_value("earnings", "interest_earned_cr")
    paid = read_value("expenses", "interest_expended_cr")
    assert (
        earned - paid == read_value("expenses", "net_interest_income_cr") == Decimal("45658.6756")
    )
    advances = read_value("assets", "advances_cr")
    deposits = read_value("liabilities_from_2020", "deposits_cr")
    assert round(advances * 100 / deposits, 6) == read_value(
        "bank_ratios", "credit_deposit_ratio_pct"
    )


def test_reference_measures(exported, tmp_path):
    assert app.compare_reference(exported, tmp_path) == (1866, 0)
    with (tmp_path / "reference_check.csv").open(encoding="utf-8") as f:
        stats = list(csv.DictReader(f))
    assert len(stats) == 17
    assert sum(int(r["numeric_matches"]) for r in stats) == 30577
    assert sum(int(r["both_missing"]) for r in stats) == 1145
