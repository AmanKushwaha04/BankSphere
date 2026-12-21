# BankSphere | Indian Banking Analytics

BankSphere turns 13 RBI workbooks into a bank-by-year dataset and a three-page Databricks AI/BI dashboard. It covers the 21 financial years ending in March 2005 through March 2025. The project tracks lending concentration, profitability, funding and non-performing assets (NPAs).

**Python · PyArrow · PySpark · Delta Lake · Unity Catalog · Spark SQL · Databricks Jobs · Databricks AI/BI**

[Architecture](#architecture) · [Dashboard](#dashboard) · [Validation guide](docs/day9.md) · [Data dictionary](docs/data_dictionary/rbi_data_dictionary.md) · [Annual results](docs/reports/day9_kpis.csv)

## What changed in FY 2024–25?

| Metric | FY 2023–24 | FY 2024–25 | How to read it |
|---|---:|---:|---|
| Net profit (₹ crore) | 3,49,603.06 | 4,01,179.56 | All reporting bank labels in each year |
| Profit growth | 32.82% | 14.75% | Percentage change from the previous year's total |
| Credit–deposit ratio | 78.90% | 79.26% | Matched advances divided by matched deposits |
| Top five lending share | 54.86% | 54.46% | Five largest reported advances divided by all reported advances |
| Change in gross NPA balance | −15.84% | −10.17% | Each year's comparison uses labels reporting in both adjacent years |

Profit rose by **₹51,576.50 crore** while its growth rate slowed. The two annual totals include 94 and 92 reporting labels respectively. The difference therefore reflects both changes in profit and changes in who reported.

The top five lenders accounted for **54.46%** of reported advances. SBI alone accounted for **21.78%**. Credit–deposit coverage was 85 of 92 labels. For those 85, reported advances amounted to ₹79.26 per ₹100 of deposits.

For gross NPAs, 32 of 58 comparable labels recorded a decline. The combined balance fell 10.17%. The first statistic counts labels equally. The second gives larger balances more influence. These are observations from this snapshot, and they do not establish a cause.

## Dashboard

![Overview for FY 2024–25 showing four indicators, top lenders and their shares](docs/images/overview.png)

[Importable Databricks dashboard](dashboards/BankSphere_Overview.lvdash.json) · [Companion notebook](dashboards/BankSphere_Day8.ipynb)

The dashboard reads four SQL datasets from Gold. The notebook also offers a separate HTML preview and optional CSV export. The published dashboard uses individual data permissions. The images below let readers inspect the report without workspace access.

<details>
<summary><strong>Trends</strong> · Compare annual profit, credit–deposit ratio, advances and deposits</summary>

![Trends for the 21 fiscal years with negative total profit in FY ending 2018 and 2019](docs/images/trends.png)

Annual net profit was negative in FY ending 2018 and 2019. The dashboard leaves growth blank when the prior year's profit is missing or nonpositive.
</details>

<details>
<summary><strong>Bank detail</strong> · Inspect SBI across financial years</summary>

![SBI annual net profit, gross NPA balance, advances and deposits](docs/images/bank-detail.png)

SBI's reported gross NPA balance peaked in FY ending 2018 in this series. Compare the same label over time and check for breaks before interpreting a change.
</details>

## Architecture

![BankSphere processing stages, data stores and outputs](docs/architecture/banksphere.svg)

| Stage | Implementation | What it produces |
|---|---|---|
| Inspect and extract | [Inspection](ingestion/inspect_rbi.py) · [Ingestion](ingestion/day2_profile.py) | 16 typed Parquet files and [profiling reports](docs/reports/day2/) |
| Bronze | [Day 3](databricks/bronze/BankSphere_Day3.ipynb) | 16 managed Delta tables with source and load metadata |
| Silver | [Day 4](databricks/silver/BankSphere_Day4.ipynb) | 15 tables, bank and group views, and a queue of unmatched keys |
| Gold | [Day 5](databricks/gold/BankSphere_Day5.ipynb) | Bank and fiscal year dimensions, bank-year facts, annual KPIs and two views |
| Orchestration | [Day 6](pipelines/BankSphere_Day6.ipynb) | One on-demand job with three dependent tasks |
| Analysis | [Day 7](sql/analytics/BankSphere_Day7.ipynb) | Five business questions and annual reconciliation |
| Validation | [Local tests](tests/test_day9.py) · [Day 9 audit](databricks/validation/BankSphere_Day9.ipynb) | Independent checks against the Parquet files and a read-only workspace audit |

### Why 27,819 rows become 1,866 bank-years

The 16 source sheets describe different measures for overlapping populations. They contain 25,904 bank observations, 1,306 group totals and 609 group-ratio rows. Adding group totals to the banks would double-count balances. Silver combines the two liabilities layouts while preserving all 27,819 rows.

Gold starts from assets and joins bank-only views on **(bank_key, fy_end_year)**. The result contains 1,866 unique keys across 138 distinct reporting labels. A label can change when a bank is renamed or merged. It is not a permanent institution ID. The review view retains 53 source comparison entries, including five assets keys without matching liabilities.

## Reproduce the project

1. Obtain the matching [RBI annual accounts](https://data.rbi.org.in/#/dbie/reports/Publication/Time-Series%20Publications/Statistical%20Tables%20Relating%20to%20Banks%20in%20India/Tables%20based%20on%20Annual%20Accounts) snapshot. Match the file names and headers in [the mapping](config/rbi_day2.json). Put 13 workbooks in `data/raw/excel/` and the derived comparison file in `data/raw/reference/Bank_Year.csv`. These inputs are excluded from Git. The comparison file checks consistency with the same source.
2. From the repository root, prepare Python 3.11 and run the local pipeline.

   ```bash
   python3.11 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   python ingestion/inspect_rbi.py
   python ingestion/day2_profile.py
   python -m pytest -q
   ```

3. Import Days 3–6 into your Databricks user folder named `BankSphere`. Use the `workspace` catalog. Run Day 3 setup, upload all 16 files directly from `data/parquet/day2/` to `/Volumes/workspace/banksphere_bronze/rbi_day2/`, then run Days 3, 4 and 5 in sequence.
4. Run Day 6 A and B to register or verify the job. Start **BankSphere_RBI_Pipeline** once. Once all three tasks succeed, run C and D. The job starts at Bronze. Local Excel extraction and the upload are separate steps.
5. Run Days 7 and 8. Import the dashboard JSON into Databricks AI/BI and select a warehouse with access to Gold. Use the [validation guide](docs/day9.md) before publishing changes.

An unchanged snapshot reuses existing tables and checks their contents. If the input changes, inspect the differences before planning a refresh. The snapshot tests deliberately flag new years, schema changes and unexpected coverage. With no local source folder or Parquet files, only the data-independent tests run.
