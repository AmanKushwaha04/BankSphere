# Day 9 | Release checks

Run these checks for the FY ending 2005–2025 snapshot. Keep the local report, workspace audit and interactive checks separate. Each catches a different failure.

## 1. Check the repository and local extracts

Run from the BankSphere project root with the existing virtual environment active.

```bash
python -m pytest -q
git status --short --branch
git ls-files -- data/raw/ data/parquet/ data/processed/ .env .venv/
```

Expect 14 tests to pass with all inputs present. A source-free checkout skips five integration tests. The last command should list no tracked data or environment files. Check unexpected paths before staging. If the Parquet folder is incomplete, confirm the matching raw inputs and run the [Day 2 procedure](day2.md).

The [annual baseline](reports/day9_kpis.csv) contains aggregate results from the saved Overview SQL on the project's Gold snapshot. Local tests recompute them from the Day 2 assets, liabilities, profit allocation and NPA extracts with decimal arithmetic. Empty cells represent unavailable comparisons. The baseline is a regression check, not an independent RBI publication. Review source changes before revising expected values.

## 2. Check the on-demand job

In Jobs & Pipelines open **BankSphere_RBI_Pipeline**. If a run is active, wait for that run. Otherwise choose **Run now** once. Record its run ID privately. For the same snapshot, expect 16 reused Bronze tables, 15 reused Silver tables and four reused Gold tables. The job recreates the project views. Wait for all three tasks to succeed.

Import [BankSphere_Day9.ipynb](../databricks/validation/BankSphere_Day9.ipynb) into the BankSphere workspace folder, select serverless compute and run all cells. The notebook reads the latest job status at the start and end. Compare its run ID with the one you recorded. It reads the existing Gold tables and the four dashboard SQL queries included in this release. It does not fetch a live copy of the dashboard definition.

| Step | What must pass | First thing to inspect if it fails |
|---|---|---|
| A | Latest run and each task succeeded | Check run ID and first failing task. A blocked child may be waiting for its parent. |
| B | 35 table counts, Bronze audit columns and liabilities layout boundary | Compare each named table with the [source summary](reports/day2/sheet_summary.csv). |
| C | 1,866 keys, dimension joins, 53 expected review rows and 21 annual totals | Review the unmatched labels and eligibility rules below. |
| D | Dashboard totals, 105 lender ranks, trends and two bank samples | Compare the saved dashboard SQL, FY filter and the baseline. |

The final output should be `DAY 9 PASS | 35 tables | 21 FYs | 4 dashboard datasets`. A failed check should be investigated before refreshing any tables. Keep the original input, job history and error text available.

## 3. Check the published dashboard

| Page | Action | Expected result |
|---|---|---|
| Overview | Select FY 2023–24 | Profit ₹3,49,603.06 crore, YoY 32.82%, C/D 78.90%, NPA change −15.84%, Axis Bank fifth |
| Overview | Select FY 2024–25 | Profit ₹4,01,179.56 crore, YoY 14.75%, C/D 79.26%, NPA change −10.17%, PNB fifth |
| Trends | Inspect the annual profit chart | 2005–2025, with profit below zero for 2018 and 2019 |
| Bank detail | Choose SBI and then HDFC Bank | FY ending 2025 profit switches from ₹70,900.63 to ₹67,347.36 crore |

Select one FY and one bank on the corresponding pages. A compact display of 401.18K crore rounds the 2025 profit. Restore FY 2024–25 and SBI after checking. A screenshot alone cannot verify a filter transition.

## 4. Investigate a difference

```sql
SELECT dataset, side, COUNT(*) AS entries
FROM workspace.banksphere_gold.v_join_review
GROUP BY dataset, side
ORDER BY dataset, side
```

Liabilities contribute 10 comparison entries, employees four, capital adequacy four, sensitive sectors 18 and NPA movement 17. A single label may appear in several comparisons. Keep a documented name mapping before combining labels. Day 4 treats the reserve field absent from the newer liabilities layout as a structural null.

```sql
SELECT fy_end_year, cd_status, COUNT(*) AS labels
FROM workspace.banksphere_gold.fact_bank_year
WHERE fy_end_year IN (2024, 2025)
GROUP BY fy_end_year, cd_status
ORDER BY fy_end_year, cd_status
```

Only rows with reported advances and positive matched deposits enter the credit–deposit ratio. Sum the eligible amounts first. Gross NPA comparisons require the same bank label and non-null balances in consecutive years. Reported advances use all labels that supplied advances, even when a C/D comparison is unavailable.

## 5. Prepare the repository

Use a clean source notebook with cleared outputs. Review staged files and avoid including downloads, credentials, workspace links or raw extracts. The three images in this repository show dashboard content only. Keep the dashboard JSON and the four queries in the validation notebook aligned if you change a dataset.

Suggested GitHub description

> Indian banking analytics with RBI data, PySpark, Delta Lake, Databricks Jobs, SQL and Databricks AI/BI dashboards for FY ending 2005–2025.
