"""SPEC 4.6-4.8: NSFR + Traditional Ratios + WAM/WAL — Modin"""
import time, os
from datetime import datetime
import modin.pandas as pd
import pandas as _pd
import snowflake.connector
from snowflake.connector.pandas_tools import write_pandas

FRAMEWORK  = "MODIN"
DATA_MODE  = os.getenv("LCR_DATA_MODE", "TABLE")
DATABASE   = "LIQUIDITY_DEMO"

t_start = time.perf_counter()
print(f"{'='*60}\n NSFR + Ratios + WAM/WAL — {FRAMEWORK}\n{'='*60}")

conn = snowflake.connector.connect(connection_name=os.getenv("SNOWFLAKE_CONNECTION_NAME","demo_nwindridge"))
cur  = conn.cursor()
cur.execute(f"USE DATABASE {DATABASE}"); cur.execute("USE WAREHOUSE LIQUIDITY_WH")

def read_sf(sql):
    cur.execute(sql)
    return pd.DataFrame(cur.fetchall(), columns=[d[0].lower() for d in cur.description])

def write_sf(df, table):
    pdf = df._to_pandas() if hasattr(df,"_to_pandas") else df.to_pandas()
    pdf.columns = [c.upper() for c in pdf.columns]
    if "EXECUTION_TIMESTAMP" in pdf.columns:
        pdf["EXECUTION_TIMESTAMP"] = pdf["EXECUTION_TIMESTAMP"].astype(str)
    write_pandas(conn, pdf, table, database=DATABASE, schema="RESULTS", auto_create_table=False, overwrite=False)

nsfr_df   = read_sf(f"SELECT * FROM {DATABASE}.GOLD.NSFR_COMPONENTS")
ratios_df = read_sf(f"SELECT * FROM {DATABASE}.GOLD.TRADITIONAL_RATIO_INPUTS")
wam_df    = read_sf(f"SELECT * FROM {DATABASE}.GOLD.WAM_WAL_INPUTS")
ts = datetime.now().isoformat()

# ── NSFR ──────────────────────────────────────────────────
asf = nsfr_df[nsfr_df["side"]=="ASF"].groupby(["entity_id","currency"],as_index=False).agg(total_asf_usd=("stable_funding_usd","sum"))
rsf = nsfr_df[nsfr_df["side"]=="RSF"].groupby(["entity_id","currency"],as_index=False).agg(total_rsf_usd=("stable_funding_usd","sum"))
nsfr_result = asf.merge(rsf,on=["entity_id","currency"]).assign(
    nsfr_ratio=lambda d: d["total_asf_usd"]/d["total_rsf_usd"],
    nsfr_pct  =lambda d: (d["total_asf_usd"]/d["total_rsf_usd"]*100).round(1),
    nsfr_compliant=lambda d: d["total_asf_usd"]/d["total_rsf_usd"]>=1.0
)
gn_pct = round(float(nsfr_result["total_asf_usd"].sum())/float(nsfr_result["total_rsf_usd"].sum())*100,1)
print(f"NSFR: {gn_pct}%  {'COMPLIANT ✓' if gn_pct>=100 else 'FAIL'}")
exec_secs = time.perf_counter()-t_start
cur.execute(f"DELETE FROM {DATABASE}.RESULTS.NSFR_FRAMEWORK_RESULTS WHERE framework='{FRAMEWORK}'")
nsfr_result["framework"]=FRAMEWORK; nsfr_result["execution_seconds"]=exec_secs; nsfr_result["execution_timestamp"]=ts; nsfr_result["data_mode"]=DATA_MODE
write_sf(nsfr_result[["framework","entity_id","currency","total_asf_usd","total_rsf_usd","nsfr_ratio","nsfr_pct","nsfr_compliant","execution_seconds","execution_timestamp","data_mode"]], "NSFR_FRAMEWORK_RESULTS")

# ── Traditional Ratios ─────────────────────────────────────
ratios_result = ratios_df[ratios_df["current_liabilities_usd"] > 0].assign(
    current_ratio=(ratios_df["current_assets_usd"]/ratios_df["current_liabilities_usd"]).round(3),
    quick_ratio  =(ratios_df["quick_assets_usd"]  /ratios_df["current_liabilities_usd"]).round(3),
    cash_ratio   =(ratios_df["cash_and_equivalents_usd"]/ratios_df["current_liabilities_usd"]).round(3)
)
print(ratios_result[["entity_id","currency","current_ratio","quick_ratio","cash_ratio"]].sort_values(["entity_id","currency"]).to_string(index=False))
exec_secs = time.perf_counter()-t_start
cur.execute(f"DELETE FROM {DATABASE}.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS WHERE framework='{FRAMEWORK}'")
ratios_result["framework"]=FRAMEWORK; ratios_result["execution_seconds"]=exec_secs; ratios_result["execution_timestamp"]=ts; ratios_result["data_mode"]=DATA_MODE
write_sf(ratios_result[["framework","entity_id","currency","current_ratio","quick_ratio","cash_ratio","execution_seconds","execution_timestamp","data_mode"]], "TRADITIONAL_RATIOS_FRAMEWORK_RESULTS")

# ── WAM / WAL ──────────────────────────────────────────────
wam_result = (wam_df.groupby(["entity_id","currency","hqla_level"],as_index=False)
    .agg(wam_numerator=("wam_numerator","sum"),wal_numerator=("wal_numerator","sum"),mv=("total_market_value_usd","sum"))
    .assign(wam_years=lambda d:(d["wam_numerator"]/d["mv"]/365.0).round(2),
            wal_years=lambda d:(d["wal_numerator"]/d["mv"]/365.0).round(2))
    .rename(columns={"mv":"total_market_value_usd"})
)
print(wam_result[["entity_id","currency","hqla_level","wam_years","wal_years"]].sort_values(["entity_id","currency"]).to_string(index=False))
exec_secs = time.perf_counter()-t_start
cur.execute(f"DELETE FROM {DATABASE}.RESULTS.WAM_WAL_FRAMEWORK_RESULTS WHERE framework='{FRAMEWORK}'")
wam_result["framework"]=FRAMEWORK; wam_result["execution_seconds"]=exec_secs; wam_result["execution_timestamp"]=ts; wam_result["data_mode"]=DATA_MODE
write_sf(wam_result[["framework","entity_id","currency","hqla_level","wam_years","wal_years","total_market_value_usd","execution_seconds","execution_timestamp","data_mode"]], "WAM_WAL_FRAMEWORK_RESULTS")

print(f"\n{FRAMEWORK} NSFR+Ratios+WAM/WAL COMPLETE ✓  ({time.perf_counter()-t_start:.1f}s total)")
cur.close(); conn.close()
