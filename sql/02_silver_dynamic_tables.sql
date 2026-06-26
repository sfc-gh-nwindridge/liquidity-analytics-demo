-- SPEC 2.1: Silver Layer — 8 Enriched Dynamic Tables
-- All joins pre-computed, all FX converted, all regulatory factors pre-joined
-- Notebooks never do joins or lookups — they filter, aggregate, and compute only
--
-- Key pre-computations in every table:
--   amount_usd          FX-converted USD amount
--   days_to_maturity    DATEDIFF to maturity
--   maturity_bucket     0-7d / 8-14d / 15-30d / 31-60d / 61-90d / 91-120d / 121-150d / 151-365d / >365d
--   run_off_rate        Basel III outflow rate (pre-joined from REGULATORY_RUNOFF_FACTORS)
--   inflow_rate         Basel III inflow rate
--   asf_factor          NSFR Available Stable Funding factor
--   rsf_factor          NSFR Required Stable Funding factor

USE ROLE ACCOUNTADMIN;
USE DATABASE LIQUIDITY_DEMO;
USE WAREHOUSE LIQUIDITY_WH;

-- ============================================================
-- HELPER MACRO: maturity bucket expression
-- ============================================================
-- Reused in every table via identical CASE expression

-- ============================================================
-- SILVER TABLE 1: ENRICHED_SECURITIES
-- Source: SECURITIES_INVENTORY + PRODUCTS_INSTRUMENTS + ASSET_CLASSIFICATIONS
--         + CURRENCIES + PREPAYMENT_CALL_ASSUMPTIONS
-- Purpose: HQLA computation inputs — LCR, WAM, WAL
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE SILVER.ENRICHED_SECURITIES
  TARGET_LAG = '5 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'Securities holdings enriched with HQLA classification, haircuts, FX, WAM/WAL inputs'
AS
WITH base AS (
    SELECT
        si.position_id,
        si.entity_id,
        si.instrument_id,
        si.custodian,
        si.face_value,
        si.market_value,
        si.currency,
        si.encumbrance_flag,
        si.encumbrance_reason,
        si.snapshot_date,
        pi.type              AS instrument_type,
        pi.isin,
        pi.cusip,
        pi.maturity_date,
        pi.coupon,
        pi.issuer,
        pi.hqla_source,
        pi.is_callable,
        pi.call_date,
        ac.hqla_level,
        ac.haircut_pct,
        ac.rsf_factor,
        COALESCE(fx.fx_rate_to_usd, 1.0) AS fx_rate,
        pa.assumption_type,
        pa.assumption_value  AS prepayment_rate
    FROM BRONZE.SECURITIES_INVENTORY         si
    JOIN BRONZE.PRODUCTS_INSTRUMENTS         pi  ON si.instrument_id  = pi.instrument_id
    JOIN BRONZE.ASSET_CLASSIFICATIONS        ac  ON si.instrument_id  = ac.instrument_id
    JOIN BRONZE.CURRENCIES                   fx  ON si.currency        = fx.currency_code
    LEFT JOIN BRONZE.PREPAYMENT_CALL_ASSUMPTIONS pa
           ON si.instrument_id = pa.instrument_id
          AND pa.scenario_id IS NULL
)
SELECT
    position_id,
    entity_id,
    instrument_id,
    custodian,
    currency,
    face_value,
    market_value,
    market_value * fx_rate                              AS market_value_usd,
    encumbrance_flag,
    encumbrance_reason,
    instrument_type,
    isin,
    cusip,
    maturity_date,
    coupon,
    issuer,
    hqla_source,
    hqla_level,
    is_callable,
    call_date,
    haircut_pct,
    rsf_factor,
    fx_rate,
    DATEDIFF('day', CURRENT_DATE(), maturity_date)      AS days_to_maturity,
    CASE
        WHEN maturity_date IS NULL THEN 'PERPETUAL'
        WHEN DATEDIFF('day', CURRENT_DATE(), maturity_date) <= 7   THEN '0-7d'
        WHEN DATEDIFF('day', CURRENT_DATE(), maturity_date) <= 14  THEN '8-14d'
        WHEN DATEDIFF('day', CURRENT_DATE(), maturity_date) <= 30  THEN '15-30d'
        WHEN DATEDIFF('day', CURRENT_DATE(), maturity_date) <= 60  THEN '31-60d'
        WHEN DATEDIFF('day', CURRENT_DATE(), maturity_date) <= 90  THEN '61-90d'
        WHEN DATEDIFF('day', CURRENT_DATE(), maturity_date) <= 120 THEN '91-120d'
        WHEN DATEDIFF('day', CURRENT_DATE(), maturity_date) <= 150 THEN '121-150d'
        WHEN DATEDIFF('day', CURRENT_DATE(), maturity_date) <= 365 THEN '151-365d'
        ELSE '>365d'
    END                                                 AS maturity_bucket,
    market_value * (1 - haircut_pct)                   AS hqla_adjusted_value,
    market_value * (1 - haircut_pct) * fx_rate          AS hqla_adjusted_value_usd,
    IFF(encumbrance_flag = FALSE, market_value * (1 - haircut_pct) * fx_rate, 0)
                                                        AS hqla_eligible_usd,
    -- WAM: days to maturity (for this position weighted by value)
    DATEDIFF('day', CURRENT_DATE(), maturity_date)      AS wam_days,
    -- WAL: use prepayment-adjusted life for RMBS/callables, else same as WAM
    CASE
        WHEN instrument_type = 'RMBS' AND prepayment_rate IS NOT NULL
            THEN LEAST(
                DATEDIFF('day', CURRENT_DATE(), maturity_date),
                CAST(365.0 / prepayment_rate AS INTEGER)
            )
        WHEN is_callable = TRUE AND assumption_type = 'CALL_PROBABILITY' AND prepayment_rate > 0.5
            THEN COALESCE(
                DATEDIFF('day', CURRENT_DATE(), call_date),
                DATEDIFF('day', CURRENT_DATE(), maturity_date)
            )
        ELSE DATEDIFF('day', CURRENT_DATE(), maturity_date)
    END                                                 AS wal_days,
    snapshot_date
FROM base;

-- ============================================================
-- SILVER TABLE 2: ENRICHED_REPOS
-- Source: REPOS + ASSET_CLASSIFICATIONS + COUNTERPARTIES
--         + REPO_ROLLOVER_ASSUMPTIONS + CURRENCIES
-- Purpose: LCR secured funding outflows and inflows
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE SILVER.ENRICHED_REPOS
  TARGET_LAG = '5 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'Repo and reverse repo transactions enriched with run-off rates, HQLA level, FX conversion'
AS
SELECT
    r.repo_id,
    r.entity_id,
    r.direction,
    r.collateral_type,
    r.hqla_level,
    r.counterparty_id,
    cp.type                                             AS counterparty_type,
    cp.credit_rating,
    r.start_date,
    r.end_date,
    r.notional,
    r.notional * COALESCE(fx.fx_rate_to_usd, 1.0)      AS notional_usd,
    r.haircut_pct,
    r.rate,
    r.currency,
    COALESCE(fx.fx_rate_to_usd, 1.0)                   AS fx_rate,
    DATEDIFF('day', CURRENT_DATE(), r.end_date)         AS days_to_end,
    CASE
        WHEN DATEDIFF('day', CURRENT_DATE(), r.end_date) <= 7   THEN '0-7d'
        WHEN DATEDIFF('day', CURRENT_DATE(), r.end_date) <= 14  THEN '8-14d'
        WHEN DATEDIFF('day', CURRENT_DATE(), r.end_date) <= 30  THEN '15-30d'
        WHEN DATEDIFF('day', CURRENT_DATE(), r.end_date) <= 60  THEN '31-60d'
        WHEN DATEDIFF('day', CURRENT_DATE(), r.end_date) <= 90  THEN '61-90d'
        WHEN DATEDIFF('day', CURRENT_DATE(), r.end_date) <= 150 THEN '91-150d'
        ELSE '>150d'
    END                                                 AS maturity_bucket,
    -- LCR run-off rate for repo outflows (based on collateral HQLA level)
    CASE r.hqla_level
        WHEN 'L1'  THEN 0.00
        WHEN 'L2A' THEN 0.15
        WHEN 'L2B' THEN 0.25
        ELSE            1.00
    END                                                 AS runoff_rate,
    -- LCR inflow rate for reverse repo inflows (reverse of runoff)
    CASE r.hqla_level
        WHEN 'L1'  THEN 1.00
        WHEN 'L2A' THEN 0.85
        WHEN 'L2B' THEN 0.75
        ELSE            0.00
    END                                                 AS inflow_rate,
    COALESCE(rr.historical_rollover_rate, 0.70)         AS historical_rollover_rate,
    COALESCE(rr.stress_rollover_rate,     0.30)         AS stress_rollover_rate,
    -- Pre-computed LCR contribution (positive = outflow, negative = inflow)
    CASE
        WHEN r.direction = 'REPO'
             AND DATEDIFF('day', CURRENT_DATE(), r.end_date) <= 30
        THEN r.notional * COALESCE(fx.fx_rate_to_usd, 1.0) *
             CASE r.hqla_level WHEN 'L1' THEN 0.00 WHEN 'L2A' THEN 0.15 WHEN 'L2B' THEN 0.25 ELSE 1.00 END
        WHEN r.direction = 'REVERSE_REPO'
             AND DATEDIFF('day', CURRENT_DATE(), r.end_date) <= 30
        THEN -(r.notional * COALESCE(fx.fx_rate_to_usd, 1.0) *
              CASE r.hqla_level WHEN 'L1' THEN 1.00 WHEN 'L2A' THEN 0.85 WHEN 'L2B' THEN 0.75 ELSE 0.00 END)
        ELSE 0
    END                                                 AS lcr_flow_usd_30d,
    r.snapshot_date
FROM BRONZE.REPOS               r
JOIN BRONZE.COUNTERPARTIES      cp  ON r.counterparty_id = cp.counterparty_id
JOIN BRONZE.CURRENCIES          fx  ON r.currency        = fx.currency_code
LEFT JOIN BRONZE.REPO_ROLLOVER_ASSUMPTIONS rr
       ON r.hqla_level       = rr.collateral_type
      AND cp.type             = rr.counterparty_type;

-- ============================================================
-- SILVER TABLE 3: ENRICHED_DERIVATIVES
-- Source: DERIVATIVE_POSITIONS + DERIVATIVE_CASH_FLOWS
--         + DERIVATIVE_COLLATERAL_CALLS + ISDA_CSA_TERMS + COUNTERPARTIES
-- Purpose: LCR derivative outflows and inflows (30-day)
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE SILVER.ENRICHED_DERIVATIVES
  TARGET_LAG = '5 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'Derivative positions enriched with 30-day cash flows, collateral calls, CSA terms'
AS
WITH cash_flows_30d AS (
    SELECT
        trade_id,
        SUM(CASE WHEN direction = 'OUT' THEN amount_local ELSE 0 END) AS outflows_30d,
        SUM(CASE WHEN direction = 'IN'  THEN amount_local ELSE 0 END) AS inflows_30d
    FROM BRONZE.DERIVATIVE_CASH_FLOWS
    WHERE flow_date BETWEEN CURRENT_DATE() AND DATEADD('day', 30, CURRENT_DATE())
    GROUP BY trade_id
),
collateral_30d AS (
    SELECT
        trade_id,
        SUM(amount) AS collateral_calls_30d
    FROM BRONZE.DERIVATIVE_COLLATERAL_CALLS
    WHERE call_date BETWEEN CURRENT_DATE() AND DATEADD('day', 30, CURRENT_DATE())
    GROUP BY trade_id
)
SELECT
    dp.trade_id,
    dp.entity_id,
    dp.product_type,
    dp.notional,
    dp.mtm,
    dp.mtm * COALESCE(fx.fx_rate_to_usd, 1.0)              AS mtm_usd,
    dp.cleared_flag,
    dp.ccp_id,
    dp.counterparty_id,
    cp.type                                                  AS counterparty_type,
    cp.credit_rating,
    dp.currency,
    COALESCE(fx.fx_rate_to_usd, 1.0)                        AS fx_rate,
    dp.maturity_date,
    DATEDIFF('day', CURRENT_DATE(), dp.maturity_date)        AS days_to_maturity,
    COALESCE(cf.outflows_30d, 0) * COALESCE(fx.fx_rate_to_usd, 1.0)  AS cash_outflows_30d_usd,
    COALESCE(cf.inflows_30d,  0) * COALESCE(fx.fx_rate_to_usd, 1.0)  AS cash_inflows_30d_usd,
    COALESCE(cc.collateral_calls_30d, 0) * COALESCE(fx.fx_rate_to_usd, 1.0) AS collateral_calls_30d_usd,
    COALESCE(csa.threshold,           0)                     AS csa_threshold,
    COALESCE(csa.mta,                 0)                     AS csa_mta,
    COALESCE(csa.independent_amount,  0)                     AS csa_independent_amount,
    dp.snapshot_date
FROM BRONZE.DERIVATIVE_POSITIONS          dp
JOIN BRONZE.COUNTERPARTIES                cp  ON dp.counterparty_id = cp.counterparty_id
JOIN BRONZE.CURRENCIES                    fx  ON dp.currency        = fx.currency_code
LEFT JOIN cash_flows_30d                  cf  ON dp.trade_id        = cf.trade_id
LEFT JOIN collateral_30d                  cc  ON dp.trade_id        = cc.trade_id
LEFT JOIN BRONZE.ISDA_CSA_TERMS          csa ON dp.counterparty_id = csa.counterparty_id;

-- ============================================================
-- SILVER TABLE 4: ENRICHED_DEPOSITS
-- Source: RETAIL_DEPOSITS + SME_DEPOSITS + DEPOSIT_STABILITY_INDICATORS
--         + COUNTERPARTIES (SME only) + CURRENCIES
-- Purpose: LCR retail/SME outflows, NSFR ASF inputs
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE SILVER.ENRICHED_DEPOSITS
  TARGET_LAG = '5 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'Retail and SME deposits enriched with run-off rates, stability indicators, FX'
AS
-- Retail deposits
SELECT
    rd.account_id,
    rd.entity_id,
    NULL                                                    AS counterparty_id,
    'RETAIL'                                                AS deposit_segment,
    rd.deposit_type,
    rd.insured_flag,
    rd.stable_flag,
    rd.amount,
    rd.amount * COALESCE(fx.fx_rate_to_usd, 1.0)           AS amount_usd,
    rd.currency,
    COALESCE(fx.fx_rate_to_usd, 1.0)                       AS fx_rate,
    rd.maturity_date,
    COALESCE(
        DATEDIFF('day', CURRENT_DATE(), rd.maturity_date), 0
    )                                                       AS days_to_maturity,
    CASE
        WHEN rd.maturity_date IS NULL OR DATEDIFF('day', CURRENT_DATE(), rd.maturity_date) <= 7 THEN '0-7d'
        WHEN DATEDIFF('day', CURRENT_DATE(), rd.maturity_date) <= 14  THEN '8-14d'
        WHEN DATEDIFF('day', CURRENT_DATE(), rd.maturity_date) <= 30  THEN '15-30d'
        WHEN DATEDIFF('day', CURRENT_DATE(), rd.maturity_date) <= 60  THEN '31-60d'
        WHEN DATEDIFF('day', CURRENT_DATE(), rd.maturity_date) <= 90  THEN '61-90d'
        WHEN DATEDIFF('day', CURRENT_DATE(), rd.maturity_date) <= 365 THEN '61-365d'
        ELSE '>365d'
    END                                                     AS maturity_bucket,
    -- LCR run-off rate (Basel III)
    CASE
        WHEN rd.insured_flag AND rd.stable_flag     THEN 0.03
        WHEN rd.insured_flag AND NOT rd.stable_flag THEN 0.10
        ELSE                                             0.15
    END                                                     AS run_off_rate,
    -- NSFR ASF factor
    CASE
        WHEN rd.insured_flag AND rd.stable_flag     THEN 0.95
        WHEN rd.insured_flag AND NOT rd.stable_flag THEN 0.90
        ELSE                                             0.80
    END                                                     AS asf_factor,
    -- Pre-computed 30-day outflow
    rd.amount * COALESCE(fx.fx_rate_to_usd, 1.0) *
    CASE
        WHEN rd.insured_flag AND rd.stable_flag     THEN 0.03
        WHEN rd.insured_flag AND NOT rd.stable_flag THEN 0.10
        ELSE                                             0.15
    END                                                     AS outflow_30d_usd,
    COALESCE(dsi.account_age_months,   0)                   AS account_age_months,
    COALESCE(dsi.num_products,         1)                   AS num_products,
    COALESCE(dsi.direct_salary_credit, FALSE)               AS direct_salary_credit,
    COALESCE(dsi.digital_only_flag,    FALSE)               AS digital_only_flag,
    COALESCE(dsi.rate_sensitivity,     0.5)                 AS rate_sensitivity,
    rd.snapshot_date

FROM BRONZE.RETAIL_DEPOSITS               rd
JOIN BRONZE.CURRENCIES                    fx  ON rd.currency   = fx.currency_code
LEFT JOIN BRONZE.DEPOSIT_STABILITY_INDICATORS dsi ON rd.account_id = dsi.account_id

UNION ALL

-- SME deposits
SELECT
    sd.account_id,
    sd.entity_id,
    sd.counterparty_id,
    'SME'                                                   AS deposit_segment,
    'SME'                                                   AS deposit_type,
    FALSE                                                   AS insured_flag,
    sd.operational_flag                                     AS stable_flag,
    sd.amount,
    sd.amount * COALESCE(fx.fx_rate_to_usd, 1.0)           AS amount_usd,
    sd.currency,
    COALESCE(fx.fx_rate_to_usd, 1.0)                       AS fx_rate,
    sd.maturity_date,
    COALESCE(DATEDIFF('day', CURRENT_DATE(), sd.maturity_date), 0) AS days_to_maturity,
    CASE
        WHEN sd.maturity_date IS NULL OR DATEDIFF('day', CURRENT_DATE(), sd.maturity_date) <= 7 THEN '0-7d'
        WHEN DATEDIFF('day', CURRENT_DATE(), sd.maturity_date) <= 30  THEN '8-30d'
        WHEN DATEDIFF('day', CURRENT_DATE(), sd.maturity_date) <= 90  THEN '31-90d'
        WHEN DATEDIFF('day', CURRENT_DATE(), sd.maturity_date) <= 365 THEN '91-365d'
        ELSE '>365d'
    END                                                     AS maturity_bucket,
    CASE WHEN sd.operational_flag THEN 0.10 ELSE 0.25 END  AS run_off_rate,
    CASE WHEN sd.operational_flag THEN 0.90 ELSE 0.50 END  AS asf_factor,
    sd.amount * COALESCE(fx.fx_rate_to_usd, 1.0) *
    CASE WHEN sd.operational_flag THEN 0.10 ELSE 0.25 END  AS outflow_30d_usd,
    NULL AS account_age_months,
    NULL AS num_products,
    NULL AS direct_salary_credit,
    NULL AS digital_only_flag,
    NULL AS rate_sensitivity,
    sd.snapshot_date

FROM BRONZE.SME_DEPOSITS                  sd
JOIN BRONZE.CURRENCIES                    fx  ON sd.currency = fx.currency_code;

-- ============================================================
-- SILVER TABLE 5: ENRICHED_WHOLESALE_FUNDING
-- Source: UNSECURED_WHOLESALE_FUNDING + INTERBANK_DEPOSITS
--         + COUNTERPARTIES + CURRENCIES
-- Purpose: LCR wholesale outflows (largest outflow component)
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE SILVER.ENRICHED_WHOLESALE_FUNDING
  TARGET_LAG = '5 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'Unsecured wholesale funding and interbank deposits enriched with LCR run-off rates'
AS
-- Unsecured wholesale funding
SELECT
    uwf.funding_id                                          AS record_id,
    uwf.entity_id,
    uwf.counterparty_id,
    uwf.counterparty_type,
    'UNSECURED_WHOLESALE'                                   AS funding_source,
    uwf.instrument_type,
    uwf.operational_flag,
    uwf.amount,
    uwf.amount * COALESCE(fx.fx_rate_to_usd, 1.0)          AS amount_usd,
    uwf.currency,
    COALESCE(fx.fx_rate_to_usd, 1.0)                       AS fx_rate,
    uwf.maturity_date,
    DATEDIFF('day', CURRENT_DATE(), uwf.maturity_date)      AS days_to_maturity,
    CASE
        WHEN DATEDIFF('day', CURRENT_DATE(), uwf.maturity_date) <= 7   THEN '0-7d'
        WHEN DATEDIFF('day', CURRENT_DATE(), uwf.maturity_date) <= 14  THEN '8-14d'
        WHEN DATEDIFF('day', CURRENT_DATE(), uwf.maturity_date) <= 30  THEN '15-30d'
        WHEN DATEDIFF('day', CURRENT_DATE(), uwf.maturity_date) <= 60  THEN '31-60d'
        WHEN DATEDIFF('day', CURRENT_DATE(), uwf.maturity_date) <= 90  THEN '61-90d'
        WHEN DATEDIFF('day', CURRENT_DATE(), uwf.maturity_date) <= 365 THEN '91-365d'
        ELSE '>365d'
    END                                                     AS maturity_bucket,
    -- LCR run-off rate
    CASE
        WHEN DATEDIFF('day', CURRENT_DATE(), uwf.maturity_date) > 30 THEN 0.00
        WHEN uwf.operational_flag THEN
            CASE uwf.counterparty_type WHEN 'BANK' THEN 0.25 ELSE 0.25 END
        ELSE
            CASE uwf.counterparty_type
                WHEN 'BANK'      THEN 1.00
                WHEN 'CORPORATE' THEN 0.40
                WHEN 'SOVEREIGN' THEN 0.20
                ELSE                  1.00
            END
    END                                                     AS run_off_rate,
    -- NSFR ASF factor
    CASE
        WHEN DATEDIFF('day', CURRENT_DATE(), uwf.maturity_date) > 365 THEN 1.00
        WHEN DATEDIFF('day', CURRENT_DATE(), uwf.maturity_date) > 180 THEN 0.50
        WHEN uwf.operational_flag                                      THEN 0.50
        ELSE                                                                0.00
    END                                                     AS asf_factor,
    -- Pre-computed 30-day outflow
    CASE WHEN DATEDIFF('day', CURRENT_DATE(), uwf.maturity_date) <= 30
        THEN uwf.amount * COALESCE(fx.fx_rate_to_usd, 1.0) *
             CASE
                 WHEN uwf.operational_flag THEN 0.25
                 WHEN uwf.counterparty_type = 'BANK'      THEN 1.00
                 WHEN uwf.counterparty_type = 'CORPORATE' THEN 0.40
                 WHEN uwf.counterparty_type = 'SOVEREIGN' THEN 0.20
                 ELSE 1.00
             END
        ELSE 0
    END                                                     AS outflow_30d_usd,
    uwf.snapshot_date

FROM BRONZE.UNSECURED_WHOLESALE_FUNDING   uwf
JOIN BRONZE.CURRENCIES                    fx  ON uwf.currency = fx.currency_code

UNION ALL

-- Interbank deposits (taken = outflow, placed = inflow)
SELECT
    ibd.deposit_id                                          AS record_id,
    ibd.entity_id,
    ibd.counterparty_id,
    'BANK'                                                  AS counterparty_type,
    'INTERBANK'                                             AS funding_source,
    'INTERBANK_DEPOSIT'                                     AS instrument_type,
    FALSE                                                   AS operational_flag,
    ibd.amount,
    ibd.amount * COALESCE(fx.fx_rate_to_usd, 1.0)          AS amount_usd,
    ibd.currency,
    COALESCE(fx.fx_rate_to_usd, 1.0)                       AS fx_rate,
    ibd.maturity_date,
    DATEDIFF('day', CURRENT_DATE(), ibd.maturity_date)      AS days_to_maturity,
    CASE
        WHEN DATEDIFF('day', CURRENT_DATE(), ibd.maturity_date) <= 7   THEN '0-7d'
        WHEN DATEDIFF('day', CURRENT_DATE(), ibd.maturity_date) <= 30  THEN '8-30d'
        WHEN DATEDIFF('day', CURRENT_DATE(), ibd.maturity_date) <= 90  THEN '31-90d'
        WHEN DATEDIFF('day', CURRENT_DATE(), ibd.maturity_date) <= 365 THEN '91-365d'
        ELSE '>365d'
    END                                                     AS maturity_bucket,
    CASE WHEN ibd.direction = 'TAKEN'
              AND DATEDIFF('day', CURRENT_DATE(), ibd.maturity_date) <= 30
         THEN 1.00 ELSE 0.00
    END                                                     AS run_off_rate,
    CASE
        WHEN ibd.direction = 'PLACED' AND DATEDIFF('day', CURRENT_DATE(), ibd.maturity_date) > 365 THEN 1.00
        WHEN ibd.direction = 'PLACED'                                                               THEN 0.00
        ELSE 0.00
    END                                                     AS asf_factor,
    CASE
        WHEN ibd.direction = 'TAKEN'
             AND DATEDIFF('day', CURRENT_DATE(), ibd.maturity_date) <= 30
        THEN ibd.amount * COALESCE(fx.fx_rate_to_usd, 1.0)
        ELSE 0
    END                                                     AS outflow_30d_usd,
    ibd.snapshot_date

FROM BRONZE.INTERBANK_DEPOSITS            ibd
JOIN BRONZE.CURRENCIES                    fx  ON ibd.currency = fx.currency_code;

-- ============================================================
-- SILVER TABLE 6: ENRICHED_FACILITIES
-- Source: COMMITTED_FACILITIES_GIVEN + COMMITTED_FACILITIES_RECEIVED
--         + TRADE_FINANCE + COUNTERPARTIES + CURRENCIES
-- Purpose: LCR facility drawdown outflows
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE SILVER.ENRICHED_FACILITIES
  TARGET_LAG = '5 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'Credit and liquidity facilities enriched with LCR drawdown rates'
AS
SELECT
    cfg.facility_id,
    cfg.entity_id,
    cfg.counterparty_id,
    cp.type                                                 AS counterparty_type,
    cfg.facility_type,
    'GIVEN'                                                 AS direction,
    cfg.drawn,
    cfg.undrawn,
    (cfg.drawn + cfg.undrawn) * COALESCE(fx.fx_rate_to_usd, 1.0) AS total_commitment_usd,
    cfg.undrawn * COALESCE(fx.fx_rate_to_usd, 1.0)         AS undrawn_usd,
    cfg.currency,
    COALESCE(fx.fx_rate_to_usd, 1.0)                       AS fx_rate,
    cfg.maturity_date,
    -- LCR drawdown rate by counterparty type and facility type
    CASE
        WHEN cfg.facility_type = 'LIQUIDITY_FACILITY' THEN 1.00
        WHEN cp.type = 'BANK'                          THEN 0.40
        WHEN cp.type IN ('CORPORATE','SOVEREIGN')      THEN 0.10
        WHEN cp.type = 'RETAIL'                        THEN 0.05
        ELSE                                                0.10
    END                                                     AS drawdown_rate,
    -- Pre-computed 30-day outflow
    cfg.undrawn * COALESCE(fx.fx_rate_to_usd, 1.0) *
    CASE
        WHEN cfg.facility_type = 'LIQUIDITY_FACILITY' THEN 1.00
        WHEN cp.type = 'BANK'                          THEN 0.40
        WHEN cp.type IN ('CORPORATE','SOVEREIGN')      THEN 0.10
        ELSE                                                0.10
    END                                                     AS outflow_30d_usd,
    cfg.snapshot_date
FROM BRONZE.COMMITTED_FACILITIES_GIVEN    cfg
JOIN BRONZE.COUNTERPARTIES                cp  ON cfg.counterparty_id = cp.counterparty_id
JOIN BRONZE.CURRENCIES                    fx  ON cfg.currency        = fx.currency_code;

-- ============================================================
-- SILVER TABLE 7: ENRICHED_LOANS  (NEW — SPEC 0.1 addition)
-- Source: LOANS_PORTFOLIO + COUNTERPARTIES + CURRENCIES
--         + REGULATORY_RUNOFF_FACTORS
-- Purpose: LCR inflows (performing loans), NSFR RSF inputs
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE SILVER.ENRICHED_LOANS
  TARGET_LAG = '5 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'Loan portfolio enriched with RSF factors, inflow rates, performing status for LCR/NSFR'
AS
SELECT
    lp.loan_id,
    lp.entity_id,
    lp.counterparty_id,
    cp.type                                                 AS counterparty_type,
    cp.credit_rating,
    lp.loan_type,
    lp.amount_local,
    lp.amount_usd,
    lp.currency,
    COALESCE(fx.fx_rate_to_usd, 1.0)                       AS fx_rate,
    lp.maturity_date,
    DATEDIFF('day', CURRENT_DATE(), lp.maturity_date)       AS days_to_maturity,
    lp.residual_maturity_bucket,
    CASE
        WHEN DATEDIFF('day', CURRENT_DATE(), lp.maturity_date) <= 7   THEN '0-7d'
        WHEN DATEDIFF('day', CURRENT_DATE(), lp.maturity_date) <= 14  THEN '8-14d'
        WHEN DATEDIFF('day', CURRENT_DATE(), lp.maturity_date) <= 30  THEN '15-30d'
        WHEN DATEDIFF('day', CURRENT_DATE(), lp.maturity_date) <= 60  THEN '31-60d'
        WHEN DATEDIFF('day', CURRENT_DATE(), lp.maturity_date) <= 90  THEN '61-90d'
        WHEN DATEDIFF('day', CURRENT_DATE(), lp.maturity_date) <= 365 THEN '91-365d'
        ELSE '>365d'
    END                                                     AS maturity_bucket,
    lp.performing_flag,
    lp.collateral_type,
    lp.collateral_hqla_level,
    lp.interest_rate,
    -- NSFR RSF factor by loan type
    CASE lp.loan_type
        WHEN 'CORPORATE'           THEN 0.50
        WHEN 'RETAIL'              THEN 0.65
        WHEN 'RESIDENTIAL_MORTGAGE' THEN 0.65
        WHEN 'BANK'                THEN 0.10
        WHEN 'TRADE_FINANCE'       THEN 0.50
        ELSE                            0.85
    END                                                     AS rsf_factor,
    -- LCR inflow rate (only for performing loans maturing within 30 days)
    CASE
        WHEN NOT lp.performing_flag THEN 0.00
        WHEN lp.loan_type = 'BANK' THEN 1.00
        ELSE                            0.50
    END                                                     AS inflow_rate,
    -- Pre-computed 30-day inflow
    CASE
        WHEN lp.performing_flag
             AND DATEDIFF('day', CURRENT_DATE(), lp.maturity_date) <= 30
        THEN lp.amount_usd * CASE
            WHEN lp.loan_type = 'BANK' THEN 1.00 ELSE 0.50 END
        ELSE 0
    END                                                     AS inflow_30d_usd,
    -- NSFR RSF contribution
    lp.amount_usd *
    CASE lp.loan_type
        WHEN 'CORPORATE'            THEN 0.50
        WHEN 'RETAIL'               THEN 0.65
        WHEN 'RESIDENTIAL_MORTGAGE' THEN 0.65
        WHEN 'BANK'                 THEN 0.10
        WHEN 'TRADE_FINANCE'        THEN 0.50
        ELSE                             0.85
    END                                                     AS rsf_contribution_usd,
    lp.snapshot_date
FROM BRONZE.LOANS_PORTFOLIO               lp
JOIN BRONZE.COUNTERPARTIES                cp  ON lp.counterparty_id = cp.counterparty_id
JOIN BRONZE.CURRENCIES                    fx  ON lp.currency        = fx.currency_code;

-- ============================================================
-- SILVER TABLE 8: ENRICHED_CAPITAL  (NEW — SPEC 0.1 addition)
-- Source: EQUITY_CAPITAL + LEGAL_ENTITIES
-- Purpose: NSFR ASF from regulatory capital (100% weight)
-- ============================================================
CREATE OR REPLACE DYNAMIC TABLE SILVER.ENRICHED_CAPITAL
  TARGET_LAG = '5 minutes'
  WAREHOUSE  = LIQUIDITY_WH
COMMENT = 'Regulatory capital enriched with NSFR ASF factors (T1=100%, T2=100% if >1yr)'
AS
SELECT
    ec.entity_id,
    le.name                                                 AS entity_name,
    le.jurisdiction,
    le.regulator,
    ec.capital_type,
    ec.instrument_type,
    ec.amount,
    ec.currency,
    ec.effective_date,
    ec.maturity_date,
    DATEDIFF('day', CURRENT_DATE(), ec.maturity_date)       AS days_to_maturity,
    -- NSFR ASF factor: T1/AT1 = 100% always; T2 = 100% if >1yr remaining, else 0%
    CASE
        WHEN ec.capital_type IN ('TIER_1','AT1') THEN 1.00
        WHEN ec.capital_type = 'TIER_2'
             AND (ec.maturity_date IS NULL
                  OR DATEDIFF('day', CURRENT_DATE(), ec.maturity_date) > 365)
        THEN 1.00
        ELSE 0.00
    END                                                     AS asf_factor,
    -- ASF contribution
    ec.amount *
    CASE
        WHEN ec.capital_type IN ('TIER_1','AT1') THEN 1.00
        WHEN ec.capital_type = 'TIER_2'
             AND (ec.maturity_date IS NULL
                  OR DATEDIFF('day', CURRENT_DATE(), ec.maturity_date) > 365)
        THEN 1.00
        ELSE 0.00
    END                                                     AS asf_contribution,
    ec.snapshot_date
FROM BRONZE.EQUITY_CAPITAL                ec
JOIN BRONZE.LEGAL_ENTITIES                le  ON ec.entity_id = le.entity_id;

-- ============================================================
-- VERIFY: Count rows across all Silver tables
-- ============================================================
SELECT table_name, row_count
FROM   information_schema.tables
WHERE  table_schema = 'SILVER'
  AND  table_type   = 'DYNAMIC TABLE'
ORDER BY table_name;
