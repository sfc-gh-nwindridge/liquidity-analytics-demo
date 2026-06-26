"""
SPEC 4.4: LCR Calculation — Modin Pandas
Demo story: change ONE import line from pandas to Modin —
            existing pandas code runs unchanged with Ray parallelism.

  BEFORE:  import pandas as pd
  AFTER:   import modin.pandas as pd   ← only change

Identical logic to PySpark, Scala Spark, and Polars.
"""
import time, os
from datetime import datetime

FRAMEWORK  = "MODIN"
DATA_MODE  = os.getenv("LCR_DATA_MODE", "TABLE")
DATABASE   = "LIQUIDITY_DEMO"
CONNECTION = os.getenv("SNOWFLAKE_CONNECTION_NAME", "demo_nwindridge")

t_total_start = time.perf_counter()
print(f"{'='*60}")
print(f" LCR Calculation — {FRAMEWORK} (drop-in pandas replacement)")
print(f" Data mode: {DATA_MODE}")
print(f" Started:   {datetime.now().strftime('%H:%M:%S')}")
print(f"{'='*60}")

# ── THE ONE-LINE CHANGE ────────────────────────────────────
# A quant with existing pandas LCR code only changes this line:
import modin.pandas as pd          # ← was: import pandas as pd
import pandas as _pd               # pure pandas for Snowflake write

import ray
import snowflake.connector
from snowflake.connector.pandas_tools import write_pandas

print(f"\nModin version: {pd.__version__}")
print(f"Ray version:   {ray.__version__}")

# ── Connect to Snowflake ───────────────────────────────────
t0 = time.perf_counter()
conn = snowflake.connector.connect(connection_name=CONNECTION)
cur  = conn.cursor()
cur.execute(f"USE DATABASE {DATABASE}")
cur.execute("USE WAREHOUSE LIQUIDITY_WH")
t_conn = time.perf_counter() - t0
print(f"Connected to Snowflake in {t_conn:.2f}s")

# ── Helper: read SQL → Modin DataFrame ────────────────────
def read_table(sql: str) -> pd.DataFrame:
    cur.execute(sql)
    return pd.DataFrame(cur.fetchall(), columns=[d[0].lower() for d in cur.description])

# ── Load Data ──────────────────────────────────────────────
t0 = time.perf_counter()
hqla_raw_df = read_table(f"SELECT * FROM {DATABASE}.GOLD.HQLA_BY_LEVEL")
outflows_df = read_table(f"SELECT * FROM {DATABASE}.GOLD.OUTFLOWS_BY_CATEGORY")
inflows_df  = read_table(f"SELECT * FROM {DATABASE}.GOLD.INFLOWS_BY_CATEGORY")
nostro_df   = read_table(
    f"SELECT entity_id, currency, SUM(balance_usd) AS nostro_usd "
    f"FROM {DATABASE}.BRONZE.NOSTRO_BALANCES GROUP BY 1, 2"
)
t_load = time.perf_counter() - t0
print(f"Data loaded in {t_load:.2f}s  |  "
      f"HQLA:{len(hqla_raw_df)}  Outflows:{len(outflows_df)}  Inflows:{len(inflows_df)}")

# ── Step 1: HQLA by entity+currency ───────────────────────
# Standard pandas groupby — unchanged from any existing quant code
hqla_by_entity = (
    hqla_raw_df
    .assign(
        l1_hqla_usd  = hqla_raw_df["hqla_usd_capped"].where(hqla_raw_df["hqla_level"] == "L1",  0),
        l2a_hqla_usd = hqla_raw_df["hqla_usd_capped"].where(hqla_raw_df["hqla_level"] == "L2A", 0),
        l2b_hqla_usd = hqla_raw_df["hqla_usd_capped"].where(hqla_raw_df["hqla_level"] == "L2B", 0),
    )
    .groupby(["entity_id", "currency"], as_index=False)
    .agg(
        hqla_securities_usd = ("hqla_usd_capped", "sum"),
        l1_hqla_usd         = ("l1_hqla_usd",     "sum"),
        l2a_hqla_usd        = ("l2a_hqla_usd",    "sum"),
        l2b_hqla_usd        = ("l2b_hqla_usd",    "sum"),
    )
)

hqla_df = (
    hqla_by_entity
    .merge(nostro_df, on=["entity_id", "currency"], how="left")
    .assign(nostro_usd = lambda d: d["nostro_usd"].fillna(0))
    .assign(total_hqla_usd = lambda d: d["hqla_securities_usd"] + d["nostro_usd"])
)

# ── Step 2: Total outflows ─────────────────────────────────
total_outflows = (
    outflows_df
    .assign(
        retail_out    = outflows_df["outflow_30d_usd"].where(outflows_df["outflow_category"].str.startswith("RETAIL"),    0),
        wholesale_out = outflows_df["outflow_30d_usd"].where(outflows_df["outflow_category"].str.startswith("WHOLESALE"), 0),
        repo_out      = outflows_df["outflow_30d_usd"].where(outflows_df["outflow_category"].str.startswith("REPO"),      0),
        deriv_out     = outflows_df["outflow_30d_usd"].where(outflows_df["outflow_category"] == "DERIVATIVE_OUTFLOWS",    0),
    )
    .groupby(["entity_id", "currency"], as_index=False)
    .agg(
        total_outflows_usd = ("outflow_30d_usd", "sum"),
        retail_out         = ("retail_out",       "sum"),
        wholesale_out      = ("wholesale_out",    "sum"),
        repo_out           = ("repo_out",         "sum"),
        deriv_out          = ("deriv_out",        "sum"),
    )
)

# ── Step 3: Total inflows ──────────────────────────────────
total_inflows_raw = (
    inflows_df
    .groupby(["entity_id", "currency"], as_index=False)
    .agg(total_inflows_raw_usd=("inflow_30d_usd", "sum"))
)

# ── Step 4: LCR = HQLA / (Outflows - min(Inflows, 75%×Outflows)) ──
lcr_df = (
    hqla_df
    .merge(total_outflows, on=["entity_id", "currency"], how="inner")
    .merge(total_inflows_raw, on=["entity_id", "currency"], how="left")
    .assign(total_inflows_raw_usd    = lambda d: d["total_inflows_raw_usd"].fillna(0))
    .assign(inflow_cap_usd           = lambda d: d["total_outflows_usd"] * 0.75)
    .assign(total_inflows_capped_usd = lambda d: d[["total_inflows_raw_usd","inflow_cap_usd"]].min(axis=1))
    .assign(net_cash_outflows_usd    = lambda d: d["total_outflows_usd"] - d["total_inflows_capped_usd"])
    .assign(lcr_ratio                = lambda d: d["total_hqla_usd"] / d["net_cash_outflows_usd"])
    .assign(lcr_pct                  = lambda d: (d["lcr_ratio"] * 100).round(1))
    .assign(lcr_compliant            = lambda d: d["lcr_ratio"] >= 1.0)
    .assign(framework                = FRAMEWORK)
    .assign(data_mode                = DATA_MODE)
)

# ── Results ────────────────────────────────────────────────
print("\n=== LCR Results by Entity & Currency ===")
print(
    lcr_df[["entity_id","currency","total_hqla_usd","total_outflows_usd",
            "total_inflows_capped_usd","net_cash_outflows_usd","lcr_pct","lcr_compliant"]]
    .assign(
        hqla_bn        = lambda d: (d["total_hqla_usd"]          / 1e9).round(2),
        outflows_bn    = lambda d: (d["total_outflows_usd"]       / 1e9).round(2),
        inflows_cap_bn = lambda d: (d["total_inflows_capped_usd"] / 1e9).round(2),
        nco_bn         = lambda d: (d["net_cash_outflows_usd"]    / 1e9).round(2),
    )
    [["entity_id","currency","hqla_bn","outflows_bn","inflows_cap_bn","nco_bn","lcr_pct","lcr_compliant"]]
    .sort_values(["entity_id","currency"])
    .to_string(index=False)
)

group_hqla    = float(lcr_df["total_hqla_usd"].sum())
group_nco     = float(lcr_df["net_cash_outflows_usd"].sum())
group_lcr_pct = round(group_hqla / group_nco * 100, 1)
print(f"\n=== Consolidated Group LCR ===")
print(f"  HQLA:         ${group_hqla/1e9:.1f}B")
print(f"  Net outflows: ${group_nco/1e9:.1f}B")
print(f"  Group LCR:    {group_lcr_pct}%  "
      f"({'COMPLIANT ✓' if group_lcr_pct >= 100 else 'NON-COMPLIANT ✗'})")

t_calc = time.perf_counter()

# ── Write results ──────────────────────────────────────────
t_write_start = time.perf_counter()
execution_seconds = t_calc - t_total_start
ts = datetime.now().isoformat()

results_cols = ["entity_id","currency","total_hqla_usd","total_outflows_usd",
                "total_inflows_capped_usd","net_cash_outflows_usd",
                "lcr_ratio","lcr_pct","lcr_compliant"]
results_df = lcr_df[results_cols].copy()
results_df["framework"]           = FRAMEWORK
results_df["execution_seconds"]   = execution_seconds
results_df["execution_timestamp"] = ts
results_df["data_mode"]           = DATA_MODE

cur.execute(
    f"DELETE FROM {DATABASE}.RESULTS.LCR_FRAMEWORK_RESULTS "
    f"WHERE framework = '{FRAMEWORK}' AND data_mode = '{DATA_MODE}'"
)

# Convert to native pandas for write_pandas (Modin → pandas)
pdf = results_df._to_pandas() if hasattr(results_df, "_to_pandas") else results_df.to_pandas()
pdf.columns = [c.upper() for c in pdf.columns]
pdf["EXECUTION_TIMESTAMP"] = pdf["EXECUTION_TIMESTAMP"].astype(str)
write_pandas(conn, pdf, "LCR_FRAMEWORK_RESULTS",
             database=DATABASE, schema="RESULTS",
             auto_create_table=False, overwrite=False)

t_end = time.perf_counter()
print(f"\n{'='*60}")
print(f" {FRAMEWORK} LCR COMPLETE ✓")
print(f"{'='*60}")
print(f" Connection:     {t_conn:.2f}s")
print(f" Data load:      {t_load:.2f}s")
print(f" Calculation:    {t_calc - t_total_start - t_conn - t_load:.2f}s")
print(f" Write results:  {t_end - t_write_start:.2f}s")
print(f" Total:          {t_end - t_total_start:.2f}s")
print(f" Rows written:   {len(results_df)}")
print(f"\n Key insight: only ONE import line changed vs standard pandas")
print(f"   was:  import pandas as pd")
print(f"   now:  import modin.pandas as pd")

cur.close()
conn.close()
