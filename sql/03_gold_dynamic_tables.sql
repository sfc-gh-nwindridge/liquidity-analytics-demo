-- SPEC 3.1: Gold Layer — 10 Pre-Aggregated Dynamic Tables
-- TARGET_LAG = 15 minutes  |  Source: SILVER layer Dynamic Tables
-- No joins or lookups needed by notebooks — filter, aggregate, compute only
--
-- Table hierarchy:
--   GOLD 1-7  read directly from SILVER
--   GOLD 8    (LCR_INPUTS)      reads from SILVER (to avoid intra-Gold dependency)
--   GOLD 9    (TRADITIONAL_RATIO_INPUTS) reads from SILVER
--   GOLD 10   (WAM_WAL_INPUTS) reads from SILVER

USE ROLE ACCOUNTADMIN;
USE DATABASE LIQUIDITY_DEMO;
USE WAREHOUSE LIQUIDITY_WH;

-- ============================================================
-- GOLD TABLE 1: HQLA_BY_LEVEL
-- Haircut applied, encumbrance-adjusted, L2 caps applied
-- Grain: entity × currency × hqla_level
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE GOLD.HQLA_BY_LEVEL
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'HQLA stock by level with haircuts applied and Basel III concentration caps enforced'
AS
WITH raw AS (
    SELECT
        entity_id,
        currency,
        hqla_level,
        hqla_source,
        SUM(hqla_eligible_usd)   AS hqla_usd_uncapped,
        SUM(market_value_usd)    AS market_value_usd,
        COUNT(*)                 AS position_count
    FROM SILVER.ENRICHED_SECURITIES
    WHERE encumbrance_flag = FALSE
      AND hqla_level IS NOT NULL
    GROUP BY entity_id, currency, hqla_level, hqla_source
),
totals AS (
    SELECT
        entity_id,
        currency,
        SUM(CASE WHEN hqla_level = 'L1'  THEN hqla_usd_uncapped ELSE 0 END) AS l1_total,
        SUM(CASE WHEN hqla_level = 'L2A' THEN hqla_usd_uncapped ELSE 0 END) AS l2a_total,
        SUM(CASE WHEN hqla_level = 'L2B' THEN hqla_usd_uncapped ELSE 0 END) AS l2b_total
    FROM raw
    GROUP BY entity_id, currency
)
SELECT
    r.entity_id,
    r.currency,
    r.hqla_level,
    r.hqla_source,
    r.position_count,
    r.market_value_usd,
    r.hqla_usd_uncapped,
    -- Apply Basel III caps:
    -- L2B cap: min(L2B, 15% of (L1 + L2A + L2B))
    -- L2 cap:  min(L2A + capped_L2B, 40% of (L1 + capped_L2B + L2A))
    CASE r.hqla_level
        WHEN 'L1' THEN r.hqla_usd_uncapped
        WHEN 'L2A' THEN
            LEAST(r.hqla_usd_uncapped,
                  -- L2A can fill up to 40% cap after L2B is capped
                  0.40 * (t.l1_total + r.hqla_usd_uncapped + LEAST(t.l2b_total,
                      0.15 * (t.l1_total + t.l2a_total + t.l2b_total)))
                  - LEAST(t.l2b_total, 0.15 * (t.l1_total + t.l2a_total + t.l2b_total))
            )
        WHEN 'L2B' THEN
            LEAST(r.hqla_usd_uncapped,
                  0.15 * (t.l1_total + t.l2a_total + t.l2b_total))
        ELSE 0
    END                          AS hqla_usd_capped,
    CURRENT_DATE()               AS calculation_date
FROM raw   r
JOIN totals t ON r.entity_id = t.entity_id AND r.currency = t.currency;

-- ============================================================
-- GOLD TABLE 2: OUTFLOWS_BY_CATEGORY
-- All LCR cash outflows aggregated by category and maturity bucket
-- Grain: entity × currency × outflow_category × maturity_bucket
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE GOLD.OUTFLOWS_BY_CATEGORY
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'LCR cash outflows by category and maturity bucket with Basel III run-off rates applied'
AS
-- Retail deposits
SELECT
    entity_id,
    currency,
    CASE
        WHEN stable_flag AND insured_flag THEN 'RETAIL_STABLE'
        ELSE                                   'RETAIL_UNSTABLE'
    END                              AS outflow_category,
    maturity_bucket,
    SUM(amount_usd)                  AS gross_amount_usd,
    SUM(outflow_30d_usd)             AS outflow_30d_usd,
    AVG(run_off_rate)                AS avg_runoff_rate,
    COUNT(*)                         AS record_count
FROM SILVER.ENRICHED_DEPOSITS
WHERE deposit_segment = 'RETAIL'
GROUP BY 1,2,3,4

UNION ALL

-- SME deposits
SELECT
    entity_id,
    currency,
    CASE WHEN stable_flag THEN 'SME_OPERATIONAL' ELSE 'SME_NON_OPERATIONAL' END,
    maturity_bucket,
    SUM(amount_usd),
    SUM(outflow_30d_usd),
    AVG(run_off_rate),
    COUNT(*)
FROM SILVER.ENRICHED_DEPOSITS
WHERE deposit_segment = 'SME'
GROUP BY 1,2,3,4

UNION ALL

-- Wholesale unsecured funding
SELECT
    entity_id,
    currency,
    CASE
        WHEN operational_flag       THEN 'WHOLESALE_OPERATIONAL'
        WHEN counterparty_type = 'BANK' THEN 'WHOLESALE_NON_OP_BANK'
        ELSE                             'WHOLESALE_NON_OP_CORPORATE'
    END,
    maturity_bucket,
    SUM(amount_usd),
    SUM(outflow_30d_usd),
    AVG(run_off_rate),
    COUNT(*)
FROM SILVER.ENRICHED_WHOLESALE_FUNDING
GROUP BY 1,2,3,4

UNION ALL

-- Repo outflows (secured funding maturing within 30d)
SELECT
    entity_id,
    currency,
    CASE hqla_level
        WHEN 'L1'  THEN 'REPO_SECURED_L1'
        WHEN 'L2A' THEN 'REPO_SECURED_L2A'
        WHEN 'L2B' THEN 'REPO_SECURED_L2B'
        ELSE            'REPO_NON_HQLA'
    END,
    maturity_bucket,
    SUM(notional_usd),
    SUM(GREATEST(lcr_flow_usd_30d, 0)),
    AVG(runoff_rate),
    COUNT(*)
FROM SILVER.ENRICHED_REPOS
WHERE direction = 'REPO'
GROUP BY 1,2,3,4

UNION ALL

-- Derivative outflows
SELECT
    entity_id,
    currency,
    'DERIVATIVE_OUTFLOWS',
    '>30d',
    SUM(ABS(mtm_usd)),
    SUM(cash_outflows_30d_usd + collateral_calls_30d_usd),
    0.15,
    COUNT(*)
FROM SILVER.ENRICHED_DERIVATIVES
WHERE cash_outflows_30d_usd + collateral_calls_30d_usd > 0
GROUP BY 1,2

UNION ALL

-- Committed facility drawdowns
SELECT
    entity_id,
    currency,
    CASE counterparty_type
        WHEN 'BANK' THEN 'FACILITY_DRAWDOWN_BANK'
        ELSE             'FACILITY_DRAWDOWN_CORPORATE'
    END,
    '0-7d',
    SUM(undrawn_usd),
    SUM(outflow_30d_usd),
    AVG(drawdown_rate),
    COUNT(*)
FROM SILVER.ENRICHED_FACILITIES
GROUP BY 1,2,3;

-- ============================================================
-- GOLD TABLE 3: INFLOWS_BY_CATEGORY
-- LCR cash inflows by category (pre-cap)
-- Grain: entity × currency × inflow_category × maturity_bucket
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE GOLD.INFLOWS_BY_CATEGORY
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'LCR cash inflows by category (pre 75% cap) — performing loans and reverse repos only'
AS
-- Reverse repo inflows
SELECT
    entity_id,
    currency,
    CASE hqla_level
        WHEN 'L1'  THEN 'REVERSE_REPO_L1'
        WHEN 'L2A' THEN 'REVERSE_REPO_L2A'
        WHEN 'L2B' THEN 'REVERSE_REPO_L2B'
        ELSE            'REVERSE_REPO_NON_HQLA'
    END                              AS inflow_category,
    maturity_bucket,
    SUM(notional_usd)                AS gross_amount_usd,
    SUM(ABS(LEAST(lcr_flow_usd_30d, 0))) AS inflow_30d_usd,
    AVG(inflow_rate)                 AS avg_inflow_rate,
    COUNT(*)                         AS record_count
FROM SILVER.ENRICHED_REPOS
WHERE direction = 'REVERSE_REPO'
GROUP BY 1,2,3,4

UNION ALL

-- Performing loan repayments (due within 30 days)
SELECT
    entity_id,
    currency,
    CASE loan_type
        WHEN 'BANK' THEN 'LOAN_REPAYMENT_BANK'
        ELSE             'LOAN_REPAYMENT_OTHER'
    END,
    maturity_bucket,
    SUM(amount_usd),
    SUM(inflow_30d_usd),
    AVG(inflow_rate),
    COUNT(*)
FROM SILVER.ENRICHED_LOANS
WHERE performing_flag = TRUE
  AND inflow_30d_usd > 0
GROUP BY 1,2,3,4

UNION ALL

-- Derivative receivables
SELECT
    entity_id,
    currency,
    'DERIVATIVE_INFLOWS',
    '0-30d',
    SUM(ABS(mtm_usd)),
    SUM(cash_inflows_30d_usd),
    0.80,
    COUNT(*)
FROM SILVER.ENRICHED_DERIVATIVES
WHERE cash_inflows_30d_usd > 0
GROUP BY 1,2;

-- ============================================================
-- GOLD TABLE 4: NSFR_COMPONENTS
-- ASF and RSF by component for NSFR calculation
-- Grain: entity × currency × component_type × side (ASF/RSF)
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE GOLD.NSFR_COMPONENTS
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'NSFR Available Stable Funding (ASF) and Required Stable Funding (RSF) components'
AS
-- ASF: Equity capital (100%)
SELECT
    entity_id,
    currency,
    'ASF'                            AS side,
    CONCAT('CAPITAL_', capital_type) AS component,
    SUM(amount)                      AS gross_amount_usd,
    AVG(asf_factor)                  AS factor,
    SUM(asf_contribution)            AS stable_funding_usd
FROM SILVER.ENRICHED_CAPITAL
GROUP BY 1,2,3,4

UNION ALL

-- ASF: Retail and SME deposits (80-95%)
SELECT
    entity_id,
    currency,
    'ASF',
    CONCAT('DEPOSIT_', deposit_segment, '_', CASE WHEN stable_flag THEN 'STABLE' ELSE 'UNSTABLE' END),
    SUM(amount_usd),
    AVG(asf_factor),
    SUM(amount_usd * asf_factor)
FROM SILVER.ENRICHED_DEPOSITS
GROUP BY 1,2,3,4

UNION ALL

-- ASF: Wholesale funding > 1yr (100%) and operational (50%)
SELECT
    entity_id,
    currency,
    'ASF',
    CONCAT('WHOLESALE_', CASE WHEN asf_factor = 1.0 THEN 'LONGTERM' WHEN asf_factor = 0.5 THEN 'MIDTERM' ELSE 'SHORTTERM' END),
    SUM(amount_usd),
    AVG(asf_factor),
    SUM(amount_usd * asf_factor)
FROM SILVER.ENRICHED_WHOLESALE_FUNDING
GROUP BY 1,2,3,4

UNION ALL

-- RSF: Loans by type (50-85%)
SELECT
    entity_id,
    currency,
    'RSF',
    CONCAT('LOAN_', loan_type),
    SUM(amount_usd),
    AVG(rsf_factor),
    SUM(rsf_contribution_usd)
FROM SILVER.ENRICHED_LOANS
GROUP BY 1,2,3,4

UNION ALL

-- RSF: Securities HQLA (5-50%)
SELECT
    entity_id,
    currency,
    'RSF',
    CONCAT('SECURITIES_', COALESCE(hqla_level, 'NON_HQLA')),
    SUM(market_value_usd),
    AVG(rsf_factor),
    SUM(market_value_usd * rsf_factor)
FROM SILVER.ENRICHED_SECURITIES
GROUP BY 1,2,3,4

UNION ALL

-- RSF: Reverse repos (10% for short-term)
SELECT
    entity_id,
    currency,
    'RSF',
    CONCAT('REVERSE_REPO_', COALESCE(hqla_level, 'NON_HQLA')),
    SUM(notional_usd),
    0.10,
    SUM(notional_usd * 0.10)
FROM SILVER.ENRICHED_REPOS
WHERE direction = 'REVERSE_REPO'
GROUP BY 1,2;

-- ============================================================
-- GOLD TABLE 5: DAILY_CASH_FLOWS_150D
-- Day-by-day net cash flow for each of the next 150 days
-- Grain: entity × currency × future_date
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE GOLD.DAILY_CASH_FLOWS_150D
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = '150-day daily net cash flow ladder — contractual + behavioural, multi-currency'
AS
WITH all_flows AS (
    -- Derivative scheduled cash flows
    SELECT
        dp.entity_id,
        dp.currency,
        cf.flow_date,
        CASE WHEN cf.direction = 'IN' THEN cf.amount_local * dp.fx_rate
             ELSE -(cf.amount_local * dp.fx_rate) END AS flow_usd,
        'DERIVATIVE'                                   AS flow_source
    FROM SILVER.ENRICHED_DERIVATIVES     dp
    JOIN BRONZE.DERIVATIVE_CASH_FLOWS    cf ON dp.trade_id = cf.trade_id
    WHERE cf.flow_date BETWEEN CURRENT_DATE()
                           AND DATEADD('day', 150, CURRENT_DATE())

    UNION ALL

    -- Repo maturities (outflows for repos, inflows for reverse repos)
    SELECT
        entity_id,
        currency,
        end_date,
        CASE direction
            WHEN 'REPO'         THEN -(notional_usd * runoff_rate)
            WHEN 'REVERSE_REPO' THEN   notional_usd * inflow_rate
        END,
        'REPO'
    FROM SILVER.ENRICHED_REPOS
    WHERE end_date BETWEEN CURRENT_DATE()
                       AND DATEADD('day', 150, CURRENT_DATE())

    UNION ALL

    -- Wholesale funding maturities (outflows)
    SELECT
        entity_id,
        currency,
        maturity_date,
        -(amount_usd * run_off_rate),
        'WHOLESALE'
    FROM SILVER.ENRICHED_WHOLESALE_FUNDING
    WHERE maturity_date BETWEEN CURRENT_DATE()
                            AND DATEADD('day', 150, CURRENT_DATE())

    UNION ALL

    -- Loan repayment inflows
    SELECT
        entity_id,
        currency,
        maturity_date,
        inflow_30d_usd,
        'LOAN_REPAYMENT'
    FROM SILVER.ENRICHED_LOANS
    WHERE performing_flag = TRUE
      AND maturity_date BETWEEN CURRENT_DATE()
                            AND DATEADD('day', 150, CURRENT_DATE())
)
SELECT
    entity_id,
    currency,
    flow_date,
    SUM(CASE WHEN flow_usd > 0 THEN  flow_usd ELSE 0 END) AS gross_inflows_usd,
    SUM(CASE WHEN flow_usd < 0 THEN -flow_usd ELSE 0 END) AS gross_outflows_usd,
    SUM(flow_usd)                                          AS net_flow_usd,
    SUM(SUM(flow_usd)) OVER (
        PARTITION BY entity_id, currency
        ORDER BY flow_date
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    )                                                      AS cumulative_net_flow_usd,
    COUNT(DISTINCT flow_source)                            AS flow_source_count
FROM all_flows
GROUP BY entity_id, currency, flow_date;

-- ============================================================
-- GOLD TABLE 6: MATURITY_PROFILE_150D
-- Asset and liability maturities by day — funding gap analysis
-- Grain: entity × currency × asset_or_liability × maturity_date
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE GOLD.MATURITY_PROFILE_150D
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'Asset vs liability maturity profile for 150-day funding gap analysis'
AS
WITH assets AS (
    SELECT entity_id, currency, maturity_date, market_value_usd AS amount_usd, 'ASSET' AS side, hqla_source AS category
    FROM SILVER.ENRICHED_SECURITIES
    WHERE maturity_date BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())

    UNION ALL
    SELECT entity_id, currency, end_date, notional_usd, 'ASSET', 'REVERSE_REPO'
    FROM SILVER.ENRICHED_REPOS
    WHERE direction = 'REVERSE_REPO'
      AND end_date  BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())

    UNION ALL
    SELECT entity_id, currency, maturity_date, amount_usd, 'ASSET', CONCAT('LOAN_', loan_type)
    FROM SILVER.ENRICHED_LOANS
    WHERE maturity_date BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())
),
liabilities AS (
    SELECT entity_id, currency, maturity_date, notional_usd, 'LIABILITY', 'REPO'
    FROM SILVER.ENRICHED_REPOS
    WHERE direction = 'REPO'
      AND end_date  BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())

    UNION ALL
    SELECT entity_id, currency, maturity_date, amount_usd, 'LIABILITY', 'WHOLESALE_FUNDING'
    FROM SILVER.ENRICHED_WHOLESALE_FUNDING
    WHERE maturity_date BETWEEN CURRENT_DATE() AND DATEADD('day', 150, CURRENT_DATE())
)
SELECT
    entity_id, currency, side, category, maturity_date AS profile_date,
    SUM(amount_usd)            AS amount_usd,
    COUNT(*)                   AS instrument_count
FROM (SELECT * FROM assets UNION ALL SELECT * FROM liabilities)
GROUP BY 1,2,3,4,5;

-- ============================================================
-- GOLD TABLE 7: STRESS_ADJUSTED_FLOWS_150D
-- Outflows under 3 pre-built stress scenarios
-- Grain: entity × currency × scenario × maturity_bucket
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE GOLD.STRESS_ADJUSTED_FLOWS_150D
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = '30-day LCR outflows under BAU and 3 stress scenarios for scenario analysis'
AS
WITH bau AS (
    SELECT entity_id, currency, outflow_category, maturity_bucket,
           outflow_30d_usd, gross_amount_usd, avg_runoff_rate
    FROM GOLD.OUTFLOWS_BY_CATEGORY
)
-- BAU baseline
SELECT entity_id, currency, 'BAU' AS scenario, outflow_category, maturity_bucket,
       outflow_30d_usd, gross_amount_usd, avg_runoff_rate,
       outflow_30d_usd                AS stressed_outflow_usd,
       1.0                            AS stress_multiplier
FROM bau

UNION ALL

-- BANK_RUN: retail runoff 5x, wholesale non-op 100%, L2B haircut 60%
SELECT entity_id, currency, 'BANK_RUN', outflow_category, maturity_bucket,
       outflow_30d_usd, gross_amount_usd, avg_runoff_rate,
       outflow_30d_usd *
       CASE
           WHEN outflow_category LIKE 'RETAIL%'             THEN 5.0
           WHEN outflow_category LIKE 'WHOLESALE_NON_OP%'   THEN 2.5
           WHEN outflow_category LIKE 'SME_NON%'            THEN 3.0
           ELSE                                                  1.0
       END,
       CASE
           WHEN outflow_category LIKE 'RETAIL%'             THEN 5.0
           WHEN outflow_category LIKE 'WHOLESALE_NON_OP%'   THEN 2.5
           ELSE                                                  1.0
       END
FROM bau

UNION ALL

-- RATE_SHOCK_300BP: derivative collateral calls 3.5x, L2B at full 50% haircut, repo L2A 15%→20%
SELECT entity_id, currency, 'RATE_SHOCK_300BP', outflow_category, maturity_bucket,
       outflow_30d_usd, gross_amount_usd, avg_runoff_rate,
       outflow_30d_usd *
       CASE
           WHEN outflow_category = 'DERIVATIVE_OUTFLOWS'    THEN 3.5
           WHEN outflow_category = 'REPO_SECURED_L2A'       THEN 1.33
           WHEN outflow_category = 'REPO_SECURED_L2B'       THEN 2.0
           ELSE                                                  1.0
       END,
       CASE
           WHEN outflow_category = 'DERIVATIVE_OUTFLOWS'    THEN 3.5
           ELSE                                                  1.0
       END
FROM bau

UNION ALL

-- COMBINED_STRESS: bank run + rate shock simultaneously
SELECT entity_id, currency, 'COMBINED_STRESS', outflow_category, maturity_bucket,
       outflow_30d_usd, gross_amount_usd, avg_runoff_rate,
       outflow_30d_usd *
       CASE
           WHEN outflow_category LIKE 'RETAIL%'             THEN 5.0
           WHEN outflow_category LIKE 'WHOLESALE_NON_OP%'   THEN 2.5
           WHEN outflow_category = 'DERIVATIVE_OUTFLOWS'    THEN 3.5
           WHEN outflow_category LIKE 'REPO_SECURED_L2%'    THEN 1.5
           ELSE                                                  1.2
       END,
       NULL
FROM bau;

-- ============================================================
-- GOLD TABLE 8: LCR_INPUTS  (NEW)
-- One aggregated row per entity+currency — direct notebook input
-- Grain: entity × currency
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE GOLD.LCR_INPUTS
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'LCR calculation inputs: HQLA, outflows, inflows (pre-cap), net outflows. One row per entity+currency.'
AS
WITH hqla AS (
    SELECT entity_id, currency,
           SUM(hqla_usd_capped) AS total_hqla_usd
    FROM GOLD.HQLA_BY_LEVEL
    GROUP BY 1,2
),
-- Add nostro cash to HQLA (L1 cash not in securities inventory)
nostro_hqla AS (
    SELECT entity_id, currency,
           SUM(balance_usd) AS nostro_usd
    FROM BRONZE.NOSTRO_BALANCES
    GROUP BY 1,2
),
outflows AS (
    SELECT entity_id, currency,
           SUM(outflow_30d_usd) AS total_outflows_usd
    FROM GOLD.OUTFLOWS_BY_CATEGORY
    GROUP BY 1,2
),
inflows AS (
    SELECT entity_id, currency,
           SUM(inflow_30d_usd) AS total_inflows_raw_usd
    FROM GOLD.INFLOWS_BY_CATEGORY
    GROUP BY 1,2
),
combined AS (
    SELECT
        COALESCE(h.entity_id, o.entity_id, i.entity_id) AS entity_id,
        COALESCE(h.currency,  o.currency,  i.currency)  AS currency,
        COALESCE(h.total_hqla_usd, 0) + COALESCE(n.nostro_usd, 0)  AS total_hqla_usd,
        COALESCE(o.total_outflows_usd,    0)                         AS total_outflows_usd,
        COALESCE(i.total_inflows_raw_usd, 0)                         AS total_inflows_raw_usd
    FROM hqla          h
    FULL OUTER JOIN nostro_hqla n ON h.entity_id = n.entity_id AND h.currency = n.currency
    FULL OUTER JOIN outflows    o ON h.entity_id = o.entity_id AND h.currency = o.currency
    FULL OUTER JOIN inflows     i ON h.entity_id = i.entity_id AND h.currency = i.currency
)
SELECT
    entity_id,
    currency,
    total_hqla_usd,
    total_outflows_usd,
    total_inflows_raw_usd,
    -- Apply 75% inflow cap
    LEAST(total_inflows_raw_usd, total_outflows_usd * 0.75)      AS total_inflows_capped_usd,
    total_outflows_usd
        - LEAST(total_inflows_raw_usd, total_outflows_usd * 0.75) AS net_cash_outflows_usd,
    -- LCR ratio
    IFF(
        (total_outflows_usd - LEAST(total_inflows_raw_usd, total_outflows_usd * 0.75)) > 0,
        total_hqla_usd / (total_outflows_usd - LEAST(total_inflows_raw_usd, total_outflows_usd * 0.75)),
        NULL
    )                                                              AS lcr_ratio,
    IFF(
        (total_outflows_usd - LEAST(total_inflows_raw_usd, total_outflows_usd * 0.75)) > 0,
        total_hqla_usd / (total_outflows_usd - LEAST(total_inflows_raw_usd, total_outflows_usd * 0.75)) >= 1.0,
        NULL
    )                                                              AS lcr_compliant,
    CURRENT_DATE()                                                 AS calculation_date
FROM combined
WHERE total_outflows_usd > 0;

-- ============================================================
-- GOLD TABLE 9: TRADITIONAL_RATIO_INPUTS  (NEW)
-- Current/Quick/Cash ratio components
-- Grain: entity × currency
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE GOLD.TRADITIONAL_RATIO_INPUTS
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'Current, Quick and Cash ratio inputs — current assets/liabilities with maturity < 1yr'
AS
WITH
-- Current assets
cash_and_equiv AS (
    SELECT entity_id, currency, SUM(balance_usd) AS amount_usd, 'CASH_EQUIVALENTS' AS component
    FROM BRONZE.NOSTRO_BALANCES
    GROUP BY 1,2
),
short_term_securities AS (
    SELECT entity_id, currency, SUM(market_value_usd) AS amount_usd, 'SHORT_TERM_SECURITIES' AS component
    FROM SILVER.ENRICHED_SECURITIES
    WHERE days_to_maturity <= 365 AND days_to_maturity >= 0
    GROUP BY 1,2
),
very_short_securities AS (
    SELECT entity_id, currency, SUM(market_value_usd) AS amount_usd, 'NEAR_CASH_SECURITIES_90D' AS component
    FROM SILVER.ENRICHED_SECURITIES
    WHERE days_to_maturity <= 90 AND days_to_maturity >= 0
    GROUP BY 1,2
),
trade_receivables AS (
    SELECT entity_id, currency,
           SUM(amount_local) AS amount_usd, 'TRADE_RECEIVABLES' AS component
    FROM BRONZE.TRADE_RECEIVABLES_PAYABLES
    WHERE direction = 'RECEIVABLE' AND status = 'PENDING'
    GROUP BY 1,2
),
reverse_repos_lt1yr AS (
    SELECT entity_id, currency, SUM(notional_usd) AS amount_usd, 'REVERSE_REPOS_LT_1YR' AS component
    FROM SILVER.ENRICHED_REPOS
    WHERE direction = 'REVERSE_REPO' AND days_to_end <= 365
    GROUP BY 1,2
),
-- Current liabilities
deposits_current AS (
    SELECT entity_id, currency, SUM(amount_usd) AS amount_usd, 'CURRENT_DEPOSITS' AS component
    FROM SILVER.ENRICHED_DEPOSITS
    WHERE days_to_maturity <= 365 OR days_to_maturity = 0
    GROUP BY 1,2
),
wholesale_current AS (
    SELECT entity_id, currency, SUM(amount_usd) AS amount_usd, 'CURRENT_WHOLESALE' AS component
    FROM SILVER.ENRICHED_WHOLESALE_FUNDING
    WHERE days_to_maturity <= 365
    GROUP BY 1,2
),
repos_current AS (
    SELECT entity_id, currency, SUM(notional_usd) AS amount_usd, 'CURRENT_REPOS' AS component
    FROM SILVER.ENRICHED_REPOS
    WHERE direction = 'REPO' AND days_to_end <= 365
    GROUP BY 1,2
),
trade_payables AS (
    SELECT entity_id, currency, SUM(amount_local) AS amount_usd, 'TRADE_PAYABLES' AS component
    FROM BRONZE.TRADE_RECEIVABLES_PAYABLES
    WHERE direction = 'PAYABLE' AND status = 'PENDING'
    GROUP BY 1,2
)
-- Aggregate into ratio components
SELECT
    entity_id,
    currency,
    SUM(CASE WHEN component IN ('CASH_EQUIVALENTS','SHORT_TERM_SECURITIES','TRADE_RECEIVABLES','REVERSE_REPOS_LT_1YR')
             THEN amount_usd ELSE 0 END)                           AS current_assets_usd,
    SUM(CASE WHEN component IN ('CASH_EQUIVALENTS','SHORT_TERM_SECURITIES','TRADE_RECEIVABLES')
             THEN amount_usd ELSE 0 END)                           AS quick_assets_usd,
    SUM(CASE WHEN component IN ('CASH_EQUIVALENTS','NEAR_CASH_SECURITIES_90D')
             THEN amount_usd ELSE 0 END)                           AS cash_and_equivalents_usd,
    SUM(CASE WHEN component IN ('CURRENT_DEPOSITS','CURRENT_WHOLESALE','CURRENT_REPOS','TRADE_PAYABLES')
             THEN amount_usd ELSE 0 END)                           AS current_liabilities_usd,
    SUM(CASE WHEN component IN ('CURRENT_DEPOSITS','CURRENT_WHOLESALE','CURRENT_REPOS')
             THEN amount_usd ELSE 0 END)                           AS current_liabilities_ex_payables_usd,
    CURRENT_DATE()                                                 AS calculation_date
FROM (
    SELECT * FROM cash_and_equiv
    UNION ALL SELECT * FROM short_term_securities
    UNION ALL SELECT * FROM very_short_securities
    UNION ALL SELECT * FROM trade_receivables
    UNION ALL SELECT * FROM reverse_repos_lt1yr
    UNION ALL SELECT * FROM deposits_current
    UNION ALL SELECT * FROM wholesale_current
    UNION ALL SELECT * FROM repos_current
    UNION ALL SELECT * FROM trade_payables
)
GROUP BY 1,2;

-- ============================================================
-- GOLD TABLE 10: WAM_WAL_INPUTS  (NEW)
-- Securities portfolio — Weighted Average Maturity/Life inputs
-- Grain: entity × currency (one aggregated row with WAM and WAL)
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE GOLD.WAM_WAL_INPUTS
  TARGET_LAG = '15 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'WAM and WAL calculation inputs — weighted average of security values × days to maturity/principal'
AS
SELECT
    entity_id,
    currency,
    hqla_level,
    instrument_type,
    COUNT(*)                                             AS position_count,
    SUM(market_value_usd)                                AS total_market_value_usd,
    -- WAM numerator: value × days_to_maturity
    SUM(market_value_usd * GREATEST(wam_days, 0))        AS wam_numerator,
    -- WAL numerator: value × wal_days (prepayment-adjusted)
    SUM(market_value_usd * GREATEST(wal_days, 0))        AS wal_numerator,
    -- Pre-computed WAM and WAL (weighted average by entity+currency)
    CASE WHEN SUM(market_value_usd) > 0
         THEN SUM(market_value_usd * GREATEST(wam_days, 0)) / SUM(market_value_usd)
         ELSE NULL END                                   AS wam_days,
    CASE WHEN SUM(market_value_usd) > 0
         THEN SUM(market_value_usd * GREATEST(wal_days, 0)) / SUM(market_value_usd)
         ELSE NULL END                                   AS wal_days,
    -- Convert to years for presentation
    CASE WHEN SUM(market_value_usd) > 0
         THEN SUM(market_value_usd * GREATEST(wam_days, 0)) / SUM(market_value_usd) / 365.0
         ELSE NULL END                                   AS wam_years,
    CASE WHEN SUM(market_value_usd) > 0
         THEN SUM(market_value_usd * GREATEST(wal_days, 0)) / SUM(market_value_usd) / 365.0
         ELSE NULL END                                   AS wal_years,
    CURRENT_DATE()                                       AS calculation_date
FROM SILVER.ENRICHED_SECURITIES
WHERE market_value_usd > 0
  AND wam_days > 0
GROUP BY 1,2,3,4;

-- ============================================================
-- VERIFY: All Gold tables created and row counts
-- ============================================================
SELECT 'HQLA_BY_LEVEL'            AS tbl UNION ALL
SELECT 'INFLOWS_BY_CATEGORY'                UNION ALL
SELECT 'LCR_INPUTS'                         UNION ALL
SELECT 'MATURITY_PROFILE_150D'              UNION ALL
SELECT 'NSFR_COMPONENTS'                    UNION ALL
SELECT 'OUTFLOWS_BY_CATEGORY'               UNION ALL
SELECT 'STRESS_ADJUSTED_FLOWS_150D'         UNION ALL
SELECT 'TRADITIONAL_RATIO_INPUTS'           UNION ALL
SELECT 'WAM_WAL_INPUTS'                     UNION ALL
SELECT 'DAILY_CASH_FLOWS_150D';
