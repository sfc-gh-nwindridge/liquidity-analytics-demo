USE ROLE ACCOUNTADMIN;
USE DATABASE LIQUIDITY_DEMO;
USE WAREHOUSE LIQUIDITY_WH;

CREATE OR REPLACE DYNAMIC TABLE GOLD.NSFR_COMPONENTS
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'NSFR ASF and RSF components by entity and currency'
AS
SELECT entity_id, currency, 'ASF' AS side, CONCAT('CAPITAL_', capital_type) AS component,
       SUM(amount) AS gross_amount_usd, AVG(asf_factor) AS factor, SUM(asf_contribution) AS stable_funding_usd
FROM LIQUIDITY_DEMO.SILVER.ENRICHED_CAPITAL GROUP BY 1,2,3,4
UNION ALL
SELECT entity_id, currency, 'ASF' AS side, CONCAT('DEPOSIT_', deposit_segment) AS component,
       SUM(amount_usd), AVG(asf_factor), SUM(amount_usd * asf_factor)
FROM LIQUIDITY_DEMO.SILVER.ENRICHED_DEPOSITS GROUP BY 1,2,3,4
UNION ALL
SELECT entity_id, currency, 'ASF' AS side, 'WHOLESALE' AS component,
       SUM(amount_usd), AVG(asf_factor), SUM(amount_usd * asf_factor)
FROM LIQUIDITY_DEMO.SILVER.ENRICHED_WHOLESALE_FUNDING GROUP BY 1,2,3,4
UNION ALL
SELECT entity_id, currency, 'RSF' AS side, CONCAT('LOAN_', loan_type) AS component,
       SUM(amount_usd), AVG(rsf_factor), SUM(rsf_contribution_usd)
FROM LIQUIDITY_DEMO.SILVER.ENRICHED_LOANS GROUP BY 1,2,3,4
UNION ALL
SELECT entity_id, currency, 'RSF' AS side, CONCAT('SECURITIES_', COALESCE(hqla_level, 'NON_HQLA')) AS component,
       SUM(market_value_usd), AVG(rsf_factor), SUM(market_value_usd * rsf_factor)
FROM LIQUIDITY_DEMO.SILVER.ENRICHED_SECURITIES GROUP BY 1,2,3,4
UNION ALL
SELECT entity_id, currency, 'RSF' AS side, 'REVERSE_REPO' AS component,
       SUM(notional_usd), 0.10, SUM(notional_usd * 0.10)
FROM LIQUIDITY_DEMO.SILVER.ENRICHED_REPOS WHERE direction = 'REVERSE_REPO' GROUP BY 1,2,3,4;

CREATE OR REPLACE DYNAMIC TABLE GOLD.DAILY_CASH_FLOWS_150D
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = '150-day daily net cash flow ladder — multi-currency'
AS
WITH all_flows AS (
    SELECT dp.entity_id, dp.currency, cf.flow_date,
           CASE WHEN cf.direction = 'IN' THEN cf.amount_local * dp.fx_rate
                ELSE -(cf.amount_local * dp.fx_rate) END AS flow_usd,
           'DERIVATIVE' AS flow_source
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_DERIVATIVES dp
    JOIN LIQUIDITY_DEMO.BRONZE.DERIVATIVE_CASH_FLOWS cf ON dp.trade_id = cf.trade_id
    WHERE cf.flow_date BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())
    UNION ALL
    SELECT entity_id, currency, end_date,
           CASE direction WHEN 'REPO' THEN -(notional_usd * runoff_rate)
                          WHEN 'REVERSE_REPO' THEN notional_usd * inflow_rate END,
           'REPO'
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_REPOS
    WHERE end_date BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())
    UNION ALL
    SELECT entity_id, currency, maturity_date, -(amount_usd * run_off_rate), 'WHOLESALE'
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_WHOLESALE_FUNDING
    WHERE maturity_date BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())
    UNION ALL
    SELECT entity_id, currency, maturity_date, inflow_30d_usd, 'LOAN_REPAYMENT'
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_LOANS
    WHERE performing_flag = TRUE
      AND maturity_date BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())
)
SELECT entity_id, currency, flow_date,
       SUM(CASE WHEN flow_usd > 0 THEN  flow_usd ELSE 0 END) AS gross_inflows_usd,
       SUM(CASE WHEN flow_usd < 0 THEN -flow_usd ELSE 0 END) AS gross_outflows_usd,
       SUM(flow_usd)                                          AS net_flow_usd,
       SUM(SUM(flow_usd)) OVER (PARTITION BY entity_id, currency ORDER BY flow_date
                                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cumulative_net_flow_usd
FROM all_flows
GROUP BY entity_id, currency, flow_date;

CREATE OR REPLACE DYNAMIC TABLE GOLD.MATURITY_PROFILE_150D
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'Asset vs liability maturity profile for 150-day funding gap analysis'
AS
WITH all_items AS (
    SELECT entity_id, currency, maturity_date, market_value_usd AS amount_usd, 'ASSET' AS side, hqla_source AS category
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_SECURITIES
    WHERE maturity_date BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())
    UNION ALL
    SELECT entity_id, currency, end_date, notional_usd, 'ASSET', 'REVERSE_REPO'
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_REPOS
    WHERE direction = 'REVERSE_REPO'
      AND end_date BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())
    UNION ALL
    SELECT entity_id, currency, maturity_date, amount_usd, 'ASSET', CONCAT('LOAN_', loan_type)
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_LOANS
    WHERE maturity_date BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())
    UNION ALL
    SELECT entity_id, currency, end_date, notional_usd, 'LIABILITY', 'REPO'
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_REPOS
    WHERE direction = 'REPO'
      AND end_date BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())
    UNION ALL
    SELECT entity_id, currency, maturity_date, amount_usd, 'LIABILITY', 'WHOLESALE_FUNDING'
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_WHOLESALE_FUNDING
    WHERE maturity_date BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())
)
SELECT entity_id, currency, side, category, maturity_date AS profile_date,
       SUM(amount_usd) AS amount_usd, COUNT(*) AS instrument_count
FROM all_items
GROUP BY 1,2,3,4,5;

CREATE OR REPLACE DYNAMIC TABLE GOLD.STRESS_ADJUSTED_FLOWS_150D
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = '30-day LCR outflows under BAU and 3 stress scenarios'
AS
WITH bau AS (
    SELECT entity_id, currency, outflow_category, maturity_bucket,
           outflow_30d_usd, gross_amount_usd, avg_runoff_rate
    FROM LIQUIDITY_DEMO.GOLD.OUTFLOWS_BY_CATEGORY
)
SELECT entity_id, currency, 'BAU' AS scenario, outflow_category, maturity_bucket,
       outflow_30d_usd, gross_amount_usd, avg_runoff_rate, outflow_30d_usd AS stressed_outflow_usd, 1.0 AS stress_multiplier
FROM bau
UNION ALL
SELECT entity_id, currency, 'BANK_RUN', outflow_category, maturity_bucket,
       outflow_30d_usd, gross_amount_usd, avg_runoff_rate,
       outflow_30d_usd * CASE WHEN outflow_category LIKE 'RETAIL%' THEN 5.0
                              WHEN outflow_category LIKE 'WHOLESALE_NON_OP%' THEN 2.5
                              WHEN outflow_category LIKE 'SME_NON%' THEN 3.0
                              ELSE 1.0 END,
       CASE WHEN outflow_category LIKE 'RETAIL%' THEN 5.0
            WHEN outflow_category LIKE 'WHOLESALE_NON_OP%' THEN 2.5 ELSE 1.0 END
FROM bau
UNION ALL
SELECT entity_id, currency, 'RATE_SHOCK_300BP', outflow_category, maturity_bucket,
       outflow_30d_usd, gross_amount_usd, avg_runoff_rate,
       outflow_30d_usd * CASE WHEN outflow_category = 'DERIVATIVE_OUTFLOWS' THEN 3.5
                              WHEN outflow_category = 'REPO_SECURED_L2A'    THEN 1.33
                              WHEN outflow_category = 'REPO_SECURED_L2B'    THEN 2.0
                              ELSE 1.0 END,
       CASE WHEN outflow_category = 'DERIVATIVE_OUTFLOWS' THEN 3.5 ELSE 1.0 END
FROM bau
UNION ALL
SELECT entity_id, currency, 'COMBINED_STRESS', outflow_category, maturity_bucket,
       outflow_30d_usd, gross_amount_usd, avg_runoff_rate,
       outflow_30d_usd * CASE WHEN outflow_category LIKE 'RETAIL%' THEN 5.0
                              WHEN outflow_category LIKE 'WHOLESALE_NON_OP%' THEN 2.5
                              WHEN outflow_category = 'DERIVATIVE_OUTFLOWS' THEN 3.5
                              WHEN outflow_category LIKE 'REPO_SECURED_L2%'  THEN 1.5
                              ELSE 1.2 END,
       NULL
FROM bau;

CREATE OR REPLACE DYNAMIC TABLE GOLD.LCR_INPUTS
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'LCR calculation inputs: HQLA, outflows, inflows (capped), net outflows. One row per entity+currency.'
AS
WITH hqla AS (
    SELECT entity_id, currency, SUM(hqla_usd_capped) AS total_hqla_usd
    FROM LIQUIDITY_DEMO.GOLD.HQLA_BY_LEVEL GROUP BY 1,2
),
nostro_hqla AS (
    SELECT entity_id, currency, SUM(balance_usd) AS nostro_usd
    FROM LIQUIDITY_DEMO.BRONZE.NOSTRO_BALANCES GROUP BY 1,2
),
outflows AS (
    SELECT entity_id, currency, SUM(outflow_30d_usd) AS total_outflows_usd
    FROM LIQUIDITY_DEMO.GOLD.OUTFLOWS_BY_CATEGORY GROUP BY 1,2
),
inflows AS (
    SELECT entity_id, currency, SUM(inflow_30d_usd) AS total_inflows_raw_usd
    FROM LIQUIDITY_DEMO.GOLD.INFLOWS_BY_CATEGORY GROUP BY 1,2
),
combined AS (
    SELECT
        COALESCE(h.entity_id, o.entity_id) AS entity_id,
        COALESCE(h.currency,  o.currency)  AS currency,
        COALESCE(h.total_hqla_usd, 0) + COALESCE(n.nostro_usd, 0) AS total_hqla_usd,
        COALESCE(o.total_outflows_usd,    0)                       AS total_outflows_usd,
        COALESCE(i.total_inflows_raw_usd, 0)                       AS total_inflows_raw_usd
    FROM hqla h
    FULL OUTER JOIN nostro_hqla n ON h.entity_id = n.entity_id AND h.currency = n.currency
    FULL OUTER JOIN outflows    o ON h.entity_id = o.entity_id AND h.currency = o.currency
    FULL OUTER JOIN inflows     i ON COALESCE(h.entity_id,o.entity_id) = i.entity_id
                                 AND COALESCE(h.currency,o.currency)   = i.currency
)
SELECT entity_id, currency, total_hqla_usd, total_outflows_usd, total_inflows_raw_usd,
       LEAST(total_inflows_raw_usd, total_outflows_usd * 0.75) AS total_inflows_capped_usd,
       total_outflows_usd - LEAST(total_inflows_raw_usd, total_outflows_usd * 0.75) AS net_cash_outflows_usd,
       IFF((total_outflows_usd - LEAST(total_inflows_raw_usd, total_outflows_usd * 0.75)) > 0,
           total_hqla_usd / (total_outflows_usd - LEAST(total_inflows_raw_usd, total_outflows_usd * 0.75)),
           NULL) AS lcr_ratio,
       IFF((total_outflows_usd - LEAST(total_inflows_raw_usd, total_outflows_usd * 0.75)) > 0,
           total_hqla_usd / (total_outflows_usd - LEAST(total_inflows_raw_usd, total_outflows_usd * 0.75)) >= 1.0,
           NULL) AS lcr_compliant,
       CURRENT_DATE() AS calculation_date
FROM combined
WHERE total_outflows_usd > 0;

CREATE OR REPLACE DYNAMIC TABLE GOLD.TRADITIONAL_RATIO_INPUTS
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'Current, Quick and Cash ratio inputs — components with maturity < 1yr'
AS
WITH components AS (
    SELECT entity_id, currency, SUM(balance_usd) AS amount_usd, 'CASH' AS component
    FROM LIQUIDITY_DEMO.BRONZE.NOSTRO_BALANCES GROUP BY 1,2
    UNION ALL
    SELECT entity_id, currency, SUM(market_value_usd), 'SHORT_TERM_SECURITIES'
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_SECURITIES WHERE days_to_maturity BETWEEN 0 AND 365
    GROUP BY 1,2
    UNION ALL
    SELECT entity_id, currency, SUM(market_value_usd), 'NEAR_CASH_90D'
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_SECURITIES WHERE days_to_maturity BETWEEN 0 AND 90
    GROUP BY 1,2
    UNION ALL
    SELECT entity_id, currency, SUM(amount_local), 'TRADE_RECEIVABLES'
    FROM LIQUIDITY_DEMO.BRONZE.TRADE_RECEIVABLES_PAYABLES
    WHERE direction = 'RECEIVABLE' AND status = 'PENDING' GROUP BY 1,2
    UNION ALL
    SELECT entity_id, currency, SUM(notional_usd), 'REVERSE_REPOS_LT_1YR'
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_REPOS
    WHERE direction = 'REVERSE_REPO' AND days_to_end BETWEEN 0 AND 365 GROUP BY 1,2
    UNION ALL
    SELECT entity_id, currency, SUM(amount_usd), 'CURRENT_DEPOSITS'
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_DEPOSITS
    WHERE days_to_maturity BETWEEN 0 AND 365 OR days_to_maturity = 0 GROUP BY 1,2
    UNION ALL
    SELECT entity_id, currency, SUM(amount_usd), 'CURRENT_WHOLESALE'
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_WHOLESALE_FUNDING WHERE days_to_maturity BETWEEN 0 AND 365 GROUP BY 1,2
    UNION ALL
    SELECT entity_id, currency, SUM(notional_usd), 'CURRENT_REPOS'
    FROM LIQUIDITY_DEMO.SILVER.ENRICHED_REPOS WHERE direction = 'REPO' AND days_to_end BETWEEN 0 AND 365 GROUP BY 1,2
    UNION ALL
    SELECT entity_id, currency, SUM(amount_local), 'TRADE_PAYABLES'
    FROM LIQUIDITY_DEMO.BRONZE.TRADE_RECEIVABLES_PAYABLES
    WHERE direction = 'PAYABLE' AND status = 'PENDING' GROUP BY 1,2
)
SELECT entity_id, currency,
       SUM(CASE WHEN component IN ('CASH','SHORT_TERM_SECURITIES','TRADE_RECEIVABLES','REVERSE_REPOS_LT_1YR') THEN amount_usd ELSE 0 END) AS current_assets_usd,
       SUM(CASE WHEN component IN ('CASH','SHORT_TERM_SECURITIES','TRADE_RECEIVABLES')                         THEN amount_usd ELSE 0 END) AS quick_assets_usd,
       SUM(CASE WHEN component IN ('CASH','NEAR_CASH_90D')                                                     THEN amount_usd ELSE 0 END) AS cash_and_equivalents_usd,
       SUM(CASE WHEN component IN ('CURRENT_DEPOSITS','CURRENT_WHOLESALE','CURRENT_REPOS','TRADE_PAYABLES')    THEN amount_usd ELSE 0 END) AS current_liabilities_usd,
       CURRENT_DATE() AS calculation_date
FROM components GROUP BY 1,2;

CREATE OR REPLACE DYNAMIC TABLE GOLD.WAM_WAL_INPUTS
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'WAM and WAL calculation inputs per entity, currency and HQLA level'
AS
SELECT entity_id, currency, hqla_level, instrument_type,
       COUNT(*) AS position_count,
       SUM(market_value_usd)                              AS total_market_value_usd,
       SUM(market_value_usd * GREATEST(wam_days, 0))      AS wam_numerator,
       SUM(market_value_usd * GREATEST(wal_days, 0))      AS wal_numerator,
       CASE WHEN SUM(market_value_usd) > 0
            THEN SUM(market_value_usd * GREATEST(wam_days, 0)) / SUM(market_value_usd) END AS wam_days,
       CASE WHEN SUM(market_value_usd) > 0
            THEN SUM(market_value_usd * GREATEST(wal_days, 0)) / SUM(market_value_usd) END AS wal_days,
       CASE WHEN SUM(market_value_usd) > 0
            THEN SUM(market_value_usd * GREATEST(wam_days, 0)) / SUM(market_value_usd) / 365.0 END AS wam_years,
       CASE WHEN SUM(market_value_usd) > 0
            THEN SUM(market_value_usd * GREATEST(wal_days, 0)) / SUM(market_value_usd) / 365.0 END AS wal_years,
       CURRENT_DATE() AS calculation_date
FROM LIQUIDITY_DEMO.SILVER.ENRICHED_SECURITIES
WHERE market_value_usd > 0 AND wam_days > 0
GROUP BY 1,2,3,4;

SELECT 'Gold tables created' AS status;
