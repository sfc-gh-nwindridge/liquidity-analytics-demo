#!/usr/bin/env python3
"""
LCR Calculation — PySpark (Snowpark Connect)
SPEC 4.1: Liquidity Coverage Ratio via PySpark on Snowflake
Framework: PySpark 3.5.6 via Snowpark Connect
Data source: LIQUIDITY_DEMO.GOLD tables (table mode)
Output: LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS
"""
import time, os
from datetime import datetime

DATA_MODE  = os.getenv("LCR_DATA_MODE", "TABLE")
FRAMEWORK  = "PYSPARK"
DATABASE   = "LIQUIDITY_DEMO"

t_total_start = time.perf_counter()
print(f"{'='*60}")
print(f" LCR Calculation — {FRAMEWORK}")
print(f" Data mode: {DATA_MODE}")
print(f" Started:   {datetime.now().strftime('%H:%M:%S')}")
print(f"{'='*60}")

# ── Spark Session ──────────────────────────────────────────
t0 = time.perf_counter()
from snowflake import snowpark_connect
spark = snowpark_connect.init_spark_session()
t_spark = time.perf_counter() - t0
print(f"\nSpark session ready in {t_spark:.2f}s  |  v{spark.version}")

# ── Load Data ──────────────────────────────────────────────
t0 = time.perf_counter()
from pyspark.sql.functions import col, sum as spark_sum, round as spark_round, coalesce, lit, least, when

hqla_raw_df = spark.sql(f"SELECT * FROM {DATABASE}.GOLD.HQLA_BY_LEVEL")
outflows_df = spark.sql(f"SELECT * FROM {DATABASE}.GOLD.OUTFLOWS_BY_CATEGORY")
inflows_df  = spark.sql(f"SELECT * FROM {DATABASE}.GOLD.INFLOWS_BY_CATEGORY")
nostro_df   = spark.sql(
    f"SELECT entity_id, currency, SUM(balance_usd) AS nostro_usd "
    f"FROM {DATABASE}.BRONZE.NOSTRO_BALANCES GROUP BY 1, 2"
)
t_load = time.perf_counter() - t0
print(f"Data loaded in {t_load:.2f}s  |  "
      f"HQLA:{hqla_raw_df.count()} "
      f"Outflows:{outflows_df.count()} "
      f"Inflows:{inflows_df.count()}")

# ── Step 1: HQLA by entity+currency ───────────────────────
hqla_by_entity = hqla_raw_df.groupBy("entity_id", "currency").agg(
    spark_sum("hqla_usd_capped").alias("hqla_securities_usd"),
    spark_sum(when(col("hqla_level") == "L1",  col("hqla_usd_capped")).otherwise(0)).alias("l1_hqla_usd"),
    spark_sum(when(col("hqla_level") == "L2A", col("hqla_usd_capped")).otherwise(0)).alias("l2a_hqla_usd"),
    spark_sum(when(col("hqla_level") == "L2B", col("hqla_usd_capped")).otherwise(0)).alias("l2b_hqla_usd"),
)
hqla_df = hqla_by_entity.join(nostro_df, ["entity_id", "currency"], "left") \
    .withColumn("nostro_usd",     coalesce(col("nostro_usd"), lit(0.0))) \
    .withColumn("total_hqla_usd", col("hqla_securities_usd") + col("nostro_usd"))

print("\n=== HQLA by Entity & Currency ===")
hqla_df.select(
    "entity_id", "currency",
    spark_round(col("nostro_usd")/1e9,    2).alias("nostro_bn"),
    spark_round(col("l1_hqla_usd")/1e9,   2).alias("l1_bn"),
    spark_round(col("l2a_hqla_usd")/1e9,  2).alias("l2a_bn"),
    spark_round(col("l2b_hqla_usd")/1e9,  2).alias("l2b_bn"),
    spark_round(col("total_hqla_usd")/1e9,2).alias("total_hqla_bn"),
).orderBy("entity_id","currency").show(20)

# ── Step 2: Total outflows ─────────────────────────────────
total_outflows = outflows_df.groupBy("entity_id", "currency").agg(
    spark_sum("outflow_30d_usd").alias("total_outflows_usd"),
    spark_sum(when(col("outflow_category").like("RETAIL%"),    col("outflow_30d_usd")).otherwise(0)).alias("retail_out"),
    spark_sum(when(col("outflow_category").like("WHOLESALE%"), col("outflow_30d_usd")).otherwise(0)).alias("wholesale_out"),
    spark_sum(when(col("outflow_category").like("REPO%"),      col("outflow_30d_usd")).otherwise(0)).alias("repo_out"),
    spark_sum(when(col("outflow_category") == "DERIVATIVE_OUTFLOWS", col("outflow_30d_usd")).otherwise(0)).alias("deriv_out"),
)

# ── Step 3: Total inflows (raw) ────────────────────────────
total_inflows_raw = inflows_df.groupBy("entity_id","currency").agg(
    spark_sum("inflow_30d_usd").alias("total_inflows_raw_usd"),
)

# ── Step 4: LCR = HQLA / (Outflows - min(Inflows, 75%×Outflows)) ──
lcr_df = hqla_df \
    .join(total_outflows, ["entity_id","currency"], "inner") \
    .join(total_inflows_raw, ["entity_id","currency"], "left") \
    .withColumn("total_inflows_raw_usd",   coalesce(col("total_inflows_raw_usd"), lit(0.0))) \
    .withColumn("inflow_cap_usd",          col("total_outflows_usd") * lit(0.75)) \
    .withColumn("total_inflows_capped_usd", least(col("total_inflows_raw_usd"), col("inflow_cap_usd"))) \
    .withColumn("net_cash_outflows_usd",   col("total_outflows_usd") - col("total_inflows_capped_usd")) \
    .withColumn("lcr_ratio",               col("total_hqla_usd") / col("net_cash_outflows_usd")) \
    .withColumn("lcr_pct",                spark_round(col("lcr_ratio") * 100.0, 1)) \
    .withColumn("lcr_compliant",          col("lcr_ratio") >= lit(1.0)) \
    .withColumn("framework",              lit(FRAMEWORK)) \
    .withColumn("data_mode",              lit(DATA_MODE))

print("\n=== LCR Results by Entity & Currency ===")
lcr_df.select(
    "entity_id","currency",
    spark_round(col("total_hqla_usd")/1e9,           2).alias("hqla_bn"),
    spark_round(col("total_outflows_usd")/1e9,        2).alias("outflows_bn"),
    spark_round(col("total_inflows_capped_usd")/1e9,  2).alias("inflows_cap_bn"),
    spark_round(col("net_cash_outflows_usd")/1e9,     2).alias("nco_bn"),
    col("lcr_pct"), col("lcr_compliant"),
).orderBy("entity_id","currency").show(20)

# ── Consolidated Group LCR ─────────────────────────────────
group_lcr = lcr_df.agg(
    spark_sum("total_hqla_usd").alias("hqla"),
    spark_sum("total_outflows_usd").alias("outflows"),
    spark_sum("total_inflows_capped_usd").alias("inflows_capped"),
    spark_sum("net_cash_outflows_usd").alias("nco"),
).withColumn("group_lcr_pct", spark_round(col("hqla") / col("nco") * 100.0, 1))

print("\n=== Consolidated Group LCR ===")
group_lcr.select(
    spark_round(col("hqla")/1e9,           2).alias("hqla_bn"),
    spark_round(col("outflows")/1e9,        2).alias("outflows_bn"),
    spark_round(col("inflows_capped")/1e9,  2).alias("inflows_cap_bn"),
    spark_round(col("nco")/1e9,             2).alias("nco_bn"),
    col("group_lcr_pct"),
).show()
group_result = group_lcr.collect()[0]
print(f"  Group LCR = {group_result['group_lcr_pct']}%  "
      f"({'COMPLIANT ✓' if group_result['group_lcr_pct'] >= 100 else 'NON-COMPLIANT ✗'})")

print("\n=== HQLA Composition by Level ===")
hqla_raw_df.groupBy("hqla_level").agg(
    spark_sum("hqla_usd_capped").alias("usd"),
    spark_sum("position_count").alias("positions"),
).withColumn("bn", spark_round(col("usd")/1e9,2)).select("hqla_level","bn","positions").orderBy("hqla_level").show()

t_calc = time.perf_counter()

# ── Write Results ──────────────────────────────────────────
execution_seconds = t_calc - t_total_start
ts = datetime.now().isoformat()

results_df = lcr_df.select(
    lit(FRAMEWORK).alias("framework"),
    col("entity_id"), col("currency"),
    col("total_hqla_usd"), col("total_outflows_usd"),
    col("total_inflows_capped_usd"), col("net_cash_outflows_usd"),
    col("lcr_ratio"), col("lcr_pct"), col("lcr_compliant"),
    lit(execution_seconds).alias("execution_seconds"),
    lit(ts).cast("timestamp").alias("execution_timestamp"),
    lit(DATA_MODE).alias("data_mode"),
)

spark.sql(f"DELETE FROM {DATABASE}.RESULTS.LCR_FRAMEWORK_RESULTS "
          f"WHERE framework = '{FRAMEWORK}' AND data_mode = '{DATA_MODE}'")
results_df.write.mode("append").saveAsTable(f"{DATABASE}.RESULTS.LCR_FRAMEWORK_RESULTS")

t_end = time.perf_counter()
print(f"\n{'='*60}")
print(f" {FRAMEWORK} LCR COMPLETE ✓")
print(f"{'='*60}")
print(f" Spark session start:  {t_spark:.2f}s")
print(f" Data load:            {t_load:.2f}s")
print(f" Calculation + output: {t_calc - t_total_start - t_spark - t_load:.2f}s")
print(f" Write to results:     {t_end - t_calc:.2f}s")
print(f" Total:                {t_end - t_total_start:.2f}s")
print(f" Rows written:         {results_df.count()}")
