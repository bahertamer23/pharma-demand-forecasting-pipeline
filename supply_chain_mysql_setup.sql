-- ============================================================================
-- Pharmaceutical Supply Chain Demand Forecasting Schema (MySQL)
-- Database: supply_chain
-- Notes:
--   - Clean 3-table Star Schema (NO fabricated stock levels or lead times).
--   - Service level (z) and replenishment cycle (days) are explicit parameters
--     stored per forecast run rather than hidden assumptions.
--   - Safe to re-run from scratch thanks to DROP TABLE IF EXISTS in FK order.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS supply_chain;
USE supply_chain;

-- Drop child tables first to satisfy foreign-key constraints
DROP TABLE IF EXISTS fact_demand_forecast_30d;
DROP TABLE IF EXISTS fact_daily_sales;
DROP TABLE IF EXISTS dim_atc_categories;

-- 1) Dimension Table: WHO ATC Therapeutic Categories (8 rows)
CREATE TABLE dim_atc_categories (
    atc_code      VARCHAR(10)  NOT NULL,
    category_name VARCHAR(100) NOT NULL,
    PRIMARY KEY (atc_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO dim_atc_categories (atc_code, category_name) VALUES
    ('M01AB', 'Anti-inflammatory & Antirheumatic (Acetic Acid)'),
    ('M01AE', 'Anti-inflammatory & Antirheumatic (Propionic Acid)'),
    ('N02BA', 'Analgesics & Antipyretics (Salicylic Acid)'),
    ('N02BE', 'Analgesics & Antipyretics (Pyrazolones & Anilides)'),
    ('N05B',  'Anxiolytics'),
    ('N05C',  'Hypnotics & Sedatives'),
    ('R03',   'Drugs for Obstructive Airway Diseases'),
    ('R06',   'Antihistamines for Systemic Use');

-- 2) Fact Table: Historical Daily Sales (16,848 rows: 2,106 days x 8 ATC codes)
CREATE TABLE fact_daily_sales (
    sale_date  DATE           NOT NULL,
    atc_code   VARCHAR(10)    NOT NULL,
    units_sold DECIMAL(10, 2) NOT NULL,
    PRIMARY KEY (sale_date, atc_code),
    CONSTRAINT fk_sales_atc
        FOREIGN KEY (atc_code) REFERENCES dim_atc_categories (atc_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3) Fact Table: 30-Day Demand Forecast & Safety Stock Parameters (8 rows)
CREATE TABLE fact_demand_forecast_30d (
    atc_code                  VARCHAR(10)    NOT NULL,
    forecast_start_date       DATE           NOT NULL,
    forecast_end_date         DATE           NOT NULL,
    selected_model            VARCHAR(40)    NOT NULL,
    holdout_mae               DECIMAL(10, 2) NOT NULL,
    holdout_rmse              DECIMAL(10, 2) NOT NULL,
    prev_year_same_30d_units  DECIMAL(10, 2) NOT NULL,
    forecast_30d_units        DECIMAL(10, 2) NOT NULL,
    forecast_avg_daily        DECIMAL(10, 2) NOT NULL,
    service_level_z           DECIMAL(4, 2)  NOT NULL,
    cycle_days                INT            NOT NULL,
    recommended_safety_stock  DECIMAL(10, 2) NOT NULL,
    reorder_point             DECIMAL(10, 2) NOT NULL,
    run_timestamp             DATETIME       NOT NULL,
    PRIMARY KEY (atc_code),
    CONSTRAINT fk_forecast_atc
        FOREIGN KEY (atc_code) REFERENCES dim_atc_categories (atc_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;