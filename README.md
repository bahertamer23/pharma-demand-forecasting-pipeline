# Pharmaceutical Demand Forecasting & Safety Stock Pipeline

*An end-to-end MySQL, Python, and Power BI demand forecasting workflow across 8 WHO ATC therapeutic categories (2014–2019), featuring a leakage-free 30-day holdout benchmark, seasonal decomposition, and dynamic forecast-error-based safety stock planning.*

<img width="1305" height="730" alt="Screenshot 2026-12-29 180315" src="https://github.com/user-attachments/assets/19c5d959-b438-462f-80e5-03a1ac8a15b3" />


## Project Overview
This project models **2,106 daily sales observations** (`2014-01-02` to `2019-10-08`, melted to **16,848 rows** across 8 WHO ATC drug categories; **127.60K** total historical units) to forecast **30-day demand (`2019-10-09` to `2019-11-07`)** and calculate parameter-driven safety stock and reorder points.

> **Data Source:** Originally published as the Kaggle **"Pharma Sales Data"** dataset (2,106 daily rows × 8 ATC columns). Loaded in Colab from a public CSV mirror (`SaibalPatraDS/Pharma-Sales-Analysis-and-Forecasting/main/salesdaily.csv`) for reproducible execution. Verify licensing terms on the original Kaggle dataset page before commercial reuse.

> **Parameter Transparency:** There are **no invented current stock levels or vendor lead times** in this repository. Service level (`z = 1.65`, 95% one-sided) and replenishment cycle (`7` days) are **explicit, configurable parameters** — adjustable via environment variables in `scripts/pharma_forecast_pipeline.py` and live **What-If sliders** inside Power BI.

## Key Seasonality Findings (`Monthly Seasonality Index`, `100` = Annual Avg)
Excluding the incomplete final month (`Oct 2019`, ending Oct 8) reveals sharp therapeutic seasonality across categories:
- **`R06` (Antihistamines):** Peaks in **May (`175.6`)**, **Apr (`165.1`)**, **Jun (`155.8`)** vs. **Dec (`47.6`)** (**3.7×** swing).
- **`R03` (Obstructive Airway Drugs):** Peaks in **Dec (`141.6`)**, **Oct (`131.3`)**, **Feb (`123.3`)** vs. **Jul (`52.9`)** (**2.7×** swing).
- **`N02BE` (Analgesics / Antipyretics):** Peaks in **Oct (`139.5`)**, **Jan (`136.3`)**, **Dec (`130.5`)** vs. **Jul (`64.5`)** (**2.2×** swing).
- **`M01AB` (Anti-inflammatory):** Nearly flat year-round (**`93.7–107.9`**).

Additive **`seasonal_decompose` (`period = 365`)** on `N02BE` confirms a repeating annual wave (**−15** in summer to **+25/+40** in winter), a trend peak around mid-2016 (`~36.5`), and a single major outlier spike in early **2017** (~160 units).

## Fair 30-Day Holdout Benchmark (Zero Leakage, All 8 ATC Categories)
An earlier prototype evaluated `lag_7` Random Forest features against a 90-day Holt-Winters forecast, creating an unfair horizon mismatch. This updated benchmark evaluates **all 4 models on the exact same 30-day holdout window (`2019-09-09` to `2019-10-08`)** using only features known ≥ 30 days ahead (`month`, `dayofweek`, `doy_sin`, `doy_cos`, `lag_364`):

| Model | Mean MAE (8 ATC) | Mean RMSE (8 ATC) | vs. `SeasonalNaive_7d` (RMSE) | Categories Won |
|---|---:|---:|---:|---:|
| **`RandomForest_NoLeak`** | **3.60** | **4.54** | **−27.1%** | 1 (`N02BE`) |
| `HoltWinters_7d` | 3.96 | 5.24 | −15.9% | **7** |
| `SeasonalNaive_364d` | 4.16 | 5.48 | −12.0% | 0 |
| `SeasonalNaive_7d` | 4.71 | 6.23 | Baseline | 0 |

**Key takeaway:** `HoltWinters_7d` won **7 of 8** lower-volume categories on the September holdout, whereas `RandomForest_NoLeak` won **only `N02BE`** — yet because `N02BE` is by far the largest-volume series (`RMSE 14.15` vs. `1.02–6.28`), its accuracy during the autumn surge pulls the overall mean RMSE **13.4% lower** than `HoltWinters_7d` (`4.54` vs. `5.24`).

## 30-Day Forecast & Dynamic Safety Stock (`2019-10-09` → `2019-11-07`)
Safety stock is based on **holdout forecast error (`RMSE`)**, not raw sales standard deviation:
- `recommended_safety_stock = z × holdout_rmse × √cycle_days` (default: `z = 1.65`, `cycle_days = 7`)
- `reorder_point = forecast_avg_daily × cycle_days + recommended_safety_stock`

| ATC | Selected Model | Holdout RMSE | LY Same 30d (2018) | Forecast 30d (2019) | YoY % | Safety Stock | Reorder Point |
|---|---|---:|---:|---:|---:|---:|---:|
| `N02BE` | `RandomForest_NoLeak` | 14.15 | 1,096.93 | 1,214.86 | +10.8% | 61.77 | 345.24 |
| `N05B` | `HoltWinters_7d` | 4.47 | 269.20 | 273.62 | +1.6% | 19.51 | 83.36 |
| `M01AB` | `HoltWinters_7d` | 2.65 | 156.82 | 165.78 | +5.7% | 11.57 | 50.25 |
| `R03` | `HoltWinters_7d` | 6.28 | **319.00** | **133.32** | **−58.2%** | 27.42 | 58.52 |
| `M01AE` | `HoltWinters_7d` | 2.03 | 117.04 | 117.46 | +0.4% | 8.86 | 36.27 |
| `N02BA` | `HoltWinters_7d` | 1.66 | 86.00 | 86.32 | +0.4% | 7.25 | 27.39 |
| `R06` | `HoltWinters_7d` | 2.18 | 75.90 | 62.21 | −18.0% | 9.52 | 24.03 |
| `N05C` | `HoltWinters_7d` | 1.02 | 23.00 | 20.71 | −10.0% | 4.45 | 9.28 |

- **Portfolio Totals:** **`2,074.28` (`2.07K`)** forecasted units vs. **`2,143.89`** during the same 30 days in 2018 (**−3.2%**), with **`150.35`** total recommended safety stock at `z = 1.65`, `cycle = 7 days` *(Power BI's live What-If reorder point values may differ by `±0.03` due to rounding imported columns)*.
- **Honest model flag on `R03`:** `HoltWinters_7d` won the `Sep 9 – Oct 8` holdout, but because `seasonal_periods=7` ignores annual seasonality, it forecasts **`133.32`** units vs. **`319.00`** in the same autumn period in 2018 (**−58.2%**). Annual-seasonality models (SARIMA / TBATS / Prophet) and multi-window peak-month backtesting should be used for `R03`.

## Interactive Power BI Dashboard
- **KPI Cards:** Total Historical Units (`127.60K`), 30-Day Forecast Units (`2.07K`), Dynamic Safety Stock (`150.35` at defaults).
- **What-If Parameters:** Live sliders for **`Service Level Z`** (`1.00–2.50`, default `1.65`) and **`Cycle Days`** (`1–30`, default `7`) updating both KPI cards and the category table via DAX `SUMX` measures.
- **Visuals:** Small-multiples daily seasonality (`2014–Sep 2019`, excluding incomplete `Oct 2019`), clustered comparison of `Forecast 30d (2019)` vs. `LY Same 30d (2018)`, and a full 8-row planning table with no misleading `Total SD` sum.

## Limitations & Next Steps
- **Automated ETL script, not production software:** `scripts/pharma_forecast_pipeline.py` uses `TRUNCATE + append` to preserve MySQL PK/FK constraints, but lacks unit tests, data-quality assertions, and CI/CD scheduling.
- **Single 30-day holdout window:** Testing only `Sep 9 – Oct 8, 2019` under-represents winter/autumn surges for categories like `R03`. Next step: **rolling-origin backtesting** across all 12 calendar months.
- **No actual ERP stock or vendor lead-time variance:** Reorder points reflect configurable parameters (`z`, `cycle_days`) rather than live warehouse inventory.

## Repository Structure
```text
pharma-demand-forecasting-pipeline/
├── assets/
│   ├── dashboard_preview.png
│   ├── n02be_seasonal_decomposition.png
│   └── n02be_fair_30d_benchmark.png
├── data/
│   ├── pharma_daily_sales_long.csv
│   ├── model_benchmark_30d_all_atc.csv
│   └── fact_demand_forecast_30d.csv
├── notebooks/
│   └── pharma_demand_forecasting_eda.ipynb
├── powerbi/
│   └── Project3_Pharma_Supply_Chain_Forecast.pbix
├── scripts/
│   └── pharma_forecast_pipeline.py
├── sql/
│   └── supply_chain_mysql_setup.sql
├── LICENSE
└── README.md
