USE ROLE ACCOUNTADMIN;
USE DATABASE LIQUIDITY_DEMO;
USE WAREHOUSE LIQUIDITY_WH;

CREATE SCHEMA IF NOT EXISTS RESULTS COMMENT = 'Framework calculation outputs — LCR, NSFR, ratios, WAM/WAL';

CREATE OR REPLACE TABLE RESULTS.LCR_FRAMEWORK_RESULTS (
    framework               VARCHAR(20)   NOT NULL,
    entity_id               VARCHAR(20),
    currency                VARCHAR(5),
    total_hqla_usd          FLOAT,
    total_outflows_usd      FLOAT,
    total_inflows_capped_usd FLOAT,
    net_cash_outflows_usd   FLOAT,
    lcr_ratio               FLOAT,
    lcr_pct                 FLOAT,
    lcr_compliant           BOOLEAN,
    execution_seconds       FLOAT,
    execution_timestamp     TIMESTAMP_NTZ,
    data_mode               VARCHAR(10)   DEFAULT 'TABLE'
) COMMENT = 'LCR results from all 5 compute frameworks';

CREATE OR REPLACE TABLE RESULTS.NSFR_FRAMEWORK_RESULTS (
    framework               VARCHAR(20),
    entity_id               VARCHAR(20),
    currency                VARCHAR(5),
    total_asf_usd           FLOAT,
    total_rsf_usd           FLOAT,
    nsfr_ratio              FLOAT,
    nsfr_pct                FLOAT,
    nsfr_compliant          BOOLEAN,
    execution_seconds       FLOAT,
    execution_timestamp     TIMESTAMP_NTZ,
    data_mode               VARCHAR(10)   DEFAULT 'TABLE'
) COMMENT = 'NSFR results from all 5 compute frameworks';

CREATE OR REPLACE TABLE RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS (
    framework               VARCHAR(20),
    entity_id               VARCHAR(20),
    currency                VARCHAR(5),
    current_ratio           FLOAT,
    quick_ratio             FLOAT,
    cash_ratio              FLOAT,
    execution_seconds       FLOAT,
    execution_timestamp     TIMESTAMP_NTZ,
    data_mode               VARCHAR(10)   DEFAULT 'TABLE'
) COMMENT = 'Current, Quick, Cash ratios from all 5 frameworks';

CREATE OR REPLACE TABLE RESULTS.WAM_WAL_FRAMEWORK_RESULTS (
    framework               VARCHAR(20),
    entity_id               VARCHAR(20),
    currency                VARCHAR(5),
    hqla_level              VARCHAR(5),
    wam_years               FLOAT,
    wal_years               FLOAT,
    total_market_value_usd  FLOAT,
    execution_seconds       FLOAT,
    execution_timestamp     TIMESTAMP_NTZ,
    data_mode               VARCHAR(10)   DEFAULT 'TABLE'
) COMMENT = 'WAM and WAL results from all 5 frameworks';

SELECT 'RESULTS schema ready' AS status;
