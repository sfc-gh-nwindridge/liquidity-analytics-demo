USE ROLE ACCOUNTADMIN;
USE DATABASE LIQUIDITY_DEMO;
USE WAREHOUSE LIQUIDITY_WH;

-- Fix CREATE_SCENARIO: replace ON CONFLICT with MERGE (Snowflake syntax)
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
    v_result        VARCHAR;
BEGIN
    -- Upsert scenario record using MERGE
    MERGE INTO LIQUIDITY_DEMO.SCENARIOS.SCENARIOS AS tgt
    USING (SELECT p_scenario_id AS sid) AS src ON tgt.scenario_id = src.sid
    WHEN MATCHED THEN
        UPDATE SET status = 'RUNNING', schema_name = v_schema_name, created_at = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN
        INSERT (scenario_id, scenario_name, scenario_type, description, created_by, schema_name, status)
        VALUES (p_scenario_id, p_scenario_name, p_scenario_type, p_description, p_created_by, v_schema_name, 'RUNNING');

    -- Transient schema — DATA_RETENTION_TIME=0 = zero Time Travel storage cost
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT SCHEMA LIQUIDITY_DEMO.' || v_schema_name ||
                      ' DATA_RETENTION_TIME_IN_DAYS = 0' ||
                      ' COMMENT = ''Scenario: ' || REPLACE(p_scenario_name, '''', '') || '''';

    -- Zero-copy clone all 10 Gold tables (instant, zero storage until modified)
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.HQLA_BY_LEVEL            CLONE LIQUIDITY_DEMO.GOLD.HQLA_BY_LEVEL';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.OUTFLOWS_BY_CATEGORY     CLONE LIQUIDITY_DEMO.GOLD.OUTFLOWS_BY_CATEGORY';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.INFLOWS_BY_CATEGORY      CLONE LIQUIDITY_DEMO.GOLD.INFLOWS_BY_CATEGORY';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.NSFR_COMPONENTS          CLONE LIQUIDITY_DEMO.GOLD.NSFR_COMPONENTS';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.TRADITIONAL_RATIO_INPUTS CLONE LIQUIDITY_DEMO.GOLD.TRADITIONAL_RATIO_INPUTS';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema_name || '.WAM_WAL_INPUTS           CLONE LIQUIDITY_DEMO.GOLD.WAM_WAL_INPUTS';

    -- Apply factor overrides: update outflows
    EXECUTE IMMEDIATE
      'UPDATE LIQUIDITY_DEMO.' || v_schema_name || '.OUTFLOWS_BY_CATEGORY o
       SET outflow_30d_usd = o.outflow_30d_usd * f.scenario_multiplier
       FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_FACTOR_OVERRIDES f
       WHERE f.scenario_id = ''' || p_scenario_id || '''
         AND f.factor_type IN (''RUNOFF_RATE'', ''FACILITY_RATE'')
         AND o.outflow_category LIKE f.target_category';

    -- Apply HQLA haircut overrides
    EXECUTE IMMEDIATE
      'UPDATE LIQUIDITY_DEMO.' || v_schema_name || '.HQLA_BY_LEVEL h
       SET hqla_usd_capped = h.hqla_usd_capped * f.scenario_multiplier
       FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_FACTOR_OVERRIDES f
       WHERE f.scenario_id = ''' || p_scenario_id || '''
         AND f.factor_type = ''HAIRCUT''
         AND h.hqla_level LIKE f.target_category';

    -- Apply inflow overrides
    EXECUTE IMMEDIATE
      'UPDATE LIQUIDITY_DEMO.' || v_schema_name || '.INFLOWS_BY_CATEGORY i
       SET inflow_30d_usd = i.inflow_30d_usd * f.scenario_multiplier
       FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_FACTOR_OVERRIDES f
       WHERE f.scenario_id = ''' || p_scenario_id || '''
         AND f.factor_type = ''INFLOW_RATE''
         AND i.inflow_category LIKE f.target_category';

    -- Recalculate LCR_INPUTS from modified Gold clones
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
       outf AS (
           SELECT entity_id, currency, SUM(outflow_30d_usd) AS total_outflows_usd
           FROM LIQUIDITY_DEMO.' || v_schema_name || '.OUTFLOWS_BY_CATEGORY GROUP BY 1,2
       ),
       inf AS (
           SELECT entity_id, currency, SUM(inflow_30d_usd) AS total_inflows_raw_usd
           FROM LIQUIDITY_DEMO.' || v_schema_name || '.INFLOWS_BY_CATEGORY GROUP BY 1,2
       )
       SELECT
           COALESCE(h.entity_id,outf.entity_id) AS entity_id,
           COALESCE(h.currency, outf.currency)  AS currency,
           COALESCE(h.total_hqla_usd,0) + COALESCE(n.nostro_usd,0) AS total_hqla_usd,
           COALESCE(outf.total_outflows_usd,0)  AS total_outflows_usd,
           COALESCE(inf.total_inflows_raw_usd,0) AS total_inflows_raw_usd,
           LEAST(COALESCE(inf.total_inflows_raw_usd,0), COALESCE(outf.total_outflows_usd,0)*0.75) AS total_inflows_capped_usd,
           COALESCE(outf.total_outflows_usd,0) - LEAST(COALESCE(inf.total_inflows_raw_usd,0), COALESCE(outf.total_outflows_usd,0)*0.75) AS net_cash_outflows_usd,
           IFF(COALESCE(outf.total_outflows_usd,0) > 0,
               (COALESCE(h.total_hqla_usd,0)+COALESCE(n.nostro_usd,0)) /
               (COALESCE(outf.total_outflows_usd,0) - LEAST(COALESCE(inf.total_inflows_raw_usd,0), COALESCE(outf.total_outflows_usd,0)*0.75)), NULL) AS lcr_ratio,
           IFF(COALESCE(outf.total_outflows_usd,0) > 0,
               (COALESCE(h.total_hqla_usd,0)+COALESCE(n.nostro_usd,0)) /
               (COALESCE(outf.total_outflows_usd,0) - LEAST(COALESCE(inf.total_inflows_raw_usd,0), COALESCE(outf.total_outflows_usd,0)*0.75)) >= 1.0, NULL) AS lcr_compliant,
           ROUND(IFF(COALESCE(outf.total_outflows_usd,0) > 0,
               (COALESCE(h.total_hqla_usd,0)+COALESCE(n.nostro_usd,0)) /
               (COALESCE(outf.total_outflows_usd,0) - LEAST(COALESCE(inf.total_inflows_raw_usd,0), COALESCE(outf.total_outflows_usd,0)*0.75)) * 100, NULL), 1) AS lcr_pct,
           CURRENT_DATE() AS calculation_date
       FROM hqla h
       FULL OUTER JOIN nostro n    ON h.entity_id=n.entity_id AND h.currency=n.currency
       FULL OUTER JOIN outf        ON COALESCE(h.entity_id,n.entity_id)=outf.entity_id AND COALESCE(h.currency,n.currency)=outf.currency
       LEFT  JOIN inf              ON outf.entity_id=inf.entity_id AND outf.currency=inf.currency
       WHERE COALESCE(outf.total_outflows_usd,0) > 0';

    UPDATE LIQUIDITY_DEMO.SCENARIOS.SCENARIOS
    SET status = 'READY'
    WHERE scenario_id = p_scenario_id;

    v_result := 'Scenario ' || p_scenario_id || ' READY in schema LIQUIDITY_DEMO.' || v_schema_name;
    RETURN v_result;
END;
$$;

-- Seed the 4 scenarios
DELETE FROM SCENARIOS.SCENARIO_FACTOR_OVERRIDES;
DELETE FROM SCENARIOS.SCENARIOS;

INSERT INTO SCENARIOS.SCENARIOS (scenario_id, scenario_name, scenario_type, description, created_by, schema_name, status)
VALUES ('BAU', 'BAU Baseline', 'BAU', 'Production baseline — no changes. Reference for all comparisons.', 'SYSTEM', 'GOLD', 'READY');

INSERT INTO SCENARIOS.SCENARIOS (scenario_id, scenario_name, scenario_type, description, created_by)
VALUES
  ('BASEL_STRESS',     'Basel III Stress',            'STRESS',   'Retail runoff 5×, wholesale 2.5×, L2B haircut widens to 60%', 'SYSTEM'),
  ('RATE_SHOCK_300BP', 'Interest Rate Shock +300bp',  'WHAT_IF',  'Derivative collateral calls 3.5×, repo markets stressed',     'SYSTEM'),
  ('COMBINED_STRESS',  'Combined Bank Run + Rate Shock','STRESS',  'Simultaneous bank run and rate shock — worst case',           'SYSTEM');

INSERT INTO SCENARIOS.SCENARIO_FACTOR_OVERRIDES VALUES
  ('BASEL_STRESS', 'RUNOFF_RATE', 'RETAIL%',              1.0, 5.0,   'Retail runoff × 5'),
  ('BASEL_STRESS', 'RUNOFF_RATE', 'SME_NON%',             1.0, 3.0,   'SME non-op runoff × 3'),
  ('BASEL_STRESS', 'RUNOFF_RATE', 'WHOLESALE_NON_OP%',    1.0, 2.5,   'Wholesale non-op × 2.5'),
  ('BASEL_STRESS', 'HAIRCUT',     'L2B',                  1.0, 0.833, 'L2B value × 0.833 (haircut 50%→60%)'),
  ('BASEL_STRESS', 'HAIRCUT',     'L2A',                  1.0, 0.941, 'L2A value × 0.941 (haircut 15%→20%)'),
  ('RATE_SHOCK_300BP', 'RUNOFF_RATE', 'DERIVATIVE_OUTFLOWS',1.0, 3.5, 'Derivative outflows × 3.5'),
  ('RATE_SHOCK_300BP', 'RUNOFF_RATE', 'REPO_SECURED_L2A',   1.0, 1.33,'L2A repo × 1.33'),
  ('RATE_SHOCK_300BP', 'RUNOFF_RATE', 'REPO_SECURED_L2B',   1.0, 2.0, 'L2B repo × 2.0'),
  ('RATE_SHOCK_300BP', 'INFLOW_RATE', 'REVERSE_REPO%',      1.0, 0.70,'Reverse repo inflows × 0.7'),
  ('COMBINED_STRESS', 'RUNOFF_RATE', 'RETAIL%',             1.0, 5.0, 'Retail runoff × 5'),
  ('COMBINED_STRESS', 'RUNOFF_RATE', 'WHOLESALE_NON_OP%',   1.0, 2.5, 'Wholesale non-op × 2.5'),
  ('COMBINED_STRESS', 'RUNOFF_RATE', 'DERIVATIVE_OUTFLOWS', 1.0, 3.5, 'Derivative outflows × 3.5'),
  ('COMBINED_STRESS', 'RUNOFF_RATE', 'REPO_SECURED_L2%',    1.0, 1.5, 'L2 repo × 1.5'),
  ('COMBINED_STRESS', 'HAIRCUT',     'L2B',                 1.0, 0.833,'L2B value × 0.833'),
  ('COMBINED_STRESS', 'RUNOFF_RATE', 'FACILITY%',            1.0, 1.5, 'Facility drawdowns × 1.5'),
  ('COMBINED_STRESS', 'INFLOW_RATE', 'REVERSE_REPO%',        1.0, 0.60,'Reverse repo × 0.6');

SELECT scenario_id, scenario_name, scenario_type, status FROM SCENARIOS.SCENARIOS ORDER BY scenario_id;
