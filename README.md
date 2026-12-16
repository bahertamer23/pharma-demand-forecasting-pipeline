# Pharmaceutical Demand Forecasting & Safety Stock Pipeline

<img width="1307" height="731" alt="Screenshot 2026-12-16 162240" src="https://github.com/user-attachments/assets/a68d0f71-e1e1-40a6-b949-864a2f8498ba" />

## Project Overview
An end-to-end **MySQL**, **Python**, and **Power BI** supply chain analytics and demand forecasting pipeline built on **2,106 days (2014–2019)** of real pharmaceutical Point-of-Sale (POS) data across **8 WHO ATC therapeutic categories** (16,848 daily records).

---

## Business Problem & Real-Data Approach
- **Seasonality Challenge:** Respiratory/analgesic categories (`N02BE`, `R03`) spike sharply in autumn/winter, while systemic antihistamines (`R06`) peak in spring/summer.
- **Zero-Fabrication Safety Stock:** Rather than inventing hypothetical inventory balances or supplier lead times, `recommended_safety_stock` is calculated strictly from real historical daily sales volatility (`1.65 × σ × √7` for a 95% service level over a 7-day replenishment cycle).

---

## Model Benchmarking (`N02BE` — 90-Day Temporal Holdout)
Evaluated on the final 90 days (including the autumn demand surge):
- **Holt-Winters Exponential Smoothing (`seasonal_periods=7`):** `MAE = 10.10` | `RMSE = 14.41`
- **Random Forest Regressor (`month`, `dayofweek`, `lag_7`, `lag_30`):** `MAE = 9.03` | `RMSE = 11.79` (**18.2% RMSE reduction** by capturing monthly seasonality and lag momentum)

---

## Key 30-Day Pipeline Outputs (`Power BI Monitor`)
- **Total Historical Units Sold:** **127.60K**
- **Total 30-Day Forecasted Demand:** **2.05K** units
- **Total Recommended Safety Stock:** **167.58** units
- **Volatility Insight:** `R03` (Asthma/COPD) has a similar daily average to `M01AB` (`5.51` vs. `5.03` units/day) but more than double the daily volatility (`SD = 6.43` vs. `2.74`), requiring **28.06 units** of safety stock vs. **11.95 units**.

---

## Repository Structure
- `pharma_demand_forecasting_eda.ipynb` — Time-series EDA, seasonal decomposition, and model benchmarking
- `pharma_forecast_pipeline.py` — Production-ready Python ETL script (`MySQL` ↔ `Holt-Winters` ↔ `MySQL`)
- `Project3_Pharma_Supply_Chain_Forecast.pbix` — Interactive Power BI supply chain dashboard
- `dashboard_preview.png` — Dashboard screenshot
