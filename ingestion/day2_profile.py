"""Extract and profile the 16 BankSphere sheets. Run from the project root."""

import csv
import json
import re
import warnings
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

import pyarrow as pa
import pyarrow.parquet as pq
from openpyxl import load_workbook
from openpyxl.utils import coordinate_to_tuple, get_column_letter

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/raw"
CONFIG = ROOT / "config/rbi_day2.json"
OUTPUT = ROOT / "data/parquet/day2"
REPORT = ROOT / "docs/reports/day2"
GROUPS = {
    "STATE BANK OF INDIA AND ITS ASSOCIATES",
    "NATIONALISED BANKS",
    "PUBLIC SECTOR BANKS",
    "PRIVATE SECTOR BANKS",
    "FOREIGN BANKS",
    "SMALL FINANCE BANKS",
    "PAYMENTS BANKS",
    "ALL SCHEDULED COMMERCIAL BANKS",
}
MARKERS = {"": "blank", "-": "dash", "..": "double_dot"}
NUMBER = pa.decimal128(30, 16)


def text(value):
    return "" if value is None else " ".join(str(value).split())


def fiscal_year(value):
    """Use the March year-end, including for merged cells labelled 2024-25."""
    if isinstance(value, date):
        return value.year
    label = text(value)
    if re.fullmatch(r"20\d{2}", label):
        return int(label)
    m = re.fullmatch(r"(20\d{2})-(\d{2})", label)
    if m and (int(m[1]) + 1) % 100 == int(m[2]):
        return int(m[1]) + 1
    raise ValueError(f"Unrecognised year {value!r}")


def bank_key(label):
    # Retain the original name in source_label, including RBI footnote symbols.
    name = text(label).rstrip("*#").strip()
    return "KBC BANK NV" if name == "KBC BANK N.V." else name


def measure(value, integer=False):
    marker = MARKERS.get(text(value))
    if marker:
        return None, marker
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError(f"Invalid value {value!r}")
    if integer:
        if number != int(number):
            raise ValueError("Non-integer headcount")
        return int(number), "number"
    return number, "number"


def check_header(spec, rows, k):
    """Reject changed layouts before assigning the configured metric names."""
    year_row, _ = coordinate_to_tuple(spec["year_cell"])
    if text(rows[year_row - 1][k]) != "Year":
        raise ValueError(f"Check {spec['table']} year label")
    if len(rows[0]) != k + 2 + len(spec["columns"]):
        raise ValueError(f"Unexpected width in {spec['table']}")
    for j, (field, labels) in enumerate(spec["columns"].items(), k + 2):
        actual = [text(rows[h - 1][j]) for h in spec["header_rows"]]
        if actual != labels:
            raise ValueError(f"{spec['table']} header changed for {field}: {actual}")


def extract(spec, rows):
    table = spec["table"]
    _, col = coordinate_to_tuple(spec["year_cell"])
    k = col - 1
    check_header(spec, rows, k)
    year = None
    out, skipped = [], []
    stats = defaultdict(Counter)
    for n, row in enumerate(rows[spec["first_row"] - 1 :], spec["first_row"]):
        label = text(row[k + 1])
        values = row[k + 2 :]
        if not label and any(text(v) for v in values):
            raise ValueError(f"{table} missing identifier at Excel row {n}")
        if not label or (text(row[k]).startswith("Source") and not any(map(text, values))):
            skipped.append([table, n, "separator_or_note", text(row[k]) or label])
            year = None
            continue
        if text(row[k]):
            year = fiscal_year(row[k])
        if year is None:
            raise ValueError(f"{table} missing year at Excel row {n}")
        name = bank_key(label)
        if table == "group_ratios":
            kind, name = "group_ratio", label
        elif name in GROUPS:
            if not any(map(text, values)):
                skipped.append([table, n, "group_heading", label])
                continue
            kind = "group_total"
        else:
            kind = "bank"
        record = {
            "source_file": spec["workbook"],
            "source_sheet": spec["sheet"],
            "excel_row": n,
            "fy_end_year": year,
            "row_type": kind,
            "source_label": row[k + 1],
        }
        record["ratio_name" if table == "group_ratios" else "bank_name"] = name
        markers = {}
        for field, raw in zip(spec["columns"], values, strict=True):
            value, tag = measure(raw, table == "employees")
            stats[field][tag] += 1
            if tag != "number":
                markers[field] = tag
            elif value == 0:
                stats[field]["zero"] += 1
            record[field] = value
        record["missing_markers"] = json.dumps(markers, separators=(",", ":")) if markers else "{}"
        out.append(record)
    if not out:
        raise ValueError(f"No data in {table}")
    return out, skipped, stats


def to_parquet(spec, records, path):
    fields = []
    for name in records[0]:
        dtype = pa.string()
        if name in ("fy_end_year", "excel_row"):
            dtype = pa.int32()
        elif name in spec["columns"]:
            dtype = pa.int64() if spec["table"] == "employees" else NUMBER
        fields.append((name, dtype))
    data = pa.Table.from_pylist(records, schema=pa.schema(fields))
    pq.write_table(data, path, compression="snappy")
    restored = pq.read_table(path)
    if not restored.equals(data):
        raise ValueError(f"Parquet verification failed: {path.name}")
    return data


def duplicates(spec, records):
    # Compare within one sheet. Exclude file names and row numbers from identity.
    seen, complete, flags = {}, set(), []
    label = "ratio_name" if spec["table"] == "group_ratios" else "bank_name"
    for r in records:
        key = (r["row_type"], r["fy_end_year"], r[label])
        identity = key + tuple(r[f] for f in spec["columns"])
        if key in seen:
            flags.append([spec["table"], *key, seen[key], r["excel_row"], identity in complete])
        seen.setdefault(key, r["excel_row"])
        complete.add(identity)
    return flags


def write_csv(path, header, records):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header.split())
        writer.writerows(records)


def compare_reference(folder, report):
    """Compare the 17 reference measures without using them for extraction."""
    with (DATA / "reference/Bank_Year.csv").open(encoding="utf-8-sig", newline="") as f:
        source = csv.DictReader(f)
        fields = source.fieldnames[2:]
        ref = {(int(r["fy_end_year"]), r["bank_name"]): r for r in source}
        if len(ref) != source.line_num - 1 or not ref:
            raise ValueError("Duplicate or missing reference keys")
    found = defaultdict(dict)
    for name in [
        "assets",
        "liabilities_to_2019",
        "liabilities_from_2020",
        "earnings",
        "expenses",
        "npa_movement",
        "profit_allocation",
        "bank_ratios",
    ]:
        tab = pq.read_table(folder / f"{name}.parquet")
        keep = [f for f in fields if f in tab.column_names]
        for r in tab.select(["fy_end_year", "bank_name", "row_type"] + keep).to_pylist():
            if r["row_type"] != "bank":
                continue
            key = (r["fy_end_year"], r["bank_name"])
            for field in keep:
                if field in found[key]:
                    raise ValueError(f"Ambiguous reference match: {key} {field}")
                found[key][field] = r[field]
    errors, comparison = [], []
    base = {k for k, r in found.items() if "advances_cr" in r}
    for k in sorted(base ^ set(ref)):
        errors.append(
            [
                *k,
                "bank_year",
                "present" if k in ref else "absent",
                "present" if k in base else "absent",
            ]
        )
    for field in fields:
        matches = blanks = different = 0
        if not any(field in r for r in found.values()):
            raise ValueError(f"No source for {field}")
        for key, item in ref.items():
            expected = Decimal(item[field]) if item[field] else None
            actual = found.get(key, {}).get(field)
            if actual != expected:
                errors.append([*key, field, expected, actual])
                different += 1
            elif actual is None:
                blanks += 1
            else:
                matches += 1
        comparison.append([field, matches, blanks, different])
    write_csv(
        report / "reference_check.csv", "field numeric_matches both_missing mismatches", comparison
    )
    write_csv(report / "reference_differences.csv", "year bank field expected actual", errors)
    return len(ref), len(errors)


def run(folder, report):
    layouts = json.loads(CONFIG.read_text(encoding="utf-8"))
    by_file = defaultdict(dict)
    for spec in layouts:
        by_file[spec["workbook"]][spec["sheet"]] = spec
    summary, columns, issues, skips = [], [], [], []
    for filename, mapping in by_file.items():
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Workbook contains no default style.*")
            wb = load_workbook(DATA / "excel" / filename, read_only=True, data_only=True)
        try:
            if set(wb.sheetnames) != set(mapping):
                raise ValueError(f"Unexpected worksheet list in {filename}")
            for sheet in wb.worksheets:
                spec = mapping[sheet.title]
                name = spec["table"]
                records, skipped, stats = extract(spec, list(sheet.values))
                skips.extend(skipped)
                flags = duplicates(spec, records)
                issues.extend(flags)
                tab = to_parquet(spec, records, folder / f"{name}.parquet")
                counts = Counter(r["row_type"] for r in records)
                years = [r["fy_end_year"] for r in records]
                totals = sum(stats.values(), Counter())
                summary.append(
                    [
                        name,
                        filename,
                        sheet.title,
                        spec["year_cell"],
                        spec["first_row"],
                        min(years),
                        max(years),
                        len(records),
                        counts["bank"],
                        counts["group_total"],
                        counts["group_ratio"],
                        len(skipped),
                        totals["blank"],
                        totals["dash"],
                        totals["double_dot"],
                        totals["zero"],
                        len(flags),
                        sum(x[-1] for x in flags),
                    ]
                )
                k = coordinate_to_tuple(spec["year_cell"])[1]
                for j, (field, labels) in enumerate(spec["columns"].items(), k + 2):
                    stat = stats[field]
                    col = tab[field]
                    columns.append(
                        [
                            name,
                            get_column_letter(j),
                            " / ".join(filter(None, labels)),
                            field,
                            str(col.type),
                            len(col),
                            stat["number"],
                            stat["zero"],
                            stat["blank"],
                            stat["dash"],
                            stat["double_dot"],
                            col.null_count,
                            round(100 * col.null_count / len(col), 2),
                        ]
                    )
                print(f"{name:26} {len(records):5} rows | {min(years)}-{max(years)}")
        finally:
            wb.close()
    write_csv(
        report / "sheet_summary.csv",
        "table file sheet year_cell first_row min_year max_year rows banks group_totals group_ratios "
        "skipped_after_start blank dash double_dot zero duplicate_keys duplicate_rows",
        summary,
    )
    write_csv(
        report / "column_profile.csv",
        "table excel_column header field parquet_type rows numeric zero blank dash double_dot nulls null_pct",
        columns,
    )
    write_csv(
        report / "duplicate_keys.csv",
        "table type year label first_row repeated_row same_values",
        issues,
    )
    write_csv(report / "excluded_rows.csv", "table excel_row reason label", skips)
    ref, differences = compare_reference(folder, report)
    print(
        f"Workbooks: {len(by_file)} | Parquet files verified: {len(summary)} | Records: {sum(s[7] for s in summary)}"
    )
    print(f"Duplicate keys: {len(issues)} | Reference rows: {ref} | Differences: {differences}")
    return len(issues) + differences


def main():
    # Finish all reads and checks in temporary directories before refreshing outputs.
    OUTPUT.mkdir(parents=True, exist_ok=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as p, TemporaryDirectory(dir=REPORT) as q:
        issues = run(Path(p), Path(q))
        for stage in [Path(p), Path(q)]:
            for file in stage.iterdir():
                file.replace(stage.parent / file.name)
    if issues:
        raise SystemExit(
            "Review duplicate_keys.csv and reference_differences.csv before proceeding."
        )
    print("Day 2 checks passed. See docs/reports/day2/.")


if __name__ == "__main__":
    main()
