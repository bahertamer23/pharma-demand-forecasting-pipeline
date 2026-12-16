"""
Automated Pharmaceutical Demand Forecasting & Safety Stock Pipeline
-------------------------------------------------------------------
Extracts daily ATC drug sales from MySQL (`supply_chain.fact_daily_sales`),
trains a Holt-Winters Exponential Smoothing model (weekly seasonality = 7)
for each therapeutic category, forecasts 30-day demand, computes volatility-based
safety stock (95% service level over a 7-day replenishment cycle), and loads
the results back into MySQL (`supply_chain.fact_demand_forecast_30d`).
"""

import os
import logging
import numpy as np
import pandas as pd
from sqlalchemy import create_engine
from statsmodels.tsa.holtwinters import ExponentialSmoothing

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


def get_mysql_engine():
    """Create a SQLAlchemy engine using environment variables."""
    db_user = os.getenv("MYSQL_USER", "root")
    db_pass = os.getenv("MYSQL_PASSWORD", "YOUR_PASSWORD")
    db_host = os.getenv("MYSQL_HOST", "127.0.0.1")
    db_port = os.getenv("MYSQL_PORT", "3306")
    db_name = os.getenv("MYSQL_DB", "supply_chain")

    conn_str = f"mysql+mysqlconnector://{db_user}:{db_pass}@{db_host}:{db_port}/{db_name}"
    return create_engine(conn_str)


def extract_sales_data(engine=None, csv_fallback="pharma_daily_sales_long.csv"):
    """Extract historical daily sales from MySQL (or CSV fallback)."""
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


def generate_30d_forecast_and_safety_stock(df_long, horizon_days=30, z_score=1.65, cycle_days=7):
    """
    Fit Holt-Winters per ATC code and compute 30-day forecast + recommended safety stock
    strictly from real historical sales volatility (no fabricated inventory assumptions).
    """
    results = []
    run_ts = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")

    for code in sorted(df_long["atc_code"].unique()):
        sub = (
            df_long[df_long["atc_code"] == code]
            .sort_values("sale_date")
            .reset_index(drop=True)
        )

        hist_avg = sub["units_sold"].mean()
        hist_std = sub["units_sold"].std()
        safety_stock = z_score * hist_std * np.sqrt(cycle_days)

        model = ExponentialSmoothing(
            sub["units_sold"],
            trend="add",
            seasonal="add",
            seasonal_periods=7
        ).fit()

        forecast_30 = np.maximum(0, model.forecast(horizon_days))

        results.append({
            "atc_code": code,
            "historical_avg_daily": round(hist_avg, 2),
            "daily_volatility_std": round(hist_std, 2),
            "forecast_30d_units": round(forecast_30.sum(), 2),
            "forecast_avg_daily": round(forecast_30.mean(), 2),
            "recommended_safety_stock": round(safety_stock, 2),
            "run_timestamp": run_ts
        })

    return pd.DataFrame(results)


def load_forecast_to_mysql(df_forecast, engine=None, csv_output="fact_demand_forecast_30d.csv"):
    """Load forecast output to MySQL and save a local CSV snapshot."""
    df_forecast.to_csv(csv_output, index=False)
    logging.info("Saved forecast snapshot to `%s`.", csv_output)

    if engine is not None:
        df_forecast.to_sql(
            name="fact_demand_forecast_30d",
            con=engine,
            if_exists="replace",
            index=False
        )
        logging.info("Loaded %d rows into MySQL `fact_demand_forecast_30d`.", len(df_forecast))


def run_pipeline(use_mysql=True):
    """End-to-end ETL & Forecasting Pipeline."""
    engine = get_mysql_engine() if use_mysql else None
    df_sales = extract_sales_data(engine=engine)
    df_forecast = generate_30d_forecast_and_safety_stock(df_sales)
    load_forecast_to_mysql(df_forecast, engine=engine)
    logging.info("Pipeline completed successfully.")
    return df_forecast


if __name__ == "__main__":
    # Set USE_MYSQL=False to test locally with CSV files only
    USE_MYSQL = os.getenv("USE_MYSQL", "true").lower() == "true"
    output_df = run_pipeline(use_mysql=USE_MYSQL)
    print(output_df.to_string(index=False))