"""
Automated Pharmaceutical Demand Forecasting & Safety Stock ETL Script
---------------------------------------------------------------------
Note: This is an automated ETL & benchmarking script (no fabricated stock
levels; service level z-score and replenishment cycle days are explicit,
configurable parameters via environment variables).

Data source:
    Kaggle "Pharma Sales Data" (2,106 daily rows: 2014-01-02 to 2019-10-08,
    melted to 16,848 rows across 8 WHO ATC categories).

What it does:
    1. Extracts historical daily sales from MySQL (`fact_daily_sales`) or CSV.
    2. Benchmarks 4 models at the SAME 30-day horizon (zero future leakage)
       on ALL 8 ATC categories:
         - SeasonalNaive_7d   (same weekday from last week repeated)
         - SeasonalNaive_364d (same weekday 52 weeks earlier)
         - HoltWinters_7d     (additive trend + weekly seasonality=7)
         - RandomForest_NoLeak (calendar + lag_364 only; no lag_7 leakage)
    3. Selects the lowest-RMSE model per ATC category for the final 30-day
       forecast (2019-10-09 to 2019-11-07).
    4. Computes forecast-error-based safety stock using holdout RMSE:
         recommended_safety_stock = z * holdout_rmse * sqrt(cycle_days)
         reorder_point = forecast_avg_daily * cycle_days + safety_stock
    5. Loads results using TRUNCATE + append (preserves PK/FK constraints).

Optional CLI flags:
    --load-sales    Also loads `pharma_daily_sales_long.csv` (16,848 rows)
                    into MySQL `fact_daily_sales` (TRUNCATE + append).
"""

import argparse
import logging
import os
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sqlalchemy import create_engine, text
from statsmodels.tsa.holtwinters import ExponentialSmoothing

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

HORIZON_DAYS = int(os.getenv("HORIZON_DAYS", "30"))
SERVICE_LEVEL_Z = float(os.getenv("SERVICE_LEVEL_Z", "1.65"))  # 95% one-sided
CYCLE_DAYS = int(os.getenv("CYCLE_DAYS", "7"))


def get_mysql_engine():
    """Create a SQLAlchemy engine from environment variables."""
    db_user = os.getenv("MYSQL_USER", "root")
    db_pass = os.getenv("MYSQL_PASSWORD", "YOUR_PASSWORD")
    db_host = os.getenv("MYSQL_HOST", "127.0.0.1")
    db_port = os.getenv("MYSQL_PORT", "3306")
    db_name = os.getenv("MYSQL_DB", "supply_chain")
    conn_str = f"mysql+mysqlconnector://{db_user}:{db_pass}@{db_host}:{db_port}/{db_name}"
    return create_engine(conn_str)


def load_daily_sales_to_mysql(engine, csv_path="pharma_daily_sales_long.csv"):
    """Load all historical daily sales rows into MySQL preserving PK/FK."""
    df_sales = pd.read_csv(csv_path)
    df_sales["sale_date"] = pd.to_datetime(df_sales["sale_date"]).dt.date
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE fact_daily_sales;"))
    df_sales[["sale_date", "atc_code", "units_sold"]].to_sql(
        name="fact_daily_sales",
        con=engine,
        if_exists="append",
        index=False,
        chunksize=1000,
    )
    logging.info("Loaded %d rows into MySQL `fact_daily_sales`.", len(df_sales))


def extract_sales_data(engine=None, csv_fallback="pharma_daily_sales_long.csv"):
    """Extract historical daily sales from MySQL (or local CSV fallback)."""
    if engine is not None:
        query = """
            SELECT sale_date, atc_code, units_sold
            FROM fact_daily_sales
            ORDER BY atc_code, sale_date;
        """
        df = pd.read_sql(query, con=engine)
        logging.info("Extracted %d rows from MySQL `fact_daily_sales`.", len(df))
    else:
        df = pd.read_csv(csv_fallback)
        logging.info("Extracted %d rows from CSV fallback `%s`.", len(df), csv_fallback)

    df["sale_date"] = pd.to_datetime(df["sale_date"])
    df["units_sold"] = df["units_sold"].astype(float)
    return df


def _build_no_leak_features(df_dates_y):
    """Features guaranteed to be known >= 30 days ahead (zero lag_7 leakage)."""
    out = df_dates_y.copy()
    doy = out["sale_date"].dt.dayofyear
    out["month"] = out["sale_date"].dt.month
    out["dayofweek"] = out["sale_date"].dt.dayofweek
    out["doy_sin"] = np.sin(2 * np.pi * doy / 365.25)
    out["doy_cos"] = np.cos(2 * np.pi * doy / 365.25)
    out["lag_364"] = out["units_sold"].shift(364)
    return out


def _eval_and_forecast_category(sub, horizon_days=30):
    """
    Fair single-horizon (30-day) holdout benchmark on the last 30 days
    across 4 models, then refit the winning model on full history.
    """
    sub = sub.sort_values("sale_date").reset_index(drop=True)
    y = sub["units_sold"].values
    train = sub.iloc[:-horizon_days].copy()
    test = sub.iloc[-horizon_days:].copy()
    y_true = test["units_sold"].values

    preds = {}

    # 1) Baseline A: Seasonal Naive (last 7 days of train repeated)
    last_week = train["units_sold"].values[-7:]
    preds["SeasonalNaive_7d"] = np.resize(last_week, horizon_days)

    # 2) Baseline B: Seasonal Naive Annual (same weekday 364 days earlier)
    preds["SeasonalNaive_364d"] = y[-364 - horizon_days:-364]

    # 3) Holt-Winters (additive trend + weekly seasonality=7)
    hw_model = ExponentialSmoothing(
        train["units_sold"],
        trend="add",
        seasonal="add",
        seasonal_periods=7,
    ).fit()
    preds["HoltWinters_7d"] = np.maximum(0.0, hw_model.forecast(horizon_days).values)

    # 4) Random Forest with NO short-horizon leakage (lag_364 + calendar only)
    feat_cols = ["month", "dayofweek", "doy_sin", "doy_cos", "lag_364"]
    full_feat = _build_no_leak_features(sub)
    rf_train = full_feat.iloc[:-horizon_days].dropna(subset=feat_cols)
    rf_test = full_feat.iloc[-horizon_days:].copy()
    rf_test["lag_364"] = rf_test["lag_364"].fillna(rf_train["units_sold"].mean())

    rf = RandomForestRegressor(n_estimators=200, random_state=42, n_jobs=-1)
    rf.fit(rf_train[feat_cols], rf_train["units_sold"])
    preds["RandomForest_NoLeak"] = np.maximum(0.0, rf.predict(rf_test[feat_cols]))

    # Score all 4 models honestly at the exact same 30-day horizon
    scores = []
    for name, p in preds.items():
        mae = mean_absolute_error(y_true, p)
        rmse = float(np.sqrt(mean_squared_error(y_true, p)))
        scores.append({"model": name, "mae": round(mae, 2), "rmse": round(rmse, 2)})

    scores_df = pd.DataFrame(scores).sort_values("rmse").reset_index(drop=True)
    best = scores_df.iloc[0]
    best_model = best["model"]

    # Refit winning model on FULL history to forecast next 30 days
    if best_model == "SeasonalNaive_7d":
        future_30 = np.resize(y[-7:], horizon_days)
    elif best_model == "SeasonalNaive_364d":
        future_30 = y[-364:-364 + horizon_days]
    elif best_model == "HoltWinters_7d":
        hw_full = ExponentialSmoothing(
            sub["units_sold"],
            trend="add",
            seasonal="add",
            seasonal_periods=7,
        ).fit()
        future_30 = np.maximum(0.0, hw_full.forecast(horizon_days).values)
    else:
        last_date = sub["sale_date"].max()
        future_dates = pd.date_range(last_date + pd.Timedelta(days=1), periods=horizon_days, freq="D")
        future_df = pd.DataFrame({
            "sale_date": future_dates,
            "units_sold": y[-364:-364 + horizon_days],  # carried solely for lag_364 lookup below
        })
        doy_f = future_df["sale_date"].dt.dayofyear
        future_df["month"] = future_df["sale_date"].dt.month
        future_df["dayofweek"] = future_df["sale_date"].dt.dayofweek
        future_df["doy_sin"] = np.sin(2 * np.pi * doy_f / 365.25)
        future_df["doy_cos"] = np.cos(2 * np.pi * doy_f / 365.25)
        future_df["lag_364"] = y[-364:-364 + horizon_days]

        rf_full_data = full_feat.dropna(subset=feat_cols)
        rf_full = RandomForestRegressor(n_estimators=200, random_state=42, n_jobs=-1)
        rf_full.fit(rf_full_data[feat_cols], rf_full_data["units_sold"])
        future_30 = np.maximum(0.0, rf_full.predict(future_df[feat_cols]))

    return best_model, float(best["mae"]), float(best["rmse"]), future_30, scores_df


def run_benchmark_and_forecast(
    df_long,
    horizon_days=HORIZON_DAYS,
    z_score=SERVICE_LEVEL_Z,
    cycle_days=CYCLE_DAYS,
):
    """Run fair 30-day benchmark across all 8 ATC codes and generate forecast."""
    forecast_rows = []
    benchmark_rows = []
    run_ts = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")

    for code in sorted(df_long["atc_code"].unique()):
        sub = df_long[df_long["atc_code"] == code].sort_values("sale_date").reset_index(drop=True)
        last_date = sub["sale_date"].max()
        fc_start = last_date + pd.Timedelta(days=1)
        fc_end = last_date + pd.Timedelta(days=horizon_days)

        # Same calendar 30-day window 1 year earlier (fair seasonal comparison!)
        py_start = fc_start - pd.DateOffset(years=1)
        py_end = fc_end - pd.DateOffset(years=1)
        py_window = sub[(sub["sale_date"] >= py_start) & (sub["sale_date"] <= py_end)]
        py_30d_units = float(py_window["units_sold"].sum())

        best_model, best_mae, best_rmse, future_30, scores_df = _eval_and_forecast_category(
            sub, horizon_days=horizon_days
        )
        scores_df["atc_code"] = code
        benchmark_rows.append(scores_df)

        fc_sum = float(future_30.sum())
        fc_avg = float(future_30.mean())
        # Safety stock based on holdout forecast error (RMSE), NOT raw sales std
        safety_stock = z_score * best_rmse * np.sqrt(cycle_days)
        reorder_point = fc_avg * cycle_days + safety_stock

        forecast_rows.append({
            "atc_code": code,
            "forecast_start_date": fc_start.date(),
            "forecast_end_date": fc_end.date(),
            "selected_model": best_model,
            "holdout_mae": round(best_mae, 2),
            "holdout_rmse": round(best_rmse, 2),
            "prev_year_same_30d_units": round(py_30d_units, 2),
            "forecast_30d_units": round(fc_sum, 2),
            "forecast_avg_daily": round(fc_avg, 2),
            "service_level_z": round(z_score, 2),
            "cycle_days": int(cycle_days),
            "recommended_safety_stock": round(safety_stock, 2),
            "reorder_point": round(reorder_point, 2),
            "run_timestamp": run_ts,
        })

    return pd.DataFrame(forecast_rows), pd.concat(benchmark_rows, ignore_index=True)


def load_forecast_to_mysql(df_forecast, engine=None, csv_output="fact_demand_forecast_30d.csv"):
    """Save CSV snapshot and TRUNCATE + append to preserve MySQL PK/FK."""
    df_forecast.to_csv(csv_output, index=False)
    logging.info("Saved forecast snapshot to `%s`.", csv_output)

    if engine is not None:
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE TABLE fact_demand_forecast_30d;"))
        df_forecast.to_sql(
            name="fact_demand_forecast_30d",
            con=engine,
            if_exists="append",
            index=False,
        )
        logging.info("Loaded %d rows into MySQL `fact_demand_forecast_30d` (PK/FK preserved).", len(df_forecast))


def main():
    parser = argparse.ArgumentParser(description="Pharma Demand Forecasting ETL")
    parser.add_argument("--load-sales", action="store_true", help="Load CSV daily sales into MySQL fact_daily_sales")
    args = parser.parse_args()

    use_mysql = os.getenv("USE_MYSQL", "true").lower() == "true"
    engine = get_mysql_engine() if use_mysql else None

    if args.load_sales:
        if engine is None:
            raise ValueError("Set USE_MYSQL=true to run --load-sales.")
        load_daily_sales_to_mysql(engine)

    df_sales = extract_sales_data(engine=engine)
    df_forecast, df_bench = run_benchmark_and_forecast(df_sales)

    df_bench.to_csv("model_benchmark_30d_all_atc.csv", index=False)
    logging.info("Saved full 8-category 30-day benchmark to `model_benchmark_30d_all_atc.csv`.")

    load_forecast_to_mysql(df_forecast, engine=engine)

    print("\n=== MEAN RMSE BY MODEL ACROSS ALL 8 ATC CATEGORIES (30-DAY HOLDOUT) ===")
    print(df_bench.groupby("model")[["mae", "rmse"]].mean().round(2).sort_values("rmse"))
    print("\n=== 30-DAY FORECAST & REORDER POINT SUMMARY ===")
    print(df_forecast.to_string(index=False))


if __name__ == "__main__":
    main()