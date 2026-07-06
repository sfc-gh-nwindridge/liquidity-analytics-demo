USE ROLE ACCOUNTADMIN;
USE DATABASE LIQUIDITY_DEMO;
USE WAREHOUSE LIQUIDITY_WH;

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
    v_schema VARCHAR := 'SCN_' || UPPER(p_scenario_id);
BEGIN
    -- Upsert: delete existing then insert (simpler than MERGE for parameter binding)
    DELETE FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIOS WHERE scenario_id = :p_scenario_id;
    INSERT INTO LIQUIDITY_DEMO.SCENARIOS.SCENARIOS
        (scenario_id, scenario_name, scenario_type, description, created_by, schema_name, status)
    VALUES
        (:p_scenario_id, :p_scenario_name, :p_scenario_type, :p_description, :p_created_by, :v_schema, 'RUNNING');

    -- Transient schema — zero Time Travel storage cost
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT SCHEMA LIQUIDITY_DEMO.' || v_schema ||
                      ' DATA_RETENTION_TIME_IN_DAYS = 0';

    -- Zero-copy clone Gold tables (instant, zero storage until modified)
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema || '.HQLA_BY_LEVEL        CLONE LIQUIDITY_DEMO.GOLD.HQLA_BY_LEVEL';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema || '.OUTFLOWS_BY_CATEGORY CLONE LIQUIDITY_DEMO.GOLD.OUTFLOWS_BY_CATEGORY';
    EXECUTE IMMEDIATE 'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema || '.INFLOWS_BY_CATEGORY  CLONE LIQUIDITY_DEMO.GOLD.INFLOWS_BY_CATEGORY';

    -- Apply outflow overrides
    EXECUTE IMMEDIATE
      'UPDATE LIQUIDITY_DEMO.' || v_schema || '.OUTFLOWS_BY_CATEGORY o
       SET outflow_30d_usd = o.outflow_30d_usd * f.scenario_multiplier
       FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_FACTOR_OVERRIDES f
       WHERE f.scenario_id = ''' || :p_scenario_id || '''
         AND f.factor_type IN (''RUNOFF_RATE'',''FACILITY_RATE'')
         AND o.outflow_category LIKE f.target_category';

    -- Apply HQLA haircut overrides
    EXECUTE IMMEDIATE
      'UPDATE LIQUIDITY_DEMO.' || v_schema || '.HQLA_BY_LEVEL h
       SET hqla_usd_capped = h.hqla_usd_capped * f.scenario_multiplier
       FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_FACTOR_OVERRIDES f
       WHERE f.scenario_id = ''' || :p_scenario_id || '''
         AND f.factor_type = ''HAIRCUT''
         AND h.hqla_level LIKE f.target_category';

    -- Apply inflow overrides
    EXECUTE IMMEDIATE
      'UPDATE LIQUIDITY_DEMO.' || v_schema || '.INFLOWS_BY_CATEGORY i
       SET inflow_30d_usd = i.inflow_30d_usd * f.scenario_multiplier
       FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_FACTOR_OVERRIDES f
       WHERE f.scenario_id = ''' || :p_scenario_id || '''
         AND f.factor_type = ''INFLOW_RATE''
         AND i.inflow_category LIKE f.target_category';

    -- Recalculate LCR from modified Gold clones
    EXECUTE IMMEDIATE
      'CREATE OR REPLACE TRANSIENT TABLE LIQUIDITY_DEMO.' || v_schema || '.LCR_INPUTS AS
       WITH h AS (SELECT entity_id, currency, SUM(hqla_usd_capped) AS hqla FROM LIQUIDITY_DEMO.' || v_schema || '.HQLA_BY_LEVEL GROUP BY 1,2),
            n AS (SELECT entity_id, currency, SUM(balance_usd)      AS cash FROM LIQUIDITY_DEMO.BRONZE.NOSTRO_BALANCES GROUP BY 1,2),
            o AS (SELECT entity_id, currency, SUM(outflow_30d_usd)  AS out  FROM LIQUIDITY_DEMO.' || v_schema || '.OUTFLOWS_BY_CATEGORY GROUP BY 1,2),
            i AS (SELECT entity_id, currency, SUM(inflow_30d_usd)   AS inf  FROM LIQUIDITY_DEMO.' || v_schema || '.INFLOWS_BY_CATEGORY  GROUP BY 1,2)
       SELECT
           COALESCE(h.entity_id,o.entity_id)               AS entity_id,
           COALESCE(h.currency, o.currency)                AS currency,
           COALESCE(h.hqla,0)+COALESCE(n.cash,0)          AS total_hqla_usd,
           COALESCE(o.out,0)                               AS total_outflows_usd,
           COALESCE(i.inf,0)                               AS total_inflows_raw_usd,
           LEAST(COALESCE(i.inf,0), COALESCE(o.out,0)*0.75) AS total_inflows_capped_usd,
           COALESCE(o.out,0)-LEAST(COALESCE(i.inf,0),COALESCE(o.out,0)*0.75) AS net_cash_outflows_usd,
           ROUND(IFF(COALESCE(o.out,0)>0, (COALESCE(h.hqla,0)+COALESCE(n.cash,0)) /
               (COALESCE(o.out,0)-LEAST(COALESCE(i.inf,0),COALESCE(o.out,0)*0.75))*100, NULL),1) AS lcr_pct,
           IFF(COALESCE(o.out,0)>0, (COALESCE(h.hqla,0)+COALESCE(n.cash,0)) /
               (COALESCE(o.out,0)-LEAST(COALESCE(i.inf,0),COALESCE(o.out,0)*0.75)) >= 1.0, NULL) AS lcr_compliant,
           CURRENT_DATE() AS calculation_date
       FROM h FULL OUTER JOIN n ON h.entity_id=n.entity_id AND h.currency=n.currency
            FULL OUTER JOIN o ON COALESCE(h.entity_id,n.entity_id)=o.entity_id AND COALESCE(h.currency,n.currency)=o.currency
            LEFT JOIN i ON o.entity_id=i.entity_id AND o.currency=i.currency
       WHERE COALESCE(o.out,0) > 0';

    UPDATE LIQUIDITY_DEMO.SCENARIOS.SCENARIOS SET status='READY' WHERE scenario_id=:p_scenario_id;
    RETURN 'Scenario ' || :p_scenario_id || ' READY in LIQUIDITY_DEMO.' || v_schema;
END;
$$;

SELECT 'Procedure updated' AS status;
