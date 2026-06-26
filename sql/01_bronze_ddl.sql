-- SPEC 1.2: Bronze Layer DDL
-- All tables are append-only, clustered on (snapshot_date) where applicable
-- Run in LIQUIDITY_DEMO database as ACCOUNTADMIN

USE ROLE ACCOUNTADMIN;
USE DATABASE LIQUIDITY_DEMO;
USE WAREHOUSE LIQUIDITY_WH;
USE SCHEMA BRONZE;

-- ============================================================
-- SECTION 1: REFERENCE TABLES
-- ============================================================

CREATE OR REPLACE TABLE BRONZE.LEGAL_ENTITIES (
    entity_id           VARCHAR(20)   NOT NULL,
    name                VARCHAR(100),
    jurisdiction        VARCHAR(10),
    regulator           VARCHAR(20),
    consolidation_group VARCHAR(20)
) COMMENT = 'Legal entity reference data';

CREATE OR REPLACE TABLE BRONZE.CURRENCIES (
    currency_code           VARCHAR(5)    NOT NULL,
    is_significant_currency BOOLEAN,
    fx_rate_to_usd          FLOAT
) COMMENT = 'Currency reference with FX rates';

CREATE OR REPLACE TABLE BRONZE.BUSINESS_LINES (
    business_unit       VARCHAR(50),
    desk                VARCHAR(50),
    trading_book_flag   BOOLEAN
) COMMENT = 'Business line and desk reference';

CREATE OR REPLACE TABLE BRONZE.REGULATORY_RUNOFF_FACTORS (
    product_type        VARCHAR(50),
    counterparty_type   VARCHAR(50),
    maturity_bucket     VARCHAR(20),
    run_off_rate        FLOAT,
    inflow_rate         FLOAT,
    asf_factor          FLOAT,
    rsf_factor          FLOAT
) COMMENT = 'Basel III regulatory run-off and inflow rates by product/counterparty';

CREATE OR REPLACE TABLE BRONZE.REPO_ROLLOVER_ASSUMPTIONS (
    collateral_type             VARCHAR(20),
    counterparty_type           VARCHAR(20),
    historical_rollover_rate    FLOAT,
    stress_rollover_rate        FLOAT
) COMMENT = 'Repo rollover probability assumptions for stress modelling';

CREATE OR REPLACE TABLE BRONZE.COUNTERPARTIES (
    counterparty_id     VARCHAR(20)   NOT NULL,
    name                VARCHAR(100),
    type                VARCHAR(30),
    credit_rating       VARCHAR(10),
    is_connected        BOOLEAN,
    jurisdiction        VARCHAR(10)
) COMMENT = 'Counterparty master data'
CLUSTER BY (type);

-- ============================================================
-- SECTION 2: INSTRUMENTS
-- ============================================================

CREATE OR REPLACE TABLE BRONZE.PRODUCTS_INSTRUMENTS (
    instrument_id   VARCHAR(50)   NOT NULL,
    type            VARCHAR(30),
    isin            VARCHAR(20),
    cusip           VARCHAR(20),
    currency        VARCHAR(5),
    maturity_date   DATE,
    coupon          FLOAT,
    issuer          VARCHAR(100),
    hqla_source     VARCHAR(15),
    is_callable     BOOLEAN,
    call_date       DATE,
    snapshot_date   DATE
) COMMENT = 'Financial instrument reference data including real Treasury CUSIPs'
CLUSTER BY (hqla_source);

CREATE OR REPLACE TABLE BRONZE.ASSET_CLASSIFICATIONS (
    instrument_id       VARCHAR(50)   NOT NULL,
    hqla_level          VARCHAR(5),
    basel_asset_class   VARCHAR(30),
    haircut_pct         FLOAT,
    rsf_factor          FLOAT
) COMMENT = 'Basel III HQLA classification and haircut factors';

CREATE OR REPLACE TABLE BRONZE.PREPAYMENT_CALL_ASSUMPTIONS (
    instrument_id       VARCHAR(50),
    assumption_type     VARCHAR(20),
    assumption_value    FLOAT,
    effective_date      DATE,
    scenario_id         VARCHAR(50)
) COMMENT = 'Prepayment (CPR/PSA) and call probability assumptions for WAL calculation';

-- ============================================================
-- SECTION 3: SECURITIES & COLLATERAL
-- ============================================================

CREATE OR REPLACE TABLE BRONZE.SECURITIES_INVENTORY (
    position_id         VARCHAR(20)   NOT NULL,
    entity_id           VARCHAR(20),
    instrument_id       VARCHAR(50),
    custodian           VARCHAR(20),
    face_value          FLOAT,
    market_value        FLOAT,
    currency            VARCHAR(5),
    encumbrance_flag    BOOLEAN,
    encumbrance_reason  VARCHAR(50),
    snapshot_date       DATE
) COMMENT = 'Securities holdings with encumbrance status for HQLA calculation'
CLUSTER BY (snapshot_date, entity_id);

CREATE OR REPLACE TABLE BRONZE.COLLATERAL_POSITIONS (
    collateral_id       VARCHAR(20),
    entity_id           VARCHAR(20),
    direction           VARCHAR(10),
    instrument_id       VARCHAR(50),
    hqla_level          VARCHAR(5),
    rehyp_eligible      BOOLEAN,
    margin_type         VARCHAR(5),
    market_value        FLOAT,
    currency            VARCHAR(5),
    snapshot_date       DATE
) COMMENT = 'Collateral posted and received positions'
CLUSTER BY (snapshot_date, entity_id);

CREATE OR REPLACE TABLE BRONZE.COLLATERAL_AGREEMENTS (
    agreement_id        VARCHAR(20),
    counterparty_id     VARCHAR(20),
    type                VARCHAR(10),
    threshold           FLOAT,
    mta                 FLOAT,
    rounding            FLOAT,
    currency            VARCHAR(5)
) COMMENT = 'CSA/GMRA/GMSLA collateral agreement terms';

-- ============================================================
-- SECTION 4: REPOS & SECURITIES LENDING
-- ============================================================

CREATE OR REPLACE TABLE BRONZE.REPOS (
    repo_id             VARCHAR(20)   NOT NULL,
    entity_id           VARCHAR(20),
    direction           VARCHAR(20),
    collateral_type     VARCHAR(15),
    hqla_level          VARCHAR(5),
    counterparty_id     VARCHAR(20),
    start_date          DATE,
    end_date            DATE,
    notional            FLOAT,
    haircut_pct         FLOAT,
    rate                FLOAT,
    currency            VARCHAR(5),
    instrument_id       VARCHAR(50),
    snapshot_date       DATE
) COMMENT = 'Repo and reverse repo transactions — key LCR outflow and inflow driver'
CLUSTER BY (snapshot_date, direction, entity_id);

CREATE OR REPLACE TABLE BRONZE.SECURITIES_LENDING_BORROWING (
    slb_id              VARCHAR(20),
    entity_id           VARCHAR(20),
    direction           VARCHAR(10),
    instrument_id       VARCHAR(50),
    collateral_type     VARCHAR(20),
    counterparty_id     VARCHAR(20),
    start_date          DATE,
    end_date            DATE,
    notional            FLOAT,
    currency            VARCHAR(5),
    snapshot_date       DATE
) COMMENT = 'Securities lending and borrowing transactions';

-- ============================================================
-- SECTION 5: DERIVATIVES
-- ============================================================

CREATE OR REPLACE TABLE BRONZE.DERIVATIVE_POSITIONS (
    trade_id            VARCHAR(20)   NOT NULL,
    entity_id           VARCHAR(20),
    product_type        VARCHAR(30),
    notional            FLOAT,
    mtm                 FLOAT,
    cleared_flag        BOOLEAN,
    ccp_id              VARCHAR(20),
    counterparty_id     VARCHAR(20),
    currency            VARCHAR(5),
    maturity_date       DATE,
    snapshot_date       DATE
) COMMENT = 'OTC derivative trade positions'
CLUSTER BY (snapshot_date, entity_id, product_type);

CREATE OR REPLACE TABLE BRONZE.DERIVATIVE_CASH_FLOWS (
    trade_id            VARCHAR(20),
    flow_date           DATE,
    flow_type           VARCHAR(15),
    amount_local        FLOAT,
    currency            VARCHAR(5),
    direction           VARCHAR(5)
) COMMENT = 'Scheduled derivative cash flows — margin, coupon, settlement'
CLUSTER BY (flow_date);

CREATE OR REPLACE TABLE BRONZE.DERIVATIVE_COLLATERAL_CALLS (
    trade_id            VARCHAR(20),
    call_date           DATE,
    call_type           VARCHAR(5),
    amount              FLOAT,
    currency            VARCHAR(5)
) COMMENT = 'Derivative collateral calls (VM and IM)';

CREATE OR REPLACE TABLE BRONZE.ISDA_CSA_TERMS (
    counterparty_id         VARCHAR(20),
    threshold               FLOAT,
    mta                     FLOAT,
    independent_amount      FLOAT,
    currency                VARCHAR(5)
) COMMENT = 'ISDA CSA terms by counterparty for derivative collateral calculation';

CREATE OR REPLACE TABLE BRONZE.POTENTIAL_VALUATION_CHANGES (
    instrument_id                   VARCHAR(50),
    stress_scenario                 VARCHAR(30),
    stressed_mtm_change             FLOAT,
    additional_collateral_outflow   FLOAT
) COMMENT = 'Stressed MTM shocks and resulting additional collateral outflows';

-- ============================================================
-- SECTION 6: WHOLESALE FUNDING
-- ============================================================

CREATE OR REPLACE TABLE BRONZE.UNSECURED_WHOLESALE_FUNDING (
    funding_id          VARCHAR(20),
    entity_id           VARCHAR(20),
    counterparty_id     VARCHAR(20),
    counterparty_type   VARCHAR(30),
    instrument_type     VARCHAR(30),
    operational_flag    BOOLEAN,
    maturity_date       DATE,
    amount              FLOAT,
    currency            VARCHAR(5),
    snapshot_date       DATE
) COMMENT = 'Unsecured wholesale funding — key LCR outflow driver'
CLUSTER BY (snapshot_date, entity_id, maturity_date);

CREATE OR REPLACE TABLE BRONZE.INTERBANK_DEPOSITS (
    deposit_id          VARCHAR(20),
    entity_id           VARCHAR(20),
    counterparty_id     VARCHAR(20),
    direction           VARCHAR(10),
    tenor_days          INTEGER,
    amount              FLOAT,
    currency            VARCHAR(5),
    maturity_date       DATE,
    snapshot_date       DATE
) COMMENT = 'Interbank placements (placed) and takings (taken)'
CLUSTER BY (snapshot_date, direction);

CREATE OR REPLACE TABLE BRONZE.CENTRAL_BANK_FACILITIES (
    facility_id             VARCHAR(50),
    entity_id               VARCHAR(20),
    facility_type           VARCHAR(30),
    drawn                   FLOAT,
    undrawn                 FLOAT,
    eligible_collateral     VARCHAR(20),
    currency                VARCHAR(5),
    snapshot_date           DATE
) COMMENT = 'Central bank liquidity facilities (discount window, repo facilities)';

-- ============================================================
-- SECTION 7: RETAIL & SME DEPOSITS
-- ============================================================

CREATE OR REPLACE TABLE BRONZE.RETAIL_DEPOSITS (
    account_id      VARCHAR(20)   NOT NULL,
    entity_id       VARCHAR(20),
    deposit_type    VARCHAR(15),
    insured_flag    BOOLEAN,
    stable_flag     BOOLEAN,
    amount          FLOAT,
    currency        VARCHAR(5),
    maturity_date   DATE,
    snapshot_date   DATE
) COMMENT = 'Retail deposit accounts — 500K accounts, primary LCR outflow component'
CLUSTER BY (snapshot_date, entity_id, stable_flag);

CREATE OR REPLACE TABLE BRONZE.SME_DEPOSITS (
    account_id          VARCHAR(20)   NOT NULL,
    entity_id           VARCHAR(20),
    counterparty_id     VARCHAR(20),
    operational_flag    BOOLEAN,
    amount              FLOAT,
    currency            VARCHAR(5),
    maturity_date       DATE,
    snapshot_date       DATE
) COMMENT = 'SME deposit accounts'
CLUSTER BY (snapshot_date, entity_id);

CREATE OR REPLACE TABLE BRONZE.DEPOSIT_STABILITY_INDICATORS (
    account_id              VARCHAR(20)   NOT NULL,
    account_age_months      INTEGER,
    num_products            INTEGER,
    direct_salary_credit    BOOLEAN,
    digital_only_flag       BOOLEAN,
    rate_sensitivity        FLOAT
) COMMENT = 'Deposit stability features for behavioural modelling';

-- ============================================================
-- SECTION 8: CREDIT & LIQUIDITY FACILITIES
-- ============================================================

CREATE OR REPLACE TABLE BRONZE.COMMITTED_FACILITIES_GIVEN (
    facility_id         VARCHAR(20),
    entity_id           VARCHAR(20),
    counterparty_id     VARCHAR(20),
    counterparty_type   VARCHAR(20),
    facility_type       VARCHAR(30),
    drawn               FLOAT,
    undrawn             FLOAT,
    maturity_date       DATE,
    currency            VARCHAR(5),
    snapshot_date       DATE
) COMMENT = 'Credit and liquidity facilities extended to counterparties'
CLUSTER BY (snapshot_date, counterparty_type);

CREATE OR REPLACE TABLE BRONZE.COMMITTED_FACILITIES_RECEIVED (
    facility_id     VARCHAR(20),
    entity_id       VARCHAR(20),
    provider_id     VARCHAR(20),
    facility_type   VARCHAR(30),
    drawn           FLOAT,
    undrawn         FLOAT,
    maturity_date   DATE,
    currency        VARCHAR(5),
    snapshot_date   DATE
) COMMENT = 'Liquidity facilities received from other banks';

CREATE OR REPLACE TABLE BRONZE.TRADE_FINANCE (
    tf_id               VARCHAR(20),
    entity_id           VARCHAR(20),
    counterparty_id     VARCHAR(20),
    instrument_type     VARCHAR(40),
    amount              FLOAT,
    currency            VARCHAR(5),
    maturity_date       DATE,
    snapshot_date       DATE
) COMMENT = 'Letters of credit, guarantees, trade finance instruments';

-- ============================================================
-- SECTION 9: FX & CASH MANAGEMENT
-- ============================================================

CREATE OR REPLACE TABLE BRONZE.NOSTRO_BALANCES (
    account_id          VARCHAR(20),
    entity_id           VARCHAR(20),
    correspondent_bank  VARCHAR(30),
    currency            VARCHAR(5),
    balance             FLOAT,
    balance_usd         FLOAT,
    timestamp           TIMESTAMP_NTZ,
    snapshot_date       DATE
) COMMENT = 'Nostro account balances — Level 1 HQLA cash component'
CLUSTER BY (snapshot_date, entity_id, currency);

CREATE OR REPLACE TABLE BRONZE.VOSTRO_BALANCES (
    account_id      VARCHAR(20),
    entity_id       VARCHAR(20),
    respondent_bank VARCHAR(20),
    currency        VARCHAR(5),
    balance         FLOAT,
    timestamp       TIMESTAMP_NTZ,
    snapshot_date   DATE
) COMMENT = 'Vostro balances for correspondent banking relationships';

CREATE OR REPLACE TABLE BRONZE.FX_SWAPS (
    swap_id             VARCHAR(20),
    entity_id           VARCHAR(20),
    counterparty_id     VARCHAR(20),
    near_date           DATE,
    far_date            DATE,
    buy_currency        VARCHAR(5),
    sell_currency       VARCHAR(5),
    near_notional       FLOAT,
    far_notional        FLOAT,
    snapshot_date       DATE
) COMMENT = 'FX swap transactions for multi-currency liquidity management';

CREATE OR REPLACE TABLE BRONZE.PAYMENT_FLOWS (
    flow_id             VARCHAR(20),
    entity_id           VARCHAR(20),
    currency            VARCHAR(5),
    settlement_system   VARCHAR(20),
    flow_date           DATE,
    flow_time           TIME,
    amount              FLOAT,
    direction           VARCHAR(5)
) COMMENT = 'Intraday payment obligations across settlement systems (CHAPS, TARGET2, Fedwire)'
CLUSTER BY (flow_date, settlement_system);

-- ============================================================
-- SECTION 10: OFF-BALANCE SHEET
-- ============================================================

CREATE OR REPLACE TABLE BRONZE.CONTINGENT_FUNDING_OBLIGATIONS (
    obligation_id       VARCHAR(20),
    entity_id           VARCHAR(20),
    vehicle_type        VARCHAR(30),
    amount              FLOAT,
    currency            VARCHAR(5),
    trigger_condition   VARCHAR(30),
    snapshot_date       DATE
) COMMENT = 'SPE and conduit backstop obligations';

CREATE OR REPLACE TABLE BRONZE.DEBT_BUYBACK_OBLIGATIONS (
    obligation_id   VARCHAR(20),
    entity_id       VARCHAR(20),
    instrument_id   VARCHAR(50),
    amount          FLOAT,
    currency        VARCHAR(5),
    snapshot_date   DATE
) COMMENT = 'Market-making obligations on own debt issuance';

CREATE OR REPLACE TABLE BRONZE.DOWNGRADE_TRIGGERS (
    trigger_id              VARCHAR(20),
    entity_id               VARCHAR(20),
    counterparty_id         VARCHAR(20),
    notches_down            INTEGER,
    additional_collateral   FLOAT,
    additional_funding      FLOAT,
    currency                VARCHAR(5)
) COMMENT = 'Additional collateral/funding obligations triggered by credit rating downgrades';

-- ============================================================
-- SECTION 11: NEW TABLES (SPEC 0.1 additions)
-- ============================================================

CREATE OR REPLACE TABLE BRONZE.LOANS_PORTFOLIO (
    loan_id                     VARCHAR(20)   NOT NULL,
    entity_id                   VARCHAR(20),
    counterparty_id             VARCHAR(20),
    loan_type                   VARCHAR(30),
    amount_local                FLOAT,
    amount_usd                  FLOAT,
    currency                    VARCHAR(5),
    maturity_date               DATE,
    residual_maturity_bucket    VARCHAR(15),
    performing_flag             BOOLEAN,
    collateral_type             VARCHAR(15),
    collateral_hqla_level       VARCHAR(5),
    interest_rate               FLOAT,
    snapshot_date               DATE
) COMMENT = 'Loan portfolio — NSFR RSF source (50-85% factors) and LCR inflow source'
CLUSTER BY (snapshot_date, loan_type, performing_flag);

CREATE OR REPLACE TABLE BRONZE.EQUITY_CAPITAL (
    entity_id           VARCHAR(20),
    capital_type        VARCHAR(10),
    instrument_type     VARCHAR(20),
    amount              FLOAT,
    currency            VARCHAR(5),
    effective_date      DATE,
    maturity_date       DATE,
    snapshot_date       DATE
) COMMENT = 'Regulatory capital (T1/AT1/T2) — 100% ASF weight for NSFR';

CREATE OR REPLACE TABLE BRONZE.TRADE_RECEIVABLES_PAYABLES (
    settlement_id       VARCHAR(20)   NOT NULL,
    entity_id           VARCHAR(20),
    counterparty_id     VARCHAR(20),
    direction           VARCHAR(12),
    instrument_id       VARCHAR(50),
    trade_date          DATE,
    settlement_date     DATE,
    amount_local        FLOAT,
    currency            VARCHAR(5),
    asset_class         VARCHAR(10),
    status              VARCHAR(10),
    snapshot_date       DATE
) COMMENT = 'Unsettled trade receivables and payables — drives Current/Quick Ratio'
CLUSTER BY (snapshot_date, direction, asset_class);

-- Verification
SHOW TABLES IN SCHEMA BRONZE;
SELECT COUNT(*) as table_count FROM INFORMATION_SCHEMA.TABLES
WHERE TABLE_SCHEMA = 'BRONZE' AND TABLE_TYPE = 'BASE TABLE';
