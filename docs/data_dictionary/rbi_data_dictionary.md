# BankSphere | RBI data dictionary

Day 1 covers 13 workbooks and 16 worksheets from the [RBI annual accounts collection](https://data.rbi.org.in/#/dbie/reports/Publication/Time-Series%20Publications/Statistical%20Tables%20Relating%20to%20Banks%20in%20India/Tables%20based%20on%20Annual%20Accounts). The reference CSV covers 21 financial years ending in March 2005 through March 2025. It contains 1,866 bank-year records and 19 columns. It is a derived cross-check for the pipeline.

## What one row represents

The target for a bank comparison is one bank in one financial year. For example, the Bank of Baroda row for 2025 brings together deposits, income, profit and loan quality for FY 2024–25. A balance such as deposits is measured on 31 March. A flow such as profit covers the year ending on that date.

The proposed join key is `(bank_id, fy_end_year)`. Assign bank IDs through a reviewed name mapping. Keep the original name for traceability. Check for duplicate keys before joining and report unmatched rows. Keep group totals out of the bank totals.

## Source guide

The numbers match the filename prefixes in [the sheet inventory](../reports/rbi_sheet_inventory.csv). Excel row numbers start at 1. The first record is the first observation in this export. Additional headers, totals and notes can still appear below it.

| File | Sheet | Year label | First record | Business question and key fields |
|---|---|---|---:|---|
| 01 | ASSETS | B7 | 8 | Where did the bank deploy its money? Investments are in I and advances in U. |
| 01 | LIABILITIES_Upto2019 | B7 | 8 | How much did customers and banks deposit through 2019? Deposits are in L. |
| 01 | LIABILITIES_2020_Onwards | B7 | 8 | How much did they deposit from 2020 onward? Deposits moved to K. |
| 02 | EARNINGS | B8 | 9 | What did the bank earn from interest and other income? Use H and O. |
| 02 | EXPENSES | B8 | 9 | What did interest and operations cost? Use G and T. U and W show net interest income and operating profit. |
| 03 | STRBI B3 | B7 | 10 | How much capital does the bank hold relative to risk-weighted assets? Keep Basel regime and capital tier separate. Row 9 is a group heading. |
| 04 | Report 1 | B6 | 9 | How much did the bank provide for taxes, non-performing assets, investments and other items? |
| 05 | Report 1 | B7 | 10 | Which potential obligations arise from guarantees, forward exchange contracts and other commitments? |
| 06 | Report 1 | B7 | 10 | How did non-performing assets (NPAs) change? H and J hold closing gross and net amounts. |
| 07 | Report 1 | C6 | 9 | How much profit was earned and allocated to reserves or dividends? Bank is in D and net profit in E. |
| 08 | Report 1 | B6 | 9 | How much exposure is there to capital markets, real estate and commodities? |
| 09 | Report 1 | B6 | 9 | When do deposits, borrowings and loans mature? Keep each time bucket separate from its total. |
| 10 | Report 1 | C7 | 8 | How do groups of banks compare? D contains the ratio name. E through L contain group values. |
| 11 | Report 1 | B7 | 8 | How do individual banks compare on profitability, lending and capital ratios? |
| 12 | Report 1 | B4 | 5 | How many officers, clerks and sub-staff does the bank employ? Values are people. |
| 13 | Report 1 | B7 | 9 | Which loans and corporate debts were restructured? Keep the two sets of columns separate. |

## How to combine the sheets

1. Preserve workbook, sheet and source row. A sheet name alone is ambiguous because many sheets are named `Report 1`.
2. Convert `2025`, `2024-25` and Excel date `2025-03-31` to end year 2025. Carry a merged year down only within its data block. Never fill missing financial figures this way.
3. Align the two liabilities layouts by meaning. Append their rows, then check that their years do not overlap. Join the resulting deposits to assets by bank and year.
4. Join bank-level measures only after checking uniqueness. For file 10, turn group columns into rows and use `(group, fy_end_year, ratio_name)`. Compare a bank with its applicable group only after confirming its group for that year.
5. Preserve original missing markers such as `-` and `..` in raw data. Keep missing values distinct from true zero. Record the unit for each measure.

## Reference CSV fields

Values ending in `_cr` are in ₹ crore. Values ending in `_pct` use percentage units, so 1.16 means 1.16%. File 11 also contains rupees per employee in lakh. Those columns are outside this reference CSV.

| Field | Workbook and column | Meaning |
|---|---|---|
| fy_end_year | 01 ASSETS B | Calendar year in which the financial year ends |
| bank_name | 01 ASSETS C | Bank name after basic text cleanup |
| investments_cr | 01 ASSETS I | Investments held at year-end |
| advances_cr | 01 ASSETS U | Advances outstanding at year-end |
| deposits_cr | 01 liabilities L through 2019, K from 2020 | Total deposits at year-end |
| interest_earned_cr | 02 EARNINGS H | Interest earned during the year |
| other_income_cr | 02 EARNINGS O | Income outside interest earned |
| interest_expended_cr | 02 EXPENSES G | Interest expense during the year |
| operating_expenses_cr | 02 EXPENSES T | Operating expenses such as staff and premises |
| net_interest_income_cr | 02 EXPENSES U | Interest earned less interest expended |
| operating_profit_cr | 02 EXPENSES W | Operating income less operating expenses |
| gross_npa_closing_cr | 06 H | Gross non-performing assets at year-end |
| net_npa_closing_cr | 06 J | Net non-performing assets at year-end |
| net_profit_cr | 07 E | Reported annual net profit or loss |
| credit_deposit_ratio_pct | 11 E | Advances as a percentage of deposits |
| net_interest_margin_pct | 11 O | RBI-reported net interest income relative to total assets |
| return_on_assets_pct | 11 X | Reported return on assets |
| return_on_equity_pct | 11 Y | Reported return on equity |
| capital_adequacy_ratio_pct | 11 AI | Reported capital adequacy ratio |

## Worked check for FY 2024–25

For Bank of Baroda, file 02 reports ₹121,441.6394 crore of interest earned and ₹75,782.9638 crore of interest expense. Subtracting the latter gives ₹45,658.6756 crore, matching the reported net interest income. This check requires the same bank and year in both sheets.

A second check uses ₹1,209,557.898 crore of advances and ₹1,472,034.849 crore of deposits from file 01. Dividing advances by deposits and multiplying by 100 gives 82.169108% after rounding, matching file 11. Skip the calculation when deposits are zero or missing.
