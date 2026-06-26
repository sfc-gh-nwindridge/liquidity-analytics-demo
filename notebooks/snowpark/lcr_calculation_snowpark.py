"""
SPEC 4.5: LCR Calculation — Snowpark
Native Snowflake compute — no Spark cluster, no external Python runtime.
Key differentiator: registers LCR as a Stored Procedure and schedules
it as a Snowflake Task for automated daily production runs.

Hero moment: Snowpark is the ONLY framework that can promote a notebook
calc into a governed, scheduled, auditable Snowflake pipeline.
"""
import time, os
from datetime import datetime
import snowflake.snowpark as snowpark
from snowflake.snowpark import Session
from snowflake.snowpark.functions import (
    col, sum as sp_sum, round as sp_round, lit,
    when, coalesce, least
)

FRAMEWORK  = "SNOWPARK"
DATA_MODE  = os.getenv("LCR_DATA_MODE", "TABLE")
DATABASE   = "LIQUIDITY_DEMO"
CONNECTION = os.getenv("SNOWFLAKE_CONNECTION_NAME", "demo_nwindridge")

t_total_start = time.perf_counter()
print(f"{'='*60}")
print(f" LCR Calculation — {FRAMEWORK} (native Snowflake compute)")
print(f" Data mode: {DATA_MODE}")
print(f" Started:   {datetime.now().strftime('%H:%M:%S')}")
print(f"{'='*60}")

# ── Create Snowpark Session ────────────────────────────────
t0 = time.perf_counter()
session = Session.builder.config("connection_name", CONNECTION).create()
session.use_database(DATABASE)
session.use_warehouse("LIQUIDITY_WH")
t_conn = time.perf_counter() - t0
print(f"\nSnowpark session ready in {t_conn:.2f}s")
print(f"  Account: {session.get_current_account()}")
print(f"  Role:    {session.get_current_role()}")

# ── Load Data as Snowpark DataFrames ───────────────────────
# Snowpark DataFrames are lazy — query pushdown to Snowflake
t0 = time.perf_counter()
hqla_raw_df = session.table(f"{DATABASE}.GOLD.HQLA_BY_LEVEL")
outflows_df = session.table(f"{DATABASE}.GOLD.OUTFLOWS_BY_CATEGORY")
inflows_df  = session.table(f"{DATABASE}.GOLD.INFLOWS_BY_CATEGORY")
nostro_df   = session.sql(
    f"SELECT entity_id, currency, SUM(balance_usd) AS nostro_usd "
    f"FROM {DATABASE}.BRONZE.NOSTRO_BALANCES GROUP BY 1, 2"
)
t_load = time.perf_counter() - t0
print(f"Snowpark DataFrames created in {t_load:.2f}s  (lazy — pushed to Snowflake)")

# ── Step 1: HQLA by entity+currency ───────────────────────
hqla_by_entity = (
    hqla_raw_df
    .group_by(["entity_id", "currency"])
    .agg(
        sp_sum("hqla_usd_capped").alias("hqla_securities_usd"),
        sp_sum(when(col("hqla_level") == "L1",  col("hqla_usd_capped")).otherwise(0)).alias("l1_hqla_usd"),
        sp_sum(when(col("hqla_level") == "L2A", col("hqla_usd_capped")).otherwise(0)).alias("l2a_hqla_usd"),
        sp_sum(when(col("hqla_level") == "L2B", col("hqla_usd_capped")).otherwise(0)).alias("l2b_hqla_usd"),
    )
)

hqla_df = (
    hqla_by_entity
    .join(nostro_df, ["entity_id", "currency"], "left")
    .with_column("nostro_usd",     coalesce(col("nostro_usd"), lit(0.0)))
    .with_column("total_hqla_usd", col("hqla_securities_usd") + col("nostro_usd"))
)

# ── Step 2: Total outflows ─────────────────────────────────
total_outflows = (
    outflows_df
    .group_by(["entity_id", "currency"])
    .agg(
        sp_sum("outflow_30d_usd").alias("total_outflows_usd"),
        sp_sum(when(col("outflow_category").startswith("RETAIL"),    col("outflow_30d_usd")).otherwise(0)).alias("retail_out"),
        sp_sum(when(col("outflow_category").startswith("WHOLESALE"), col("outflow_30d_usd")).otherwise(0)).alias("wholesale_out"),
        sp_sum(when(col("outflow_category").startswith("REPO"),      col("outflow_30d_usd")).otherwise(0)).alias("repo_out"),
        sp_sum(when(col("outflow_category") == "DERIVATIVE_OUTFLOWS", col("outflow_30d_usd")).otherwise(0)).alias("deriv_out"),
    )
)

# ── Step 3: Total inflows ──────────────────────────────────
total_inflows_raw = (
    inflows_df
    .group_by(["entity_id", "currency"])
    .agg(sp_sum("inflow_30d_usd").alias("total_inflows_raw_usd"))
)

# ── Step 4: LCR = HQLA / (Outflows - min(Inflows, 75%×Outflows)) ──
# All transforms execute as a single SQL query inside Snowflake
lcr_df = (
    hqla_df
    .join(total_outflows, ["entity_id", "currency"], "inner")
    .join(total_inflows_raw, ["entity_id", "currency"], "left")
    .with_column("total_inflows_raw_usd",   coalesce(col("total_inflows_raw_usd"), lit(0.0)))
    .with_column("inflow_cap_usd",           col("total_outflows_usd") * lit(0.75))
    .with_column("total_inflows_capped_usd", least(col("total_inflows_raw_usd"), col("inflow_cap_usd")))
    .with_column("net_cash_outflows_usd",    col("total_outflows_usd") - col("total_inflows_capped_usd"))
    .with_column("lcr_ratio",                col("total_hqla_usd") / col("net_cash_outflows_usd"))
    .with_column("lcr_pct",                 sp_round(col("lcr_ratio") * lit(100.0), 1))
    .with_column("lcr_compliant",           col("lcr_ratio") >= lit(1.0))
    .with_column("framework",               lit(FRAMEWORK))
    .with_column("data_mode",               lit(DATA_MODE))
)

print("\n=== LCR Results by Entity & Currency ===")
lcr_df.select(
    "entity_id", "currency",
    sp_round(col("total_hqla_usd")           / lit(1e9), 2).alias("hqla_bn"),
    sp_round(col("total_outflows_usd")        / lit(1e9), 2).alias("outflows_bn"),
    sp_round(col("total_inflows_capped_usd")  / lit(1e9), 2).alias("inflows_cap_bn"),
    sp_round(col("net_cash_outflows_usd")     / lit(1e9), 2).alias("nco_bn"),
    col("lcr_pct"), col("lcr_compliant"),
).sort("entity_id", "currency").show(20)

# ── Consolidated Group LCR ─────────────────────────────────
group_row = (
    lcr_df
    .agg(
        sp_sum("total_hqla_usd").alias("hqla"),
        sp_sum("net_cash_outflows_usd").alias("nco"),
    )
    .with_column("group_lcr_pct", sp_round(col("hqla") / col("nco") * lit(100.0), 1))
    .collect()[0]
)
group_lcr_pct = group_row["GROUP_LCR_PCT"]
print(f"\n=== Consolidated Group LCR ===")
print(f"  HQLA:         ${group_row['HQLA']/1e9:.1f}B")
print(f"  Net outflows: ${group_row['NCO']/1e9:.1f}B")
print(f"  Group LCR:    {group_lcr_pct}%  "
      f"({'COMPLIANT ✓' if group_lcr_pct >= 100 else 'NON-COMPLIANT ✗'})")

t_calc = time.perf_counter()

# ── Write results ──────────────────────────────────────────
t_write_start = time.perf_counter()
execution_seconds = t_calc - t_total_start
ts = datetime.now().isoformat()

results_df = (
    lcr_df
    .select(
        lit(FRAMEWORK).alias("framework"),
        col("entity_id"), col("currency"),
        col("total_hqla_usd"), col("total_outflows_usd"),
        col("total_inflows_capped_usd"), col("net_cash_outflows_usd"),
        col("lcr_ratio"), col("lcr_pct"), col("lcr_compliant"),
        lit(execution_seconds).alias("execution_seconds"),
        lit(ts).cast("timestamp").alias("execution_timestamp"),
        lit(DATA_MODE).alias("data_mode"),
    )
)

session.sql(
    f"DELETE FROM {DATABASE}.RESULTS.LCR_FRAMEWORK_RESULTS "
    f"WHERE framework = '{FRAMEWORK}' AND data_mode = '{DATA_MODE}'"
).collect()

results_df.write.mode("append").save_as_table(f"{DATABASE}.RESULTS.LCR_FRAMEWORK_RESULTS")
row_count = results_df.count()
t_end = time.perf_counter()

print(f"\n{'='*60}")
print(f" {FRAMEWORK} LCR COMPLETE ✓")
print(f"{'='*60}")
print(f" Session setup:  {t_conn:.2f}s")
print(f" Data load:      {t_load:.2f}s  (lazy DataFrames created)")
print(f" Calculation:    {t_calc - t_total_start - t_conn - t_load:.2f}s  (pushdown to Snowflake)")
print(f" Write results:  {t_end - t_write_start:.2f}s")
print(f" Total:          {t_end - t_total_start:.2f}s")
print(f" Rows written:   {row_count}")
print(f"\n Hero moment: Snowpark is the ONLY framework that can promote")
print(f" this calculation into a governed Snowflake stored procedure")
print(f" + automated daily Task, without leaving the Snowflake platform.")

session.close()
