"""
SPEC 4.3: LCR Calculation — Polars (Lazy Evaluation)
Identical logic to PySpark and Scala Spark.
Uses Polars lazy frames for columnar, single-node computation.
Data read from Snowflake via connector → Arrow → Polars LazyFrame.
"""
import time, os
from datetime import datetime
import polars as pl
import snowflake.connector

FRAMEWORK  = "POLARS"
DATA_MODE  = os.getenv("LCR_DATA_MODE", "TABLE")
DATABASE   = "LIQUIDITY_DEMO"
CONNECTION = os.getenv("SNOWFLAKE_CONNECTION_NAME", "demo_nwindridge")

t_total_start = time.perf_counter()
print(f"{'='*60}")
print(f" LCR Calculation — {FRAMEWORK} {pl.__version__}")
print(f" Data mode: {DATA_MODE}")
print(f" Started:   {datetime.now().strftime('%H:%M:%S')}")
print(f"{'='*60}")

# ── Connect to Snowflake ───────────────────────────────────
t0 = time.perf_counter()
conn = snowflake.connector.connect(connection_name=CONNECTION)
cur  = conn.cursor()
cur.execute(f"USE DATABASE {DATABASE}")
cur.execute("USE WAREHOUSE LIQUIDITY_WH")
t_conn = time.perf_counter() - t0
print(f"\nConnected to Snowflake in {t_conn:.2f}s")

# ── Helper: fetch table as Polars LazyFrame via Arrow ──────
def read_table(sql: str) -> pl.LazyFrame:
    cur.execute(sql)
    arrow = cur.fetch_arrow_all()
    df = pl.from_arrow(arrow)
    return df.rename({c: c.lower() for c in df.columns}).lazy()

# ── Load Data ──────────────────────────────────────────────
t0 = time.perf_counter()
hqla_raw_lf  = read_table(f"SELECT * FROM {DATABASE}.GOLD.HQLA_BY_LEVEL")
outflows_lf  = read_table(f"SELECT * FROM {DATABASE}.GOLD.OUTFLOWS_BY_CATEGORY")
inflows_lf   = read_table(f"SELECT * FROM {DATABASE}.GOLD.INFLOWS_BY_CATEGORY")
nostro_lf    = read_table(
    f"SELECT entity_id, currency, SUM(balance_usd) AS nostro_usd "
    f"FROM {DATABASE}.BRONZE.NOSTRO_BALANCES GROUP BY 1,2"
)
t_load = time.perf_counter() - t0
print(f"Data loaded in {t_load:.2f}s  (lazy — not yet evaluated)")

# ── Step 1: HQLA by entity+currency ───────────────────────
hqla_by_entity_lf = (
    hqla_raw_lf
    .group_by(["entity_id", "currency"])
    .agg([
        pl.col("hqla_usd_capped").sum().alias("hqla_securities_usd"),
        pl.when(pl.col("hqla_level") == "L1")
          .then(pl.col("hqla_usd_capped")).otherwise(0).sum().alias("l1_hqla_usd"),
        pl.when(pl.col("hqla_level") == "L2A")
          .then(pl.col("hqla_usd_capped")).otherwise(0).sum().alias("l2a_hqla_usd"),
        pl.when(pl.col("hqla_level") == "L2B")
          .then(pl.col("hqla_usd_capped")).otherwise(0).sum().alias("l2b_hqla_usd"),
    ])
)

hqla_lf = (
    hqla_by_entity_lf
    .join(nostro_lf, on=["entity_id", "currency"], how="left")
    .with_columns(pl.col("nostro_usd").fill_null(0.0))
    .with_columns(
        (pl.col("hqla_securities_usd") + pl.col("nostro_usd")).alias("total_hqla_usd")
    )
)

# ── Step 2: Total outflows ─────────────────────────────────
total_outflows_lf = (
    outflows_lf
    .group_by(["entity_id", "currency"])
    .agg([
        pl.col("outflow_30d_usd").sum().alias("total_outflows_usd"),
        pl.when(pl.col("outflow_category").str.starts_with("RETAIL"))
          .then(pl.col("outflow_30d_usd")).otherwise(0).sum().alias("retail_out"),
        pl.when(pl.col("outflow_category").str.starts_with("WHOLESALE"))
          .then(pl.col("outflow_30d_usd")).otherwise(0).sum().alias("wholesale_out"),
        pl.when(pl.col("outflow_category").str.starts_with("REPO"))
          .then(pl.col("outflow_30d_usd")).otherwise(0).sum().alias("repo_out"),
        pl.when(pl.col("outflow_category") == "DERIVATIVE_OUTFLOWS")
          .then(pl.col("outflow_30d_usd")).otherwise(0).sum().alias("deriv_out"),
    ])
)

# ── Step 3: Total inflows ──────────────────────────────────
total_inflows_lf = (
    inflows_lf
    .group_by(["entity_id", "currency"])
    .agg(pl.col("inflow_30d_usd").sum().alias("total_inflows_raw_usd"))
)

# ── Step 4: LCR = HQLA / (Outflows - min(Inflows, 75%×Outflows)) ──
# Polars executes all lazy transformations in one optimised pass here
lcr_lf = (
    hqla_lf
    .join(total_outflows_lf, on=["entity_id", "currency"], how="inner")
    .join(total_inflows_lf,  on=["entity_id", "currency"], how="left")
    .with_columns(pl.col("total_inflows_raw_usd").fill_null(0.0))
    .with_columns(
        (pl.col("total_outflows_usd") * 0.75).alias("inflow_cap_usd")
    )
    .with_columns(
        pl.min_horizontal("total_inflows_raw_usd", "inflow_cap_usd")
          .alias("total_inflows_capped_usd")
    )
    .with_columns(
        (pl.col("total_outflows_usd") - pl.col("total_inflows_capped_usd"))
          .alias("net_cash_outflows_usd")
    )
    .with_columns(
        (pl.col("total_hqla_usd") / pl.col("net_cash_outflows_usd"))
          .alias("lcr_ratio")
    )
    .with_columns([
        (pl.col("lcr_ratio") * 100.0).round(1).alias("lcr_pct"),
        (pl.col("lcr_ratio") >= 1.0).alias("lcr_compliant"),
        pl.lit(FRAMEWORK).alias("framework"),
        pl.lit(DATA_MODE).alias("data_mode"),
    ])
)

# ── Evaluate lazy plan (all transforms execute now) ────────
t_eval_start = time.perf_counter()
lcr_df = lcr_lf.collect()
t_eval = time.perf_counter() - t_eval_start
print(f"\nLazy plan executed in {t_eval:.2f}s  |  {len(lcr_df)} rows")

# ── Display results ────────────────────────────────────────
print("\n=== HQLA by Entity & Currency ===")
print(
    lcr_df.select([
        "entity_id","currency",
        (pl.col("nostro_usd")     / 1e9).round(2).alias("nostro_bn"),
        (pl.col("l1_hqla_usd")   / 1e9).round(2).alias("l1_bn"),
        (pl.col("l2a_hqla_usd")  / 1e9).round(2).alias("l2a_bn"),
        (pl.col("l2b_hqla_usd")  / 1e9).round(2).alias("l2b_bn"),
        (pl.col("total_hqla_usd")/ 1e9).round(2).alias("total_hqla_bn"),
    ]).sort(["entity_id","currency"])
)

print("\n=== LCR Results by Entity & Currency ===")
print(
    lcr_df.select([
        "entity_id","currency",
        (pl.col("total_hqla_usd")           / 1e9).round(2).alias("hqla_bn"),
        (pl.col("total_outflows_usd")        / 1e9).round(2).alias("outflows_bn"),
        (pl.col("total_inflows_capped_usd")  / 1e9).round(2).alias("inflows_cap_bn"),
        (pl.col("net_cash_outflows_usd")     / 1e9).round(2).alias("nco_bn"),
        "lcr_pct","lcr_compliant",
    ]).sort(["entity_id","currency"])
)

# ── Consolidated Group LCR ─────────────────────────────────
group = lcr_df.select([
    pl.col("total_hqla_usd").sum().alias("hqla"),
    pl.col("total_outflows_usd").sum().alias("outflows"),
    pl.col("total_inflows_capped_usd").sum().alias("inflows_capped"),
    pl.col("net_cash_outflows_usd").sum().alias("nco"),
]).with_columns(
    (pl.col("hqla") / pl.col("nco") * 100.0).round(1).alias("group_lcr_pct")
)
group_lcr_pct = group["group_lcr_pct"][0]
print(f"\n=== Consolidated Group LCR ===")
print(f"  HQLA:           ${group['hqla'][0]/1e9:.1f}B")
print(f"  Net outflows:   ${group['nco'][0]/1e9:.1f}B")
print(f"  Group LCR:      {group_lcr_pct}%  "
      f"({'COMPLIANT ✓' if group_lcr_pct >= 100 else 'NON-COMPLIANT ✗'})")

print("\n=== HQLA Composition by Level ===")
print(
    hqla_raw_lf.group_by("hqla_level")
    .agg([
        pl.col("hqla_usd_capped").sum().alias("usd"),
        pl.col("position_count").sum().alias("positions"),
    ])
    .with_columns((pl.col("usd") / 1e9).round(2).alias("bn"))
    .select(["hqla_level","bn","positions"])
    .sort("hqla_level")
    .collect()
)

t_calc = time.perf_counter()

# ── Write results to Snowflake ────────────────────────────
t_write_start = time.perf_counter()
execution_seconds = t_calc - t_total_start
ts = datetime.now().isoformat()

results_df = lcr_df.select([
    pl.lit(FRAMEWORK).alias("framework"),
    pl.col("entity_id"),
    pl.col("currency"),
    pl.col("total_hqla_usd"),
    pl.col("total_outflows_usd"),
    pl.col("total_inflows_capped_usd"),
    pl.col("net_cash_outflows_usd"),
    pl.col("lcr_ratio"),
    pl.col("lcr_pct"),
    pl.col("lcr_compliant"),
    pl.lit(execution_seconds).alias("execution_seconds"),
    pl.lit(ts).alias("execution_timestamp"),
    pl.lit(DATA_MODE).alias("data_mode"),
])

cur.execute(
    f"DELETE FROM {DATABASE}.RESULTS.LCR_FRAMEWORK_RESULTS "
    f"WHERE framework = '{FRAMEWORK}' AND data_mode = '{DATA_MODE}'"
)

# Write via pandas bridge (Polars → pandas → Snowflake write_pandas)
from snowflake.connector.pandas_tools import write_pandas
pandas_df = results_df.to_pandas()
pandas_df.columns = [c.upper() for c in pandas_df.columns]   # Snowflake expects UPPERCASE
pandas_df["EXECUTION_TIMESTAMP"] = pandas_df["EXECUTION_TIMESTAMP"].astype(str)
write_pandas(conn, pandas_df, "LCR_FRAMEWORK_RESULTS",
             database=DATABASE, schema="RESULTS",
             auto_create_table=False, overwrite=False)

t_end = time.perf_counter()
print(f"\n{'='*60}")
print(f" {FRAMEWORK} LCR COMPLETE ✓")
print(f"{'='*60}")
print(f" Connection:     {t_conn:.2f}s")
print(f" Data load:      {t_load:.2f}s")
print(f" Lazy execution: {t_eval:.2f}s")
print(f" Write results:  {t_end - t_write_start:.2f}s")
print(f" Total:          {t_end - t_total_start:.2f}s")
print(f" Rows written:   {len(results_df)}")

cur.close()
conn.close()
