CREATE DATABASE IF NOT EXISTS supply_chain
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;


USE supply_chain;
Drop table dim_atc_inventory;
CREATE TABLE dim_atc_inventory (
    atc_code VARCHAR(10) NOT NULL,
    category_name VARCHAR(100) NOT NULL,
    current_stock_units DECIMAL(10,2) NOT NULL,
    lead_time_days INT NOT NULL,
    PRIMARY KEY (atc_code)
);
Drop table fact_daily_sales;
CREATE TABLE fact_daily_sales (
    sale_date DATE NOT NULL,
    atc_code VARCHAR(10) NOT NULL,
    units_sold DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (sale_date, atc_code),
    CONSTRAINT fk_sales_atc
        FOREIGN KEY (atc_code) REFERENCES dim_atc_inventory(atc_code)
);
INSERT INTO dim_atc_inventory (atc_code, category_name, current_stock_units, lead_time_days) VALUES
('M01AB', 'Acetic Acid Anti-Inflammatories (Diclofenac)', 45.00, 5),
('M01AE', 'Propionic Acid Derivatives (Ibuprofen)', 80.00, 4),
('N02BA', 'Salicylic Acid Derivatives (Aspirin)', 25.00, 6),
('N02BE', 'Anilides & Paracetamol Analgesics', 180.00, 5),
('N05B',  'Anxiolytics (Psycholeptics)', 190.00, 7),
('N05C',  'Hypnotics & Sedatives', 15.00, 7),
('R03',   'Obstructive Airway & Asthma Drugs', 35.00, 6),
('R06',   'Systemic Antihistamines', 70.00, 4);
DROP TABLE IF EXISTS fact_daily_sales;
DROP TABLE IF EXISTS dim_atc_inventory;
CREATE TABLE dim_atc_categories (
    atc_code VARCHAR(10) NOT NULL,
    category_name VARCHAR(100) NOT NULL,
    PRIMARY KEY (atc_code)
);

INSERT INTO dim_atc_categories (atc_code, category_name) VALUES
('M01AB', 'Acetic Acid Anti-Inflammatories (e.g., Diclofenac)'),
('M01AE', 'Propionic Acid Derivatives (e.g., Ibuprofen)'),
('N02BA', 'Salicylic Acid Derivatives (e.g., Aspirin)'),
('N02BE', 'Anilides & Paracetamol Analgesics'),
('N05B',  'Anxiolytics (Psycholeptics)'),
('N05C',  'Hypnotics & Sedatives'),
('R03',   'Drugs for Obstructive Airway Diseases (Asthma/COPD)'),
('R06',   'Antihistamines for Systemic Use');
CREATE TABLE fact_daily_sales (
    sale_date DATE NOT NULL,
    atc_code VARCHAR(10) NOT NULL,
    units_sold DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (sale_date, atc_code),
    CONSTRAINT fk_sales_atc
        FOREIGN KEY (atc_code) REFERENCES dim_atc_categories(atc_code)
        );
select * from fact_daily_sales;
CREATE TABLE IF NOT EXISTS fact_demand_forecast_30d (
    atc_code VARCHAR(10) NOT NULL,
    historical_avg_daily DECIMAL(10,2) NOT NULL,
    daily_volatility_std DECIMAL(10,2) NOT NULL,
    forecast_30d_units DECIMAL(10,2) NOT NULL,
    forecast_avg_daily DECIMAL(10,2) NOT NULL,
    recommended_safety_stock DECIMAL(10,2) NOT NULL,
    run_timestamp DATETIME NOT NULL,
    PRIMARY KEY (atc_code),
    CONSTRAINT fk_forecast_atc
        FOREIGN KEY (atc_code) REFERENCES dim_atc_categories(atc_code)
);
