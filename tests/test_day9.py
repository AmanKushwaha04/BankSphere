"""Regression checks for the 2005–2025 RBI snapshot and the dashboard release."""
import ast
import csv
import json
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path

import pyarrow.parquet as pq
import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/parquet/day2"
REPORTS = ROOT / "docs/reports"
DASH = ROOT / "dashboards/BankSphere_Overview.lvdash.json"
AUDIT = ROOT / "databricks/validation/BankSphere_Day9.ipynb"
YEARS = range(2005, 2026)


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))


def test_snapshot_manifest():
    sheets = records(REPORTS / "day2/sheet_summary.csv")
    specs = json.loads((ROOT / "config/rbi_day2.json").read_text())
    assert len(sheets) == len(specs) == 16
    assert {s["table"] for s in sheets} == {s["table"] for s in specs}
    assert len({s["file"] for s in sheets}) == 13
    assert tuple(sum(int(s[k]) for s in sheets) for k in
                 ("rows", "banks", "group_totals", "group_ratios", "duplicate_keys")) == (
                     27819, 25904, 1306, 609, 0)
    assert not records(REPORTS / "day2/reference_differences.csv")
    assert not records(REPORTS / "day2/duplicate_keys.csv")


def test_dashboard_wiring():
    dashboard = json.loads(DASH.read_text())
    assert [p["displayName"] for p in dashboard["pages"]] == ["Overview", "Trends", "Bank detail"]
    datasets = {d["name"]: "".join(d["queryLines"]) for d in dashboard["datasets"]}
    assert set(datasets) == {"overview", "lenders", "trends", "banks"}
    assert all("workspace.banksphere_gold." in sql for sql in datasets.values())
    audit = json.loads(AUDIT.read_text())
    src = "\n".join("".join(c["source"]) for c in audit["cells"] if c["cell_type"] == "code")
    for sql in datasets.values():
        assert sql in src, "Sync the Day 9 SQL checks after reviewing dashboard query changes"
    counts = Counter()
    for page in dashboard["pages"]:
        for item in page["layout"]:
            w = item["widget"]
            if "spec" not in w:
                continue
            spec = w["spec"]
            kind = spec["widgetType"]
            counts[kind] += 1
            enc = spec["encodings"]
            queries = {q["name"]: q["query"] for q in w["queries"]}
            if kind == "filter-single-select":
                attached = {(queries[f["queryName"]]["datasetName"], f["fieldName"])
                            for f in enc["fields"]}
                expected = ({("overview", "fy_label"), ("lenders", "fy_label")}
                            if w["name"] == "fy" else {("banks", "bank_key")})
                assert attached == expected
                continue
            assert set(queries) == {"main_query"}, w["name"]
            q = queries["main_query"]
            assert q["datasetName"] in datasets
            columns = enc["columns"] if kind == "table" else enc.values()
            assert {c["fieldName"] for c in columns} == {f["name"] for f in q["fields"]}
    assert counts == {"counter": 4, "filter-single-select": 2, "table": 4, "line": 3, "bar": 7}


def test_notebook_sources():
    paths = ["databricks/bronze/BankSphere_Day3.ipynb", "databricks/silver/BankSphere_Day4.ipynb",
             "databricks/gold/BankSphere_Day5.ipynb", "pipelines/BankSphere_Day6.ipynb",
             "sql/analytics/BankSphere_Day7.ipynb", "dashboards/BankSphere_Day8.ipynb", AUDIT]
    for path in paths:
        nb = json.loads((ROOT / path).read_text())
        code = [c for c in nb["cells"] if c["cell_type"] == "code"]
        assert nb["nbformat"] == 4 and code
        for c in code:
            ast.parse("".join(c["source"]), filename=str(path))
            assert not c.get("outputs"), f"Clear saved output before committing {path}"


@pytest.fixture(scope="module")
def extracts():
    if not DATA.exists() and not (ROOT / "data/raw/excel").exists():
        pytest.skip("Source files are excluded from Git. Run Day 2 for local integration checks.")
    sheets = records(REPORTS / "day2/sheet_summary.csv")
    assert {p.stem for p in DATA.glob("*.parquet")} == {s["table"] for s in sheets}
    return sheets


def test_each_parquet_profile(extracts):
    for spec in extracts:
        path = DATA / (spec["table"] + ".parquet")
        label = "ratio_name" if spec["table"] == "group_ratios" else "bank_name"
        data = pq.read_table(path, columns=["fy_end_year", "row_type", label]).to_pydict()
        years = data["fy_end_year"]
        counts = Counter(data["row_type"])
        assert len(years) == int(spec["rows"]), path
        assert (min(years), max(years)) == (int(spec["min_year"]), int(spec["max_year"])), path
        assert counts == Counter(bank=int(spec["banks"]), group_total=int(spec["group_totals"]),
                                 group_ratio=int(spec["group_ratios"])), path
        assert all(data[label]) and len(set(zip(years, data["row_type"], data[label]))) == len(years), path


def amount(x):
    return None if x is None else x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def change(new, old):
    return amount(100 * (new - old) / old) if old is not None and old > 0 else None


def test_yoy_boundaries():
    assert change(Decimal(20), None) is None
    assert change(Decimal(20), Decimal(0)) is None
    assert change(Decimal(20), Decimal(-10)) is None
    assert change(Decimal(-10), Decimal(20)) == -150


def values(dataset, column):
    rows = pq.read_table(DATA / (dataset + ".parquet"), filters=[("row_type", "=", "bank")],
                         columns=["fy_end_year", "bank_name", column]).to_pylist()
    result = {(r["fy_end_year"], " ".join(r["bank_name"].upper().split())): r[column] for r in rows}
    assert len(result) == len(rows), dataset
    return result


def test_all_years_from_parquet(extracts):
    # Compute from Day 2 extracts independently of the Databricks joins and dashboard SQL.
    loans = values("assets", "advances_cr")
    profits = values("profit_allocation", "net_profit_cr")
    npa = values("npa_movement", "gross_npa_closing_cr")
    old = values("liabilities_to_2019", "deposits_cr")
    new = values("liabilities_from_2020", "deposits_cr")
    assert max(y for y, _ in old) == 2019 and min(y for y, _ in new) == 2020
    deposits = old | new
    assert len(loans) == 1866 and len({b for _, b in loans}) == 138
    assert len(loans.keys() - deposits.keys()) == len(deposits.keys() - loans.keys()) == 5
    baseline = records(REPORTS / "day9_kpis.csv")
    assert [int(r["fy_end_year"]) for r in baseline] == list(YEARS)
    last = None
    with localcontext() as ctx:
        ctx.prec = 50
        for y, row in zip(YEARS, baseline):
            keys = [k for k in loans if k[0] == y]
            profit = sum(profits[k] for k in keys)
            reported = [k for k in keys if loans[k] is not None]
            eligible = [k for k in reported if deposits.get(k) is not None and deposits[k] > 0]
            amounts = sorted((loans[k] for k in reported), reverse=True)
            pairs = [(npa[y, b], npa[y-1, b]) for _, b in keys
                     if (y-1, b) in loans and npa.get((y, b)) is not None and npa.get((y-1, b)) is not None]
            computed = {
                "bank_count": len(keys), "profit_cr": amount(profit), "profit_yoy": change(profit, last),
                "cd_banks": len(eligible),
                "cd_pct": amount(100 * sum(loans[k] for k in eligible) / sum(deposits[k] for k in eligible)),
                "top_share": amount(100 * sum(amounts[:5]) / sum(amounts)), "paired_labels": len(pairs),
                "lower_labels": sum(a < b for a, b in pairs) if pairs else None,
                "npa_change": change(sum(a for a, _ in pairs), sum(b for _, b in pairs)) if pairs else None,
            }
            for field, val in computed.items():
                assert val == (Decimal(row[field]) if row[field] else None), (y, field, val, row[field])
            last = profit
