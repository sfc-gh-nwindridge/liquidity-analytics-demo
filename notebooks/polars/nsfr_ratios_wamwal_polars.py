"""SPEC 4.6-4.8: NSFR + Traditional Ratios + WAM/WAL — Polars"""
import time, os
from datetime import datetime
import polars as pl
import snowflake.connector
from snowflake.connector.pandas_tools import write_pandas

FRAMEWORK  = "POLARS"
DATA_MODE  = os.getenv("LCR_DATA_MODE", "TABLE")
DATABASE   = "LIQUIDITY_DEMO"

t_start = time.perf_counter()
print(f"{'='*60}\n NSFR + Ratios + WAM/WAL — {FRAMEWORK}\n{'='*60}")

conn = snowflake.connector.connect(connection_name=os.getenv("SNOWFLAKE_CONNECTION_NAME","demo_nwindridge"))
cur  = conn.cursor()
cur.execute(f"USE DATABASE {DATABASE}"); cur.execute("USE WAREHOUSE LIQUIDITY_WH")

def read_sf(sql):
    cur.execute(sql)
    a = cur.fetch_arrow_all()
    df = pl.from_arrow(a)
    return df.rename({c: c.lower() for c in df.columns}).lazy()

def write_sf(df: pl.DataFrame, table: str):
    pdf = df.to_pandas()
    pdf.columns = [c.upper() for c in pdf.columns]
    if "EXECUTION_TIMESTAMP" in pdf.columns:
        pdf["EXECUTION_TIMESTAMP"] = pdf["EXECUTION_TIMESTAMP"].astype(str)
    write_pandas(conn, pdf, table, database=DATABASE, schema="RESULTS",
                 auto_create_table=False, overwrite=False)

nsfr_lf   = read_sf(f"SELECT * FROM {DATABASE}.GOLD.NSFR_COMPONENTS")
ratios_lf = read_sf(f"SELECT * FROM {DATABASE}.GOLD.TRADITIONAL_RATIO_INPUTS")
wam_lf    = read_sf(f"SELECT * FROM {DATABASE}.GOLD.WAM_WAL_INPUTS")
ts = datetime.now().isoformat()

# ── NSFR ──────────────────────────────────────────────────
asf_lf = nsfr_lf.filter(pl.col("side")=="ASF").group_by(["entity_id","currency"]).agg(pl.col("stable_funding_usd").sum().alias("total_asf_usd"))
rsf_lf = nsfr_lf.filter(pl.col("side")=="RSF").group_by(["entity_id","currency"]).agg(pl.col("stable_funding_usd").sum().alias("total_rsf_usd"))
nsfr_result = (asf_lf.join(rsf_lf,on=["entity_id","currency"],how="inner")
    .with_columns((pl.col("total_asf_usd")/pl.col("total_rsf_usd")).alias("nsfr_ratio"))
    .with_columns([(pl.col("nsfr_ratio")*100.0).round(1).alias("nsfr_pct"),(pl.col("nsfr_ratio")>=1.0).alias("nsfr_compliant")])
).collect()
g = nsfr_result.select([pl.col("total_asf_usd").sum(),pl.col("total_rsf_usd").sum()])
gn_pct = round(float(g["total_asf_usd"][0])/float(g["total_rsf_usd"][0])*100,1)
print(f"NSFR: {gn_pct}%  {'COMPLIANT ✓' if gn_pct>=100 else 'FAIL'}")
exec_secs = time.perf_counter()-t_start
cur.execute(f"DELETE FROM {DATABASE}.RESULTS.NSFR_FRAMEWORK_RESULTS WHERE framework='{FRAMEWORK}'")
write_sf(nsfr_result.with_columns([pl.lit(FRAMEWORK).alias("framework"),pl.lit(exec_secs).alias("execution_seconds"),pl.lit(ts).alias("execution_timestamp"),pl.lit(DATA_MODE).alias("data_mode")]).select(["framework","entity_id","currency","total_asf_usd","total_rsf_usd","nsfr_ratio","nsfr_pct","nsfr_compliant","execution_seconds","execution_timestamp","data_mode"]), "NSFR_FRAMEWORK_RESULTS")

# ── Traditional Ratios ─────────────────────────────────────
ratios_result = (ratios_lf
    .filter(pl.col("current_liabilities_usd") > 0)
    .with_columns([(pl.col("current_assets_usd")/pl.col("current_liabilities_usd")).round(3).alias("current_ratio"),(pl.col("quick_assets_usd")/pl.col("current_liabilities_usd")).round(3).alias("quick_ratio"),(pl.col("cash_and_equivalents_usd")/pl.col("current_liabilities_usd")).round(3).alias("cash_ratio")])
).collect()
print(ratios_result.select(["entity_id","currency","current_ratio","quick_ratio","cash_ratio"]))
exec_secs = time.perf_counter()-t_start
cur.execute(f"DELETE FROM {DATABASE}.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS WHERE framework='{FRAMEWORK}'")
write_sf(ratios_result.with_columns([pl.lit(FRAMEWORK).alias("framework"),pl.lit(exec_secs).alias("execution_seconds"),pl.lit(ts).alias("execution_timestamp"),pl.lit(DATA_MODE).alias("data_mode")]).select(["framework","entity_id","currency","current_ratio","quick_ratio","cash_ratio","execution_seconds","execution_timestamp","data_mode"]), "TRADITIONAL_RATIOS_FRAMEWORK_RESULTS")

# ── WAM / WAL ──────────────────────────────────────────────
wam_result = (wam_lf.group_by(["entity_id","currency","hqla_level"])
    .agg([pl.col("wam_numerator").sum(),pl.col("wal_numerator").sum(),pl.col("total_market_value_usd").sum()])
    .with_columns([(pl.col("wam_numerator")/pl.col("total_market_value_usd")/365.0).round(2).alias("wam_years"),(pl.col("wal_numerator")/pl.col("total_market_value_usd")/365.0).round(2).alias("wal_years")])
).collect()
print(wam_result.select(["entity_id","currency","hqla_level","wam_years","wal_years"]).sort(["entity_id","currency","hqla_level"]))
exec_secs = time.perf_counter()-t_start
cur.execute(f"DELETE FROM {DATABASE}.RESULTS.WAM_WAL_FRAMEWORK_RESULTS WHERE framework='{FRAMEWORK}'")
write_sf(wam_result.with_columns([pl.lit(FRAMEWORK).alias("framework"),pl.lit(exec_secs).alias("execution_seconds"),pl.lit(ts).alias("execution_timestamp"),pl.lit(DATA_MODE).alias("data_mode")]).select(["framework","entity_id","currency","hqla_level","wam_years","wal_years","total_market_value_usd","execution_seconds","execution_timestamp","data_mode"]), "WAM_WAL_FRAMEWORK_RESULTS")

print(f"\n{FRAMEWORK} NSFR+Ratios+WAM/WAL COMPLETE ✓  ({time.perf_counter()-t_start:.1f}s total)")
cur.close(); conn.close()
