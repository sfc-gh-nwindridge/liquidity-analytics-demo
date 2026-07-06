-- SPEC 5.1: Zero-Copy Clone Scenario Engine
-- Architecture:
--   1. SCENARIOS schema holds metadata + factor override tables
--   2. CREATE_SCENARIO SP:
--        - Creates TRANSIENT schema SCN_{id} (DATA_RETENTION_TIME=0, zero storage)
--        - ZCC all 10 Gold tables into scenario schema
--        - Applies factor/value overrides via UPDATE
--   3. CLEANUP_SCENARIO SP: drops SCN schema
--   4. Nightly Task auto-cleans scenarios older than 7 days
--   5. 3 pre-built demo scenarios seeded

USE ROLE ACCOUNTADMIN;
USE DATABASE LIQUIDITY_DEMO;
USE WAREHOUSE LIQUIDITY_WH;

-- ============================================================
-- SECTION 1: Scenario metadata tables
-- ============================================================

CREATE SCHEMA IF NOT EXISTS SCENARIOS
  COMMENT = 'Scenario metadata and override definitions';

-- Master scenario registry
CREATE OR REPLACE TABLE SCENARIOS.SCENARIOS (
    scenario_id         VARCHAR(60)   NOT NULL PRIMARY KEY,
    scenario_name       VARCHAR(100),
    scenario_type       VARCHAR(20),   -- BAU / WHAT_IF / STRESS / REVERSE_STRESS
    description         VARCHAR(500),
    created_by          VARCHAR(50),
    created_at          TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    is_active           BOOLEAN       DEFAULT TRUE,
    schema_name         VARCHAR(60),   -- SCN_{scenario_id} once created
    status              VARCHAR(20)    DEFAULT 'DEFINED'  -- DEFINED / RUNNING / READY / DROPPED
) COMMENT = 'Master registry of all liquidity scenarios';

-- Factor-level overrides (run-off rates, haircuts, inflow rates)
CREATE OR REPLACE TABLE SCENARIOS.SCENARIO_FACTOR_OVERRIDES (
    scenario_id         VARCHAR(60),
    factor_type         VARCHAR(30),   -- RUNOFF_RATE / HAIRCUT / INFLOW_RATE / MARKET_SHOCK
    target_category     VARCHAR(60),   -- e.g. RETAIL_STABLE, L2B_HAIRCUT, WHOLESALE_NON_OP_BANK
    bau_multiplier      FLOAT          DEFAULT 1.0,
    scenario_multiplier FLOAT          NOT NULL,
    description         VARCHAR(200)
) COMMENT = 'Multiplicative factor overrides applied to Gold table values per scenario';

-- ============================================================
-- SECTION 2: CREATE_SCENARIO stored procedure
-- ============================================================

CREATE OR REPLACE PROCEDURE SCENARIOS.CREATE_SCENARIO(
    p_scenario_id   VARCHAR,
    p_scenario_name VARCHAR,
    p_scenario_type VARCHAR,
    p_description   VARCHAR,
    p_created_by    VARCHAR
)
RETURNS VARCHAR
LANGUAGE SQL
AS
$$
DECLARE
    v_schema_name   VARCHAR := 'SCN_' || UPPER(p_scenario_id);
    v_create_sql    VARCHAR;
    v_result        VARCHAR;
BEGIN
    -- Register scenario
    INSERT INTO LIQUIDITY_DEMO.SCENARIOS.SCENARIOS
        (scenario_id, scenario_name, scenario_type, description, created_by, schema_name, status)
    VALUES
        (p_scenario_id, p_scenario_name, p_scenario_type, p_description, p_created_by, v_schema_name, 'RUNNING')
    ON CONFLICT (scenario_id) DO UPDATE
        SET status = 'RUNNING', schema_name = v_schema_name, created_at = CURRENT_TIMESTAMP();

    -- Create transient schema — DATA_RETENTION_TIME=0 means no Time Travel storage cost
    -- ZCC tables have zero storage at creation; only modified partitions cost storage
    v_create_sql := 'CREATE OR REPLACE TRANSIENT SCHEMA LIQUIDITY_DEMO.' || v_schema_name ||
                    ' DATA_RETENTION_TIME_IN_DAYS = 0' ||
                    ' COMMENT = ''Scenario: ' || p_scenario_name || '''';
    EXECUTE IMMEDIATE v_create_sql;

    -- Zero-copy clone all 10 Gold tables into scenario schema
    -- Gold tables are small aggregations (<1% of Bronze); cloning is instant
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.HQLA_BY_LEVEL            CLONE LIQUIDITY_DEMO.GOLD.HQLA_BY_LEVEL';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.OUTFLOWS_BY_CATEGORY     CLONE LIQUIDITY_DEMO.GOLD.OUTFLOWS_BY_CATEGORY';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.INFLOWS_BY_CATEGORY      CLONE LIQUIDITY_DEMO.GOLD.INFLOWS_BY_CATEGORY';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.NSFR_COMPONENTS          CLONE LIQUIDITY_DEMO.GOLD.NSFR_COMPONENTS';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.LCR_INPUTS               CLONE LIQUIDITY_DEMO.GOLD.LCR_INPUTS';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.TRADITIONAL_RATIO_INPUTS CLONE LIQUIDITY_DEMO.GOLD.TRADITIONAL_RATIO_INPUTS';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.WAM_WAL_INPUTS           CLONE LIQUIDITY_DEMO.GOLD.WAM_WAL_INPUTS';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.STRESS_ADJUSTED_FLOWS_150D CLONE LIQUIDITY_DEMO.GOLD.STRESS_ADJUSTED_FLOWS_150D';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.DAILY_CASH_FLOWS_150D    CLONE LIQUIDITY_DEMO.GOLD.DAILY_CASH_FLOWS_150D';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.MATURITY_PROFILE_150D    CLONE LIQUIDITY_DEMO.GOLD.MATURITY_PROFILE_150D';

    -- Apply factor overrides from SCENARIO_FACTOR_OVERRIDES
    -- Each override multiplies the relevant outflow/inflow/hqla amounts
    EXECUTE IMMEDIATE
      'UPDATE LIQUIDITY_DEMO.' || v_schema_name || '.OUTFLOWS_BY_CATEGORY o
       SET outflow_30d_usd = o.outflow_30d_usd * f.scenario_multiplier
       FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_FACTOR_OVERRIDES f
       WHERE f.scenario_id = ''' || p_scenario_id || '''
         AND f.factor_type IN (''RUNOFF_RATE'', ''FACILITY_RATE'')
         AND o.outflow_category LIKE f.target_category';

    EXECUTE IMMEDIATE
      'UPDATE LIQUIDITY_DEMO.' || v_schema_name || '.HQLA_BY_LEVEL h
       SET hqla_usd_capped = h.hqla_usd_capped * f.scenario_multiplier
       FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_FACTOR_OVERRIDES f
       WHERE f.scenario_id = ''' || p_scenario_id || '''
         AND f.factor_type = ''HAIRCUT''
         AND h.hqla_level LIKE f.target_category';

    EXECUTE IMMEDIATE
      'UPDATE LIQUIDITY_DEMO.' || v_schema_name || '.INFLOWS_BY_CATEGORY i
       SET inflow_30d_usd = i.inflow_30d_usd * f.scenario_multiplier
       FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_FACTOR_OVERRIDES f
       WHERE f.scenario_id = ''' || p_scenario_id || '''
         AND f.factor_type = ''INFLOW_RATE''
         AND i.inflow_category LIKE f.target_category';

    -- Recalculate LCR_INPUTS in the scenario schema from the modified Gold tables
    EXECUTE IMMEDIATE
      'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.LCR_INPUTS AS
       WITH hqla AS (
           SELECT entity_id, currency, SUM(hqla_usd_capped) AS total_hqla_usd
           FROM LIQUIDITY_DEMO.' || v_schema_name || '.HQLA_BY_LEVEL GROUP BY 1,2
       ),
       nostro AS (
           SELECT entity_id, currency, SUM(balance_usd) AS nostro_usd
           FROM LIQUIDITY_DEMO.BRONZE.NOSTRO_BALANCES GROUP BY 1,2
       ),
       out AS (
           SELECT entity_id, currency, SUM(outflow_30d_usd) AS total_outflows_usd
           FROM LIQUIDITY_DEMO.' || v_schema_name || '.OUTFLOWS_BY_CATEGORY GROUP BY 1,2
       ),
       inf AS (
           SELECT entity_id, currency, SUM(inflow_30d_usd) AS total_inflows_raw_usd
           FROM LIQUIDITY_DEMO.' || v_schema_name || '.INFLOWS_BY_CATEGORY GROUP BY 1,2
       )
       SELECT
           COALESCE(h.entity_id, o.entity_id)           AS entity_id,
           COALESCE(h.currency,  o.currency)            AS currency,
           COALESCE(h.total_hqla_usd,0) + COALESCE(n.nostro_usd,0) AS total_hqla_usd,
           COALESCE(o.total_outflows_usd,0)             AS total_outflows_usd,
           COALESCE(i.total_inflows_raw_usd,0)          AS total_inflows_raw_usd,
           LEAST(COALESCE(i.total_inflows_raw_usd,0), COALESCE(o.total_outflows_usd,0)*0.75) AS total_inflows_capped_usd,
           COALESCE(o.total_outflows_usd,0) - LEAST(COALESCE(i.total_inflows_raw_usd,0), COALESCE(o.total_outflows_usd,0)*0.75) AS net_cash_outflows_usd,
           IFF((COALESCE(o.total_outflows_usd,0) - LEAST(COALESCE(i.total_inflows_raw_usd,0), COALESCE(o.total_outflows_usd,0)*0.75)) > 0,
               (COALESCE(h.total_hqla_usd,0) + COALESCE(n.nostro_usd,0)) /
               (COALESCE(o.total_outflows_usd,0) - LEAST(COALESCE(i.total_inflows_raw_usd,0), COALESCE(o.total_outflows_usd,0)*0.75)), NULL) AS lcr_ratio,
           IFF((COALESCE(o.total_outflows_usd,0) - LEAST(COALESCE(i.total_inflows_raw_usd,0), COALESCE(o.total_outflows_usd,0)*0.75)) > 0,
               (COALESCE(h.total_hqla_usd,0) + COALESCE(n.nostro_usd,0)) /
               (COALESCE(o.total_outflows_usd,0) - LEAST(COALESCE(i.total_inflows_raw_usd,0), COALESCE(o.total_outflows_usd,0)*0.75)) >= 1.0, NULL) AS lcr_compliant,
           CURRENT_DATE() AS calculation_date
       FROM hqla h
       FULL OUTER JOIN nostro n ON h.entity_id=n.entity_id AND h.currency=n.currency
       FULL OUTER JOIN out   o ON COALESCE(h.entity_id,n.entity_id)=o.entity_id AND COALESCE(h.currency,n.currency)=o.currency
       LEFT JOIN inf         i ON o.entity_id=i.entity_id AND o.currency=i.currency
       WHERE COALESCE(o.total_outflows_usd,0) > 0';

    -- Mark scenario as READY
    UPDATE LIQUIDITY_DEMO.SCENARIOS.SCENARIOS
    SET status = 'READY'
    WHERE scenario_id = p_scenario_id;

    v_result := 'Scenario ' || p_scenario_id || ' ready in schema ' || v_schema_name;
    RETURN v_result;
END;
$$;

-- ============================================================
-- SECTION 3: CLEANUP_SCENARIO stored procedure
-- ============================================================

CREATE OR REPLACE PROCEDURE SCENARIOS.CLEANUP_SCENARIO(p_scenario_id VARCHAR)
RETURNS VARCHAR
LANGUAGE SQL
AS
$$
DECLARE
    v_schema_name VARCHAR;
BEGIN
    SELECT schema_name INTO v_schema_name
    FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIOS
    WHERE scenario_id = p_scenario_id;

    IF (v_schema_name IS NOT NULL) THEN
        EXECUTE IMMEDIATE 'DROP SCHEMA IF EXISTS LIQUIDITY_DEMO.' || v_schema_name || ' CASCADE';
        UPDATE LIQUIDITY_DEMO.SCENARIOS.SCENARIOS
        SET status = 'DROPPED'
        WHERE scenario_id = p_scenario_id;
        RETURN 'Scenario ' || p_scenario_id || ' cleaned up. Schema ' || v_schema_name || ' dropped.';
    ELSE
        RETURN 'Scenario ' || p_scenario_id || ' not found.';
    END IF;
END;
$$;

-- ============================================================
-- SECTION 4: Compare BAU vs Scenario
-- ============================================================

CREATE OR REPLACE PROCEDURE SCENARIOS.COMPARE_SCENARIO(p_scenario_id VARCHAR)
RETURNS TABLE (
    entity_id          VARCHAR,
    currency           VARCHAR,
    bau_lcr_pct        FLOAT,
    scenario_lcr_pct   FLOAT,
    lcr_change_pct     FLOAT,
    bau_hqla_bn        FLOAT,
    scenario_hqla_bn   FLOAT,
    bau_nco_bn         FLOAT,
    scenario_nco_bn    FLOAT,
    still_compliant    BOOLEAN
)
LANGUAGE SQL
AS
$$
DECLARE
    v_schema_name VARCHAR;
    v_sql         VARCHAR;
BEGIN
    SELECT schema_name INTO v_schema_name
    FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIOS
    WHERE scenario_id = p_scenario_id;

    v_sql := '
    SELECT
        bau.entity_id,
        bau.currency,
        ROUND(bau.lcr_ratio * 100, 1)     AS bau_lcr_pct,
        ROUND(scn.lcr_ratio * 100, 1)     AS scenario_lcr_pct,
        ROUND((scn.lcr_ratio - bau.lcr_ratio) * 100, 1) AS lcr_change_pct,
        ROUND(bau.total_hqla_usd / 1e9, 2)  AS bau_hqla_bn,
        ROUND(scn.total_hqla_usd / 1e9, 2)  AS scenario_hqla_bn,
        ROUND(bau.net_cash_outflows_usd / 1e9, 2) AS bau_nco_bn,
        ROUND(scn.net_cash_outflows_usd / 1e9, 2) AS scenario_nco_bn,
        scn.lcr_compliant AS still_compliant
    FROM LIQUIDITY_DEMO.GOLD.LCR_INPUTS        bau
    JOIN LIQUIDITY_DEMO.' || v_schema_name || '.LCR_INPUTS scn
      ON bau.entity_id = scn.entity_id AND bau.currency = scn.currency
    ORDER BY 1, 2';

    RETURN TABLE(EXECUTE IMMEDIATE v_sql);
END;
$$;

-- ============================================================
-- SECTION 5: Auto-cleanup task (runs nightly)
-- ============================================================

CREATE OR REPLACE TASK SCENARIOS.NIGHTLY_SCENARIO_CLEANUP
    WAREHOUSE   = LIQUIDITY_WH
    SCHEDULE    = 'USING CRON 0 2 * * * UTC'
    COMMENT     = 'Drop scenario schemas older than 7 days'
AS
DECLARE
    c CURSOR FOR
        SELECT scenario_id
        FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIOS
        WHERE status = 'READY'
          AND DATEDIFF('day', created_at, CURRENT_TIMESTAMP()) > 7;
BEGIN
    FOR rec IN c DO
        CALL LIQUIDITY_DEMO.SCENARIOS.CLEANUP_SCENARIO(rec.scenario_id);
    END FOR;
END;

ALTER TASK SCENARIOS.NIGHTLY_SCENARIO_CLEANUP RESUME;

-- ============================================================
-- SECTION 6: Seed 3 pre-built demo scenarios
-- ============================================================

-- BAU baseline (reference — no overrides, just metadata)
INSERT INTO SCENARIOS.SCENARIOS
    (scenario_id, scenario_name, scenario_type, description, created_by, schema_name, status)
VALUES
    ('BAU', 'BAU Baseline', 'BAU',
     'Production baseline — no parameter changes. Reference point for all scenario comparisons.',
     'SYSTEM', 'GOLD', 'READY');

-- ── SCENARIO 1: Basel Stress ──────────────────────────────
-- Retail runoff 5×, wholesale non-op 2.5×, L2B HQLA haircut widens
INSERT INTO SCENARIOS.SCENARIOS
    (scenario_id, scenario_name, scenario_type, description, created_by)
VALUES
    ('BASEL_STRESS', 'Basel III Stress Scenario', 'STRESS',
     'Regulatory stress: retail deposit runoff 5×, wholesale non-operational 2.5×, L2B haircut increases from 50% to 60%.',
     'SYSTEM');

INSERT INTO SCENARIOS.SCENARIO_FACTOR_OVERRIDES VALUES
    ('BASEL_STRESS', 'RUNOFF_RATE', 'RETAIL%',               1.0, 5.0,   'Retail deposit runoff rate × 5 (3%→15%, 10%→50%)'),
    ('BASEL_STRESS', 'RUNOFF_RATE', 'SME_NON%',              1.0, 3.0,   'SME non-operational runoff × 3'),
    ('BASEL_STRESS', 'RUNOFF_RATE', 'WHOLESALE_NON_OP%',     1.0, 2.5,   'Wholesale non-op runoff × 2.5 (40%→100%, 100%→100%)'),
    ('BASEL_STRESS', 'HAIRCUT',     'L2B',                   1.0, 0.833, 'L2B HQLA value × 0.833 (haircut 50%→60%)'),
    ('BASEL_STRESS', 'HAIRCUT',     'L2A',                   1.0, 0.941, 'L2A HQLA value × 0.941 (haircut 15%→20%)');

-- ── SCENARIO 2: Rate Shock +300bp ────────────────────────
-- Derivative collateral calls 3.5×, L2B at full 50% haircut (already applied),
-- repo L2A runoff widens
INSERT INTO SCENARIOS.SCENARIOS
    (scenario_id, scenario_name, scenario_type, description, created_by)
VALUES
    ('RATE_SHOCK_300BP', 'Interest Rate Shock +300bp', 'WHAT_IF',
     'Sudden +300bp rate rise: derivative collateral calls 3.5×, repo L2A outflows increase, reverse repo inflows reduce.',
     'SYSTEM');

INSERT INTO SCENARIOS.SCENARIO_FACTOR_OVERRIDES VALUES
    ('RATE_SHOCK_300BP', 'RUNOFF_RATE', 'DERIVATIVE_OUTFLOWS',    1.0, 3.5,  'Derivative outflows × 3.5 (margin calls spike)'),
    ('RATE_SHOCK_300BP', 'RUNOFF_RATE', 'REPO_SECURED_L2A',       1.0, 1.33, 'L2A repo outflows × 1.33 (haircut 15%→20%)'),
    ('RATE_SHOCK_300BP', 'RUNOFF_RATE', 'REPO_SECURED_L2B',       1.0, 2.0,  'L2B repo outflows × 2.0 (haircut 50%→100%)'),
    ('RATE_SHOCK_300BP', 'INFLOW_RATE', 'REVERSE_REPO%',          1.0, 0.70, 'Reverse repo inflows reduce (market dislocation)');

-- ── SCENARIO 3: Combined Stress ──────────────────────────
-- Bank run + rate shock simultaneously — worst case
INSERT INTO SCENARIOS.SCENARIOS
    (scenario_id, scenario_name, scenario_type, description, created_by)
VALUES
    ('COMBINED_STRESS', 'Combined Bank Run + Rate Shock', 'STRESS',
     'Simultaneous bank run (retail deposit flight) and rate shock (+300bp). Worst-case regulatory scenario.',
     'SYSTEM');

INSERT INTO SCENARIOS.SCENARIO_FACTOR_OVERRIDES VALUES
    ('COMBINED_STRESS', 'RUNOFF_RATE', 'RETAIL%',            1.0, 5.0,  'Retail runoff × 5'),
    ('COMBINED_STRESS', 'RUNOFF_RATE', 'WHOLESALE_NON_OP%',  1.0, 2.5,  'Wholesale non-op × 2.5'),
    ('COMBINED_STRESS', 'RUNOFF_RATE', 'DERIVATIVE_OUTFLOWS',1.0, 3.5,  'Derivative outflows × 3.5'),
    ('COMBINED_STRESS', 'RUNOFF_RATE', 'REPO_SECURED_L2%',   1.0, 1.5,  'L2 repo outflows × 1.5'),
    ('COMBINED_STRESS', 'HAIRCUT',     'L2B',                1.0, 0.833,'L2B value × 0.833'),
    ('COMBINED_STRESS', 'RUNOFF_RATE', 'FACILITY%',          1.0, 1.5,  'Facility drawdowns × 1.5'),
    ('COMBINED_STRESS', 'INFLOW_RATE', 'REVERSE_REPO%',      1.0, 0.60, 'Reverse repo inflows × 0.6');

-- Verify
SELECT scenario_id, scenario_name, scenario_type, status
FROM SCENARIOS.SCENARIOS ORDER BY scenario_id;
