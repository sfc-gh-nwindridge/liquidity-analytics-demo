USE ROLE ACCOUNTADMIN;
USE DATABASE LIQUIDITY_DEMO;
USE WAREHOUSE LIQUIDITY_WH;

-- ── Scenario LCR results table ──────────────────────────────
CREATE OR REPLACE TABLE SCENARIOS.SCENARIO_LCR_RESULTS (
    scenario_id                 VARCHAR(60),
    framework                   VARCHAR(20),
    entity_id                   VARCHAR(20),
    currency                    VARCHAR(5),
    total_hqla_usd              FLOAT,
    total_outflows_usd          FLOAT,
    total_inflows_capped_usd    FLOAT,
    net_cash_outflows_usd       FLOAT,
    lcr_ratio                   FLOAT,
    lcr_pct                     FLOAT,
    lcr_compliant               BOOLEAN,
    execution_seconds           FLOAT,
    run_timestamp               TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'LCR results for each scenario + framework combination';

-- ── Scenario comparison view: BAU vs all scenarios ─────────
CREATE OR REPLACE VIEW SCENARIOS.SCENARIO_COMPARISON AS
SELECT
    bau.entity_id,
    bau.currency,
    bau.lcr_pct                                                AS bau_lcr_pct,
    MAX(CASE WHEN s.scenario_id = 'BASEL_STRESS'     THEN s.lcr_pct END) AS basel_stress_lcr_pct,
    MAX(CASE WHEN s.scenario_id = 'RATE_SHOCK_300BP' THEN s.lcr_pct END) AS rate_shock_lcr_pct,
    MAX(CASE WHEN s.scenario_id = 'COMBINED_STRESS'  THEN s.lcr_pct END) AS combined_stress_lcr_pct,
    MAX(CASE WHEN s.scenario_id = 'BASEL_STRESS'     THEN s.lcr_pct - bau.lcr_pct END) AS basel_change,
    MAX(CASE WHEN s.scenario_id = 'RATE_SHOCK_300BP' THEN s.lcr_pct - bau.lcr_pct END) AS rate_shock_change,
    MAX(CASE WHEN s.scenario_id = 'COMBINED_STRESS'  THEN s.lcr_pct - bau.lcr_pct END) AS combined_change,
    MIN(CASE WHEN s.scenario_id IN ('BASEL_STRESS','RATE_SHOCK_300BP','COMBINED_STRESS')
             THEN s.lcr_compliant END)                         AS compliant_under_worst_stress
FROM (
    SELECT entity_id, currency, ROUND(lcr_ratio*100,1) AS lcr_pct
    FROM LIQUIDITY_DEMO.GOLD.LCR_INPUTS
    WHERE net_cash_outflows_usd > 0
) bau
LEFT JOIN SCENARIOS.SCENARIO_LCR_RESULTS s
  ON bau.entity_id = s.entity_id AND bau.currency = s.currency
GROUP BY 1,2,3
ORDER BY 1,2;

-- ── Group-level comparison view ──────────────────────────────
CREATE OR REPLACE VIEW SCENARIOS.GROUP_SCENARIO_COMPARISON AS
SELECT
    scenario_id,
    framework,
    ROUND(SUM(total_hqla_usd)/1e9,        1) AS hqla_bn,
    ROUND(SUM(total_outflows_usd)/1e9,     1) AS outflows_bn,
    ROUND(SUM(total_inflows_capped_usd)/1e9,1) AS inflows_capped_bn,
    ROUND(SUM(net_cash_outflows_usd)/1e9,  1) AS nco_bn,
    ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100, 1) AS group_lcr_pct,
    MAX(run_timestamp)                         AS run_at
FROM SCENARIOS.SCENARIO_LCR_RESULTS
GROUP BY 1,2
ORDER BY group_lcr_pct DESC;

SELECT 'Scenario results infrastructure ready' AS status;
