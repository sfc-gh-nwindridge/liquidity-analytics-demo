#!/usr/bin/env python3
"""
SPEC 1.2: Bronze Layer Ingestion
- Uploads all 38 CSVs to Snowflake internal stage
- Runs COPY INTO for each table
- Validates row counts match source CSV

Usage:
    conda activate SFsql
    cd spec_1_data_generation
    python ingest_bronze.py
"""
import os, time
import pandas as pd
import snowflake.connector
from pathlib import Path

BRONZE_DIR  = Path("data/bronze")
STAGE       = "@LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/bronze"
DATABASE    = "LIQUIDITY_DEMO"
SCHEMA      = "BRONZE"
WAREHOUSE   = "LIQUIDITY_WH"
CONNECTION  = os.getenv("SNOWFLAKE_CONNECTION_NAME", "demo_nwindridge")

# Table name -> CSV filename mapping (all lowercase CSV to uppercase table)
TABLES = [
    "LEGAL_ENTITIES", "CURRENCIES", "BUSINESS_LINES",
    "REGULATORY_RUNOFF_FACTORS", "REPO_ROLLOVER_ASSUMPTIONS", "COUNTERPARTIES",
    "PRODUCTS_INSTRUMENTS", "ASSET_CLASSIFICATIONS", "PREPAYMENT_CALL_ASSUMPTIONS",
    "SECURITIES_INVENTORY", "COLLATERAL_POSITIONS", "COLLATERAL_AGREEMENTS",
    "REPOS", "SECURITIES_LENDING_BORROWING",
    "DERIVATIVE_POSITIONS", "DERIVATIVE_CASH_FLOWS", "DERIVATIVE_COLLATERAL_CALLS",
    "ISDA_CSA_TERMS", "POTENTIAL_VALUATION_CHANGES",
    "UNSECURED_WHOLESALE_FUNDING", "INTERBANK_DEPOSITS", "CENTRAL_BANK_FACILITIES",
    "RETAIL_DEPOSITS", "SME_DEPOSITS", "DEPOSIT_STABILITY_INDICATORS",
    "COMMITTED_FACILITIES_GIVEN", "COMMITTED_FACILITIES_RECEIVED", "TRADE_FINANCE",
    "NOSTRO_BALANCES", "VOSTRO_BALANCES", "FX_SWAPS", "PAYMENT_FLOWS",
    "CONTINGENT_FUNDING_OBLIGATIONS", "DEBT_BUYBACK_OBLIGATIONS", "DOWNGRADE_TRIGGERS",
    "LOANS_PORTFOLIO", "EQUITY_CAPITAL", "TRADE_RECEIVABLES_PAYABLES",
]

def connect():
    print(f"Connecting via connection: {CONNECTION}")
    conn = snowflake.connector.connect(connection_name=CONNECTION)
    cur  = conn.cursor()
    cur.execute(f"USE ROLE ACCOUNTADMIN")
    cur.execute(f"USE DATABASE {DATABASE}")
    cur.execute(f"USE SCHEMA {SCHEMA}")
    cur.execute(f"USE WAREHOUSE {WAREHOUSE}")
    print(f"  Connected: {conn.account} | role=ACCOUNTADMIN | wh={WAREHOUSE}")
    return conn, cur

def upload_csvs(cur):
    """PUT all CSVs to stage."""
    print(f"\nUploading CSVs to stage {STAGE}/...")
    t0 = time.time()
    for tbl in TABLES:
        csv_path = BRONZE_DIR / f"{tbl.lower()}.csv"
        if not csv_path.exists():
            print(f"  WARNING: {csv_path} not found — skipping")
            continue
        abs_path = str(csv_path.resolve())
        cur.execute(
            f"PUT file://{abs_path} {STAGE}/ "
            f"AUTO_COMPRESS=TRUE OVERWRITE=TRUE PARALLEL=4"
        )
    elapsed = time.time() - t0
    print(f"  Upload complete ({elapsed:.0f}s)")

def copy_into(cur):
    """COPY INTO each Bronze table from stage."""
    print(f"\nCOPY INTO Bronze tables...")
    results = []
    for tbl in TABLES:
        csv_name = f"{tbl.lower()}.csv.gz"
        t0 = time.time()
        try:
            cur.execute(f"TRUNCATE TABLE IF EXISTS {SCHEMA}.{tbl}")
            cur.execute(f"""
                COPY INTO {SCHEMA}.{tbl}
                FROM {STAGE}/{csv_name}
                FILE_FORMAT = (
                    TYPE = 'CSV'
                    FIELD_OPTIONALLY_ENCLOSED_BY = '"'
                    SKIP_HEADER = 1
                    NULL_IF = ('', 'None', 'NULL', 'nan')
                    DATE_FORMAT = 'YYYY-MM-DD'
                    TIMESTAMP_FORMAT = 'YYYY-MM-DDTHH:MI:SS'
                    EMPTY_FIELD_AS_NULL = TRUE
                )
                ON_ERROR = 'CONTINUE'
            """)
            rows_loaded = cur.fetchone()[0] if cur.rowcount > 0 else 0
            elapsed     = time.time() - t0
            # Get actual row count
            cur.execute(f"SELECT COUNT(*) FROM {SCHEMA}.{tbl}")
            sf_count = cur.fetchone()[0]
            # Get source CSV count
            csv_path = BRONZE_DIR / f"{tbl.lower()}.csv"
            src_count = len(pd.read_csv(csv_path)) if csv_path.exists() else -1
            status = "✓" if sf_count == src_count else "≠"
            print(f"  {status} {tbl:<45} {sf_count:>8,} rows  ({elapsed:.1f}s)")
            results.append((tbl, src_count, sf_count, status))
        except Exception as e:
            print(f"  ✗ {tbl:<45} ERROR: {e}")
            results.append((tbl, -1, -1, "ERROR"))
    return results

def validate(results):
    print("\n" + "="*60)
    print("VALIDATION SUMMARY")
    print("="*60)
    ok    = [(t,s,f) for t,s,f,st in results if st == "✓"]
    mismatch = [(t,s,f) for t,s,f,st in results if st == "≠"]
    errors   = [(t,s,f) for t,s,f,st in results if st == "ERROR"]
    total_sf  = sum(f for _,_,f,st in results if st == "✓")

    print(f"  Tables loaded OK:     {len(ok)}/{len(results)}")
    print(f"  Row count mismatches: {len(mismatch)}")
    print(f"  Errors:               {len(errors)}")
    print(f"  Total rows in Bronze: {total_sf:,}")

    if mismatch:
        print("\n  Row count mismatches:")
        for t, s, f in mismatch:
            print(f"    {t}: source={s:,} snowflake={f:,}")
    if errors:
        print("\n  Errors:")
        for t, _, _ in errors:
            print(f"    {t}")

    if not mismatch and not errors:
        print("\n  ALL TABLES LOADED CORRECTLY ✓")
        print("  SPEC 1.2 COMPLETE ✓")
    print("="*60)

if __name__ == "__main__":
    print("="*60)
    print("SPEC 1.2: Bronze Layer Ingestion")
    print("="*60)
    conn, cur = connect()
    try:
        upload_csvs(cur)
        results = copy_into(cur)
        validate(results)
    finally:
        cur.close()
        conn.close()
