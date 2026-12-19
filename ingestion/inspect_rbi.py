"""BankSphere Day 1. Run python ingestion/inspect_rbi.py from the project root."""
import csv
import warnings
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REPORT = ROOT / "docs" / "reports" / "rbi_sheet_inventory.csv"


def inspect_workbook(path):
    # RBI exports may omit the default style. Only suppress that cosmetic warning.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Workbook contains no default style.*")
        workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            # Find the actual Year label. RBI sheets have different header layouts.
            year_cell = ""
            for row in sheet.iter_rows(max_row=20):
                for cell in row:
                    if str(cell.value).strip().casefold() == "year":
                        year_cell = cell.coordinate
                        break
                if year_cell:
                    break
            # Sheet dimensions include headings, blank space, totals and footnotes.
            yield {
                "workbook": path.name,
                "sheet": sheet.title,
                "excel_rows": sheet.max_row,
                "excel_columns": sheet.max_column,
                "year_label_cell": year_cell or "CHECK MANUALLY",
            }
    finally:
        workbook.close()


def main():
    files = sorted(p for p in (RAW / "excel").glob("*.xlsx") if not p.name.startswith("~$"))
    if not files:
        raise SystemExit(f"No Excel files found in {RAW / 'excel'}")
    inventory = [row for path in files for row in inspect_workbook(path)]
    if not inventory:
        raise SystemExit("No worksheets found.")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    with REPORT.open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(inventory[0]))
        writer.writeheader()
        writer.writerows(inventory)

    for item in inventory:
        print("{workbook} | {sheet} | {excel_rows} x {excel_columns} | Year at {year_label_cell}".format(**item))
    print(f"Workbooks: {len(files)} | Worksheets: {len(inventory)}")
    print(f"Report: {REPORT.relative_to(ROOT)}")

    reference = RAW / "reference" / "Bank_Year.csv"
    with reference.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        header = next(reader, [])
        total = 0
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                raise SystemExit(f"Check reference CSV line {reader.line_num}")
            total += 1
    print(f"Reference CSV: {total} rows x {len(header)} columns")
    if (len(files), len(inventory), total, len(header)) != (13, 16, 1866, 19):
        print("Check input counts against the original RBI download.")
    if any(row["year_label_cell"] == "CHECK MANUALLY" for row in inventory):
        print("Check the report for missing Year labels.")


if __name__ == "__main__":
    main()
