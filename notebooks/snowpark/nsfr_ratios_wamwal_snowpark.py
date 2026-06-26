"""SPEC 4.6-4.8: NSFR + Traditional Ratios + WAM/WAL — Snowpark"""
import time, os
from datetime import datetime
from snowflake.snowpark import Session
from snowflake.snowpark.functions import col, sum as sp_sum, round as sp_round, lit, when

FRAMEWORK  = "SNOWPARK"
DATA_MODE  = os.getenv("LCR_DATA_MODE", "TABLE")
DATABASE   = "LIQUIDITY_DEMO"

t_start = time.perf_counter()
print(f"{'='*60}\n NSFR + Ratios + WAM/WAL — {FRAMEWORK}\n{'='*60}")

session = Session.builder.config("connection_name", os.getenv("SNOWFLAKE_CONNECTION_NAME","demo_nwindridge")).create()
session.use_database(DATABASE); session.use_warehouse("LIQUIDITY_WH")
ts = datetime.now().isoformat()

nsfr_df   = session.table(f"{DATABASE}.GOLD.NSFR_COMPONENTS")
ratios_df = session.table(f"{DATABASE}.GOLD.TRADITIONAL_RATIO_INPUTS")
wam_df    = session.table(f"{DATABASE}.GOLD.WAM_WAL_INPUTS")

# ── NSFR ──────────────────────────────────────────────────
asf = nsfr_df.filter(col("side")=="ASF").group_by("entity_id","currency").agg(sp_sum("stable_funding_usd").alias("total_asf_usd"))
rsf = nsfr_df.filter(col("side")=="RSF").group_by("entity_id","currency").agg(sp_sum("stable_funding_usd").alias("total_rsf_usd"))
nsfr_result = (asf.join(rsf,["entity_id","currency"],"inner")
    .with_column("nsfr_ratio",    col("total_asf_usd")/col("total_rsf_usd"))
    .with_column("nsfr_pct",      sp_round(col("nsfr_ratio")*100.0,1))
    .with_column("nsfr_compliant",col("nsfr_ratio")>=lit(1.0)))
g = nsfr_result.agg(sp_sum("total_asf_usd").alias("a"),sp_sum("total_rsf_usd").alias("r")).with_column("p",sp_round(col("a")/col("r")*100.0,1)).collect()[0]
print(f"NSFR: {g['P']}%  {'COMPLIANT ✓' if g['P']>=100 else 'FAIL'}")
exec_secs = time.perf_counter()-t_start
session.sql(f"DELETE FROM {DATABASE}.RESULTS.NSFR_FRAMEWORK_RESULTS WHERE framework='{FRAMEWORK}'").collect()
nsfr_result.select(lit(FRAMEWORK).alias("framework"),col("entity_id"),col("currency"),col("total_asf_usd"),col("total_rsf_usd"),col("nsfr_ratio"),col("nsfr_pct"),col("nsfr_compliant"),lit(exec_secs).alias("execution_seconds"),lit(ts).cast("timestamp").alias("execution_timestamp"),lit(DATA_MODE).alias("data_mode")).write.mode("append").save_as_table(f"{DATABASE}.RESULTS.NSFR_FRAMEWORK_RESULTS")

# ── Traditional Ratios ─────────────────────────────────────
ratios_result = (ratios_df
    .filter(col("current_liabilities_usd") > lit(0))
    .with_column("current_ratio",sp_round(col("current_assets_usd")/col("current_liabilities_usd"),3))
    .with_column("quick_ratio",  sp_round(col("quick_assets_usd")/col("current_liabilities_usd"),3))
    .with_column("cash_ratio",   sp_round(col("cash_and_equivalents_usd")/col("current_liabilities_usd"),3)))
ratios_result.select("entity_id","currency","current_ratio","quick_ratio","cash_ratio").show(10)
exec_secs = time.perf_counter()-t_start
session.sql(f"DELETE FROM {DATABASE}.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS WHERE framework='{FRAMEWORK}'").collect()
ratios_result.select(lit(FRAMEWORK).alias("framework"),col("entity_id"),col("currency"),col("current_ratio"),col("quick_ratio"),col("cash_ratio"),lit(exec_secs).alias("execution_seconds"),lit(ts).cast("timestamp").alias("execution_timestamp"),lit(DATA_MODE).alias("data_mode")).write.mode("append").save_as_table(f"{DATABASE}.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS")

# ── WAM / WAL ──────────────────────────────────────────────
wam_result = (wam_df.group_by("entity_id","currency","hqla_level")
    .agg(sp_sum("wam_numerator").alias("wn"),sp_sum("wal_numerator").alias("ln"),sp_sum("total_market_value_usd").alias("mv"))
    .with_column("wam_years",sp_round(col("wn")/col("mv")/lit(365.0),2))
    .with_column("wal_years",sp_round(col("ln")/col("mv")/lit(365.0),2)))
wam_result.select("entity_id","currency","hqla_level","wam_years","wal_years").show(12)
exec_secs = time.perf_counter()-t_start
session.sql(f"DELETE FROM {DATABASE}.RESULTS.WAM_WAL_FRAMEWORK_RESULTS WHERE framework='{FRAMEWORK}'").collect()
wam_result.select(lit(FRAMEWORK).alias("framework"),col("entity_id"),col("currency"),col("hqla_level"),col("wam_years"),col("wal_years"),col("mv").alias("total_market_value_usd"),lit(exec_secs).alias("execution_seconds"),lit(ts).cast("timestamp").alias("execution_timestamp"),lit(DATA_MODE).alias("data_mode")).write.mode("append").save_as_table(f"{DATABASE}.RESULTS.WAM_WAL_FRAMEWORK_RESULTS")

print(f"\n{FRAMEWORK} NSFR+Ratios+WAM/WAL COMPLETE ✓  ({time.perf_counter()-t_start:.1f}s total)")
session.close()
