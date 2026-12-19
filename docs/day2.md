# BankSphere | Day 2

The pipeline reads 13 RBI workbooks, verifies their headers and writes one Parquet file per worksheet. It uses the reference CSV only after extraction. No Databricks connection is needed.

## Run from the BankSphere root

```bash
source .venv/bin/activate
python ingestion/day2_profile.py
python -m pytest -q tests/test_day2.py
```

Use the Day 1 virtual environment with openpyxl, pyarrow and pytest. Keep the 13 original Excel workbooks in `data/raw/excel/` and the comparison file in `data/raw/reference/Bank_Year.csv`. Re-running refreshes the named Day 2 outputs. It leaves the original files and Day 1 reports untouched.

## Read the results

| Location | What it tells you |
|---|---|
| `config/rbi_day2.json` | Verified source headers, first record position and output field names. Column order follows Excel. |
| `data/parquet/day2/` | 16 typed tables. Read files individually because their schemas differ. |
| `docs/reports/day2/sheet_summary.csv` | Years, rows by type, missing markers and duplicates in each table |
| `docs/reports/day2/column_profile.csv` | 280 measures with source labels, types, numeric counts, zeros and null percentages |
| `docs/reports/day2/excluded_rows.csv` | Separators, notes and section headings excluded after the first record |
| `docs/reports/day2/duplicate_keys.csv` | Repeated keys within a table and whether the values also repeat |
| `docs/reports/day2/reference_check.csv` | Numeric matches, missing on both sides and mismatches for each reference measure |
| `docs/reports/day2/reference_differences.csv` | Differences requiring investigation. With this snapshot, only the header remains. |

## What one row means

Across the 16 sheets, 27,819 observations include 25,904 bank-level rows, 1,306 group totals and 609 group-ratio rows. A single bank in one year appears in several tables. Use `row_type = 'bank'` for bank comparisons. Group totals can double-count the same balances. The group-ratio file is wide, with a separate column for each group. It has no bank identifier.

Duplicate checks use year, row type and normalized bank name within each table. For group ratios the ratio label replaces the bank name. A full repeat also has the same numeric values after marker conversion. Keys use whitespace cleanup, removal of trailing footnote marks and a KBC spelling mapping. Historical name changes and mergers still need review. The exported source file, sheet, Excel row and original label let you trace each record.

## What the checks mean

- The year label and the first data row can differ. The extractor checks mapped headers before assigning names. It carries merged years down within a block and converts dates, years and fiscal-year strings to the March end year.
- Financial values are decimal numbers, headcounts are integers. Fields ending in `_cr` use rupees crore, `_pct` use percentage units and `_lakh` use rupees lakh.
- Counts for this snapshot include 746 blank or whitespace cells, 94,012 dashes, 7,678 double dots and 257 numeric zeros. The first three categories become null in numeric columns. The JSON field `missing_markers` preserves the reason by field. Never assume a dash means an actual loss, a zero or a data error.
- Reference checks use the assets-based list of 1,866 bank-year keys and 17 measures. There are 30,577 equal numeric pairs and 1,145 pairs missing on both sides. A match tests consistency with a CSV derived from the same source. Coverage outside those measures requires separate validation.
- Eight tests include header drift, missing values, duplicate keys, counts, and two Bank of Baroda financial checks for FY 2024–25. Five unit tests can run without RBI files. Three integration tests need the local dataset and exported Parquet files.

## Try one calculation

For Bank of Baroda in FY 2024–25, interest earned of ₹121,441.6394 crore less interest expended of ₹75,782.9638 crore gives net interest income of ₹45,658.6756 crore. The last value comes from the expenses sheet and can be verified against the calculation in the test file.

## Git checkpoint

Commit only code, tests, configuration and reports. The Day 1 ignore rules exclude raw and Parquet data.

```bash
git add config/rbi_day2.json ingestion/day2_profile.py tests/test_day2.py docs/day2.md docs/reports/day2/
git diff --cached --stat
git commit -m "Profile RBI workbooks and validate 16 Parquet tables"
git push
git status
```

If the script reports a changed header, inspect the workbook named in the error before editing the mapping. If a test fails, check the report before committing. Counts in the integration tests belong to the 2005–2025 snapshot.
