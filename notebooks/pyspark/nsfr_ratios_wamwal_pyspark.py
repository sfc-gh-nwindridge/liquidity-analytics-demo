"""
SPEC 4.6-4.8: NSFR + Traditional Ratios + WAM/WAL — PySpark
Identical logic will be implemented in Scala, Polars, Modin, and Snowpark.
All results written to RESULTS schema tables for cross-framework comparison.
"""
import time, os
from datetime import datetime
from snowflake import snowpark_connect
from pyspark.sql.functions import (
    col, sum as spark_sum, round as spark_round,
    lit, when, coalesce
)

FRAMEWORK  = "PYSPARK"
DATA_MODE  = os.getenv("LCR_DATA_MODE", "TABLE")
DATABASE   = "LIQUIDITY_DEMO"

t_start = time.perf_counter()
print(f"{'='*60}")
print(f" NSFR + Ratios + WAM/WAL — {FRAMEWORK}")
print(f" Started: {datetime.now().strftime('%H:%M:%S')}")
print(f"{'='*60}")

spark = snowpark_connect.init_spark_session()
t_session = time.perf_counter()
print(f"Spark ready: {t_session - t_start:.1f}s")

# ── Read Gold tables ───────────────────────────────────────
nsfr_df    = spark.sql(f"SELECT * FROM {DATABASE}.GOLD.NSFR_COMPONENTS")
ratios_df  = spark.sql(f"SELECT * FROM {DATABASE}.GOLD.TRADITIONAL_RATIO_INPUTS")
wamwal_df  = spark.sql(f"SELECT * FROM {DATABASE}.GOLD.WAM_WAL_INPUTS")
t_load = time.perf_counter()
print(f"Data loaded: {t_load - t_session:.1f}s")

# ══════════════════════════════════════════════════════════
# SPEC 4.6: NSFR = ASF / RSF  (>= 100%)
# ══════════════════════════════════════════════════════════
asf_df = (nsfr_df.filter(col("side") == "ASF")
          .groupBy("entity_id","currency")
          .agg(spark_sum("stable_funding_usd").alias("total_asf_usd")))

rsf_df = (nsfr_df.filter(col("side") == "RSF")
          .groupBy("entity_id","currency")
          .agg(spark_sum("stable_funding_usd").alias("total_rsf_usd")))

nsfr_result = (
    asf_df.join(rsf_df, ["entity_id","currency"], "inner")
    .withColumn("nsfr_ratio",    col("total_asf_usd") / col("total_rsf_usd"))
    .withColumn("nsfr_pct",      spark_round(col("nsfr_ratio") * 100.0, 1))
    .withColumn("nsfr_compliant",col("nsfr_ratio") >= lit(1.0))
)

group_nsfr = nsfr_result.agg(
    spark_sum("total_asf_usd").alias("asf"),
    spark_sum("total_rsf_usd").alias("rsf")
).withColumn("nsfr_pct", spark_round(col("asf")/col("rsf")*100.0,1)).collect()[0]
print(f"\nNSFR:  ASF=${group_nsfr['asf']/1e9:.1f}B  RSF=${group_nsfr['rsf']/1e9:.1f}B  "
      f"NSFR={group_nsfr['nsfr_pct']}%  {'COMPLIANT ✓' if group_nsfr['nsfr_pct']>=100 else 'NON-COMPLIANT ✗'}")

# Write NSFR results
ts = datetime.now().isoformat()
exec_secs = time.perf_counter() - t_start
spark.sql(f"DELETE FROM {DATABASE}.RESULTS.NSFR_FRAMEWORK_RESULTS WHERE framework='{FRAMEWORK}'")
(nsfr_result.select(
    lit(FRAMEWORK).alias("framework"),
    col("entity_id"), col("currency"),
    col("total_asf_usd"), col("total_rsf_usd"),
    col("nsfr_ratio"), col("nsfr_pct"), col("nsfr_compliant"),
    lit(exec_secs).alias("execution_seconds"),
    lit(ts).cast("timestamp").alias("execution_timestamp"),
    lit(DATA_MODE).alias("data_mode")
).write.mode("append").saveAsTable(f"{DATABASE}.RESULTS.NSFR_FRAMEWORK_RESULTS"))

# ══════════════════════════════════════════════════════════
# SPEC 4.7: Traditional Ratios
# ══════════════════════════════════════════════════════════
ratios_result = (
    ratios_df.filter(col("current_liabilities_usd") > 0)
    .withColumn("current_ratio", col("current_assets_usd")     / col("current_liabilities_usd"))
    .withColumn("quick_ratio",   col("quick_assets_usd")        / col("current_liabilities_usd"))
    .withColumn("cash_ratio",    col("cash_and_equivalents_usd")/ col("current_liabilities_usd"))
    .withColumn("current_ratio", spark_round(col("current_ratio"), 3))
    .withColumn("quick_ratio",   spark_round(col("quick_ratio"),   3))
    .withColumn("cash_ratio",    spark_round(col("cash_ratio"),    3))
)

ratios_result.select(
    "entity_id","currency","current_ratio","quick_ratio","cash_ratio"
).orderBy("entity_id","currency").show(10)

spark.sql(f"DELETE FROM {DATABASE}.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS WHERE framework='{FRAMEWORK}'")
exec_secs = time.perf_counter() - t_start
(ratios_result.select(
    lit(FRAMEWORK).alias("framework"),
    col("entity_id"), col("currency"),
    col("current_ratio"), col("quick_ratio"), col("cash_ratio"),
    lit(exec_secs).alias("execution_seconds"),
    lit(ts).cast("timestamp").alias("execution_timestamp"),
    lit(DATA_MODE).alias("data_mode")
).write.mode("append").saveAsTable(f"{DATABASE}.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS"))

# ══════════════════════════════════════════════════════════
# SPEC 4.8: WAM / WAL
# ══════════════════════════════════════════════════════════
wamwal_result = (
    wamwal_df
    .groupBy("entity_id","currency","hqla_level")
    .agg(
        spark_sum("wam_numerator").alias("wam_num"),
        spark_sum("wal_numerator").alias("wal_num"),
        spark_sum("total_market_value_usd").alias("mv_usd"),
    )
    .withColumn("wam_years", spark_round(col("wam_num")/col("mv_usd")/lit(365.0),2))
    .withColumn("wal_years", spark_round(col("wal_num")/col("mv_usd")/lit(365.0),2))
)

wamwal_result.select(
    "entity_id","currency","hqla_level",
    spark_round(col("mv_usd")/1e9,2).alias("mv_bn"),
    col("wam_years"), col("wal_years")
).orderBy("entity_id","currency","hqla_level").show(15)

spark.sql(f"DELETE FROM {DATABASE}.RESULTS.WAM_WAL_FRAMEWORK_RESULTS WHERE framework='{FRAMEWORK}'")
exec_secs = time.perf_counter() - t_start
(wamwal_result.select(
    lit(FRAMEWORK).alias("framework"),
    col("entity_id"), col("currency"), col("hqla_level"),
    col("wam_years"), col("wal_years"),
    col("mv_usd").alias("total_market_value_usd"),
    lit(exec_secs).alias("execution_seconds"),
    lit(ts).cast("timestamp").alias("execution_timestamp"),
    lit(DATA_MODE).alias("data_mode")
).write.mode("append").saveAsTable(f"{DATABASE}.RESULTS.WAM_WAL_FRAMEWORK_RESULTS"))

t_end = time.perf_counter()
print(f"\n{'='*60}")
print(f" {FRAMEWORK} NSFR+Ratios+WAM/WAL COMPLETE ✓  ({t_end-t_start:.1f}s total)")
print(f"{'='*60}")
