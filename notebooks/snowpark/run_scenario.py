"""
SPEC 5.2: Scenario Execution Pipeline
Runs the LCR calculation against any scenario schema using Snowpark.
The scenario schema contains Zero-Copy Clone Gold tables with overrides applied.

Usage:
    python run_scenario.py --scenario BASEL_STRESS
    python run_scenario.py --scenario RATE_SHOCK_300BP
    python run_scenario.py --scenario COMBINED_STRESS
"""
import time, os, argparse
from datetime import datetime
from snowflake.snowpark import Session
from snowflake.snowpark.functions import col, sum as sp_sum, round as sp_round, lit, least, coalesce

DATABASE   = "LIQUIDITY_DEMO"
FRAMEWORK  = "SNOWPARK"

def run_scenario_lcr(session, scenario_id: str, schema_prefix: str) -> dict:
    """
    Run LCR calculation against a scenario schema.
    schema_prefix: either 'GOLD' (BAU) or 'SCN_BASELSTRESS' etc.
    """
    t0 = time.perf_counter()

    hqla_raw   = session.table(f"{DATABASE}.{schema_prefix}.HQLA_BY_LEVEL")
    outflows   = session.table(f"{DATABASE}.{schema_prefix}.OUTFLOWS_BY_CATEGORY")
    inflows    = session.table(f"{DATABASE}.{schema_prefix}.INFLOWS_BY_CATEGORY")
    nostro     = session.sql(f"SELECT entity_id, currency, SUM(balance_usd) AS nostro_usd FROM {DATABASE}.BRONZE.NOSTRO_BALANCES GROUP BY 1,2")

    hqla_by_entity = (
        hqla_raw.group_by(["entity_id","currency"])
        .agg(sp_sum("hqla_usd_capped").alias("hqla_sec"))
    )
    hqla_df = (
        hqla_by_entity.join(nostro, ["entity_id","currency"], "left")
        .with_column("nostro_usd",     coalesce(col("nostro_usd"), lit(0.0)))
        .with_column("total_hqla_usd", col("hqla_sec") + col("nostro_usd"))
    )

    total_out = (
        outflows.group_by(["entity_id","currency"])
        .agg(sp_sum("outflow_30d_usd").alias("total_outflows_usd"))
    )
    total_in = (
        inflows.group_by(["entity_id","currency"])
        .agg(sp_sum("inflow_30d_usd").alias("total_inflows_raw_usd"))
    )

    lcr_df = (
        hqla_df.join(total_out, ["entity_id","currency"], "inner")
        .join(total_in, ["entity_id","currency"], "left")
        .with_column("total_inflows_raw_usd",   coalesce(col("total_inflows_raw_usd"), lit(0.0)))
        .with_column("inflow_cap_usd",           col("total_outflows_usd") * lit(0.75))
        .with_column("total_inflows_capped_usd", least(col("total_inflows_raw_usd"), col("inflow_cap_usd")))
        .with_column("net_cash_outflows_usd",    col("total_outflows_usd") - col("total_inflows_capped_usd"))
        .with_column("lcr_ratio",                col("total_hqla_usd") / col("net_cash_outflows_usd"))
        .with_column("lcr_pct",                  sp_round(col("lcr_ratio") * 100.0, 1))
        .with_column("lcr_compliant",            col("lcr_ratio") >= lit(1.0))
    )

    exec_secs = time.perf_counter() - t0

    # Group LCR
    g = lcr_df.agg(
        sp_sum("total_hqla_usd").alias("h"),
        sp_sum("total_outflows_usd").alias("o"),
        sp_sum("total_inflows_capped_usd").alias("i"),
        sp_sum("net_cash_outflows_usd").alias("n"),
    ).with_column("lcr", sp_round(col("h")/col("n")*100.0, 1)).collect()[0]

    return {"lcr_df": lcr_df, "group_lcr": g["LCR"], "hqla": g["H"], "nco": g["N"],
            "exec_secs": exec_secs, "exec_secs_total": time.perf_counter() - t0}

def write_scenario_results(session, scenario_id, lcr_df, exec_secs):
    ts = datetime.now().isoformat()
    results = (
        lcr_df.select(
            lit(scenario_id).alias("scenario_id"),
            lit(FRAMEWORK).alias("framework"),
            col("entity_id"), col("currency"),
            col("total_hqla_usd"), col("total_outflows_usd"),
            col("total_inflows_capped_usd"), col("net_cash_outflows_usd"),
            col("lcr_ratio"), col("lcr_pct"), col("lcr_compliant"),
            lit(exec_secs).alias("execution_seconds"),
            lit(ts).cast("timestamp").alias("run_timestamp"),
        )
    )
    session.sql(
        f"DELETE FROM {DATABASE}.SCENARIOS.SCENARIO_LCR_RESULTS "
        f"WHERE scenario_id='{scenario_id}' AND framework='{FRAMEWORK}'"
    ).collect()
    results.write.mode("append").save_as_table(f"{DATABASE}.SCENARIOS.SCENARIO_LCR_RESULTS")
    return results.count()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run LCR scenario calculation")
    parser.add_argument("--scenario", default="BAU",
                        help="scenario_id from SCENARIOS.SCENARIOS table")
    parser.add_argument("--all",      action="store_true",
                        help="Run all 3 pre-built scenarios")
    args = parser.parse_args()

    t_prog_start = time.perf_counter()
    CONNECTION = os.getenv("SNOWFLAKE_CONNECTION_NAME", "demo_nwindridge")

    session = Session.builder.config("connection_name", CONNECTION).create()
    session.use_database(DATABASE)
    session.use_warehouse("LIQUIDITY_WH")
    print(f"Connected: {session.get_current_account()}")

    scenarios_to_run = (
        ["BASEL_STRESS", "RATE_SHOCK_300BP", "COMBINED_STRESS"]
        if args.all else [args.scenario]
    )

    # Also include BAU for reference
    if "BAU" not in scenarios_to_run:
        scenarios_to_run = ["BAU"] + scenarios_to_run

    results_summary = []

    for sid in scenarios_to_run:
        print(f"\n{'='*55}")
        print(f" Running scenario: {sid}")
        print(f"{'='*55}")

        # Determine schema: BAU uses GOLD, scenarios use SCN_{ID}
        schema = "GOLD" if sid == "BAU" else f"SCN_{sid}"

        # If scenario schema doesn't exist yet, create it
        if sid != "BAU":
            existing = session.sql(
                f"SHOW SCHEMAS LIKE '{schema}' IN DATABASE {DATABASE}"
            ).collect()
            if not existing:
                print(f"  Creating scenario schema via stored procedure...")
                session.call("SCENARIOS.CREATE_SCENARIO",
                             sid, sid.replace("_", " ").title(),
                             "STRESS", f"Auto-created for scenario run", "pipeline")
                print(f"  Schema {schema} created.")

        result = run_scenario_lcr(session, sid, schema)
        rows = write_scenario_results(session, sid, result["lcr_df"], result["exec_secs"])

        print(f"  HQLA:          ${result['hqla']/1e9:.1f}B")
        print(f"  Net outflows:  ${result['nco']/1e9:.1f}B")
        print(f"  Group LCR:     {result['group_lcr']}%  "
              f"({'✓ COMPLIANT' if result['group_lcr'] >= 100 else '✗ NON-COMPLIANT'})")
        print(f"  Calc time:     {result['exec_secs']:.1f}s")
        print(f"  Rows written:  {rows}")
        results_summary.append((sid, result['group_lcr']))

    print(f"\n{'='*55}")
    print(f" SCENARIO PIPELINE COMPLETE")
    print(f"{'='*55}")
    print(f"{'Scenario':<25} {'LCR %':>8}")
    print(f"{'-'*35}")
    for sid, lcr in results_summary:
        status = "✓" if lcr and lcr >= 100 else "✗"
        print(f" {status} {sid:<22} {lcr:>8.1f}%")
    print(f"\n Total pipeline time: {time.perf_counter()-t_prog_start:.1f}s")
    session.close()
