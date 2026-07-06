USE ROLE ACCOUNTADMIN;
USE DATABASE LIQUIDITY_DEMO;
USE WAREHOUSE LIQUIDITY_WH;

-- Scale down wholesale funding amounts by another 45% to reduce outflows to ~$100B
UPDATE BRONZE.UNSECURED_WHOLESALE_FUNDING
SET amount = amount * 0.45;

-- Scale down interbank deposits proportionally
UPDATE BRONZE.INTERBANK_DEPOSITS
SET amount = amount * 0.45;

-- Refresh Silver → Gold pipeline
ALTER DYNAMIC TABLE SILVER.ENRICHED_WHOLESALE_FUNDING REFRESH;
ALTER DYNAMIC TABLE GOLD.OUTFLOWS_BY_CATEGORY         REFRESH;
ALTER DYNAMIC TABLE GOLD.INFLOWS_BY_CATEGORY          REFRESH;
ALTER DYNAMIC TABLE GOLD.NSFR_COMPONENTS              REFRESH;
ALTER DYNAMIC TABLE GOLD.STRESS_ADJUSTED_FLOWS_150D   REFRESH;
ALTER DYNAMIC TABLE GOLD.LCR_INPUTS                   REFRESH;

-- Wait for refresh and check new LCR
SELECT
    ROUND(SUM(total_hqla_usd)/1e9, 1)           AS hqla_bn,
    ROUND(SUM(total_outflows_usd)/1e9, 1)        AS outflows_bn,
    ROUND(SUM(total_inflows_capped_usd)/1e9, 1)  AS inflows_bn,
    ROUND(SUM(net_cash_outflows_usd)/1e9, 1)     AS nco_bn,
    ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100, 0) AS group_lcr_pct
FROM GOLD.LCR_INPUTS;
