# Technical FAQ — Liquidity Analytics Demo

Answers to questions likely from Quants, Strats, Risk Technology, and Model Risk teams.

---

## Spark Connect

**Q: Is Spark Connect the same API as Apache Spark?**

Yes. Spark Connect is the official Apache Spark remote execution protocol introduced
in Spark 3.4. It exposes the full Spark DataFrame and SQL API over gRPC. Code written
against it is identical to code targeting a local `SparkSession` — with the exception
of the session initialisation line. Snowflake's `snowpark_connect.init_spark_session()`
returns a standard `SparkSession` object.

**Q: Which Spark version does Snowflake Spark Connect use?**

Spark 3.5.x. The Scala client JAR in this demo targets `spark-connect-client-jvm_2.12:3.5.6`.

**Q: Are there any Spark operations that don't work via Spark Connect?**

A small number of driver-local operations (e.g. `spark.sparkContext.parallelize()`,
RDD-level APIs) are not supported via the remote protocol — these were deprecated
in modern Spark anyway. All DataFrame operations, SQL, and write operations used
in this demo are fully supported.

**Q: Why does the Scala JAR need to be in `lib/` rather than resolved from Maven?**

The `snowpark-connect-java-client` POM contains an unresolved `${scala.binary.version}`
placeholder that causes SBT dependency resolution to fail. The workaround is to
download the JAR manually and reference it as an unmanaged dependency from `lib/`.
This is a known issue tracked by Snowflake engineering. Once fixed in a future POM
release, the `lib/` workaround can be removed.

---

## Calculation Correctness

**Q: How do we know the LCR formula is implemented correctly?**

Three layers of verification:

1. **Formula documentation**: `docs/calculations.md` defines every run-off rate,
   haircut, and cap exactly as per BCBS 238/271.

2. **Unit tests**: `tests/unit/test_calculations.py` tests the formula logic
   independently with known inputs and expected outputs (19 tests).

3. **Framework parity**: 5 independent implementations across PySpark, Scala Spark,
   Polars, Modin, and Snowpark all produce identical results to 1 decimal place.
   This is verified automatically by `tests/integration/test_pipeline.py` on every CI run.

**Q: The group LCR is 189.4% — that seems high. Is the data calibrated correctly?**

Yes. The synthetic data was deliberately calibrated to produce a compliant but
realistic group LCR. Real G-SIB LCR ratios typically range from 120% to 200%+ —
189% is within the normal range for a well-capitalised bank. The calibration was
done iteratively using `data/generators/calibrate_lcr.py` and `final_calibration.py`.

Individual entity-currency combinations (ENTITY_04/EUR at 24%, ENTITY_05/GBP at 76.8%)
are non-compliant at the subsidiary level — this is deliberate and realistic. Banks
often have entity-level LCR shortfalls managed through intragroup liquidity transfers.

**Q: Does the NSFR calculation use the Basel III final rule or an earlier version?**

The implementation uses BCBS 295 (2014) final NSFR standard, which is the standard
incorporated into most national regulations (CRR2 in Europe, US Enhanced Prudential
Standards). ASF and RSF factors match the tables in BCBS 295.

**Q: How are derivatives handled in the LCR?**

Derivative cash flows are included as outflows at 100% run-off rate (conservative
assumption — all derivative contractual payments due in 30 days are counted as
outflows). Derivative inflows are included at 100% inflow rate but subject to
the 75% overall inflow cap. This is per BCBS 238 §119–138.

---

## Dynamic Tables

**Q: What happens if Bronze data changes? How long until LCR updates?**

Bronze → Silver: 5-minute target lag (Dynamic Table refresh).
Silver → Gold: 15-minute target lag.
Gold → Results: Only after a framework re-run (triggered manually or via scheduled Task).

Total end-to-end from new position to updated LCR result: ~20 minutes in BAU.

**Q: Can Dynamic Tables fall behind their target lag?**

Yes, if the upstream data volume increases significantly or if Snowflake is under
load. Snowflake guarantees eventual consistency, not strict latency SLAs. For
regulatory reporting purposes, a scheduled Task triggering a full refresh at a
fixed time (e.g. 06:00 daily) is more appropriate than relying on continuous lag.

**Q: How do we trigger a manual refresh?**

```sql
ALTER DYNAMIC TABLE LIQUIDITY_DEMO.SILVER.ENRICHED_SECURITIES REFRESH;
ALTER DYNAMIC TABLE LIQUIDITY_DEMO.GOLD.LCR_INPUTS REFRESH;
-- Or refresh all Gold tables:
SELECT 'ALTER DYNAMIC TABLE LIQUIDITY_DEMO.GOLD.' || name || ' REFRESH;'
FROM LIQUIDITY_DEMO.INFORMATION_SCHEMA.DYNAMIC_TABLES
WHERE table_schema = 'GOLD';
```

---

## Zero-Copy Clone and Scenarios

**Q: Does Zero-Copy Clone really use zero storage?**

A ZCC uses metadata pointers to the original micropartitions — no data is physically
copied. Storage cost is zero until rows in the clone are modified. After applying
stress parameter updates (modifying ~10K rows in the Gold tables), the clone stores
only the modified micropartitions — typically <1MB per scenario for this dataset size.

**Q: Can we run scenarios in parallel?**

Yes. Each scenario lives in its own isolated transient schema (`SCN_BASEL_STRESS`,
`SCN_RATE_SHOCK_300BP`, etc.). Multiple scenarios can be created and run concurrently.
Results are tagged with `scenario_id` in `SCENARIOS.SCENARIO_LCR_RESULTS`.

**Q: What happens to scenario schemas after the demo?**

Transient schemas with `DATA_RETENTION_TIME_IN_DAYS = 0` incur no Time Travel
storage. A daily Snowflake Task (defined in `sql/08_scenario_procedures.sql`) drops
scenario schemas older than 7 days to prevent accumulation.

---

## Cortex Analyst / Semantic View

**Q: How does Cortex Analyst know what "LCR" or "Basel Stress" means?**

The `semantic_view/liquidity_analytics.yaml` file defines business context:
- Column-level descriptions explaining what each metric means
- Synonyms (e.g. `lcr`, `liquidity_coverage_ratio`, `lcr_ratio` all refer to the same field)
- Sample values (e.g. `BASEL_STRESS`, `COMBINED_STRESS` for the scenario dimension)
- `custom_instructions` providing Basel III regulatory context to the LLM
- 10 Verified Query Records (VQRs) — curated SQL for the most common questions

**Q: Can we add custom questions to the semantic view?**

Yes. Add entries to the `verified_queries` section of `semantic_view/liquidity_analytics.yaml`:

```yaml
verified_queries:
  - name: my_custom_question
    question: What is the leverage ratio?
    sql: >
      SELECT entity_id, ROUND(tier1_capital / total_exposure * 100, 2) AS leverage_ratio_pct
      FROM LIQUIDITY_DEMO.RESULTS.LEVERAGE_RATIO_RESULTS
      WHERE framework = 'SNOWPARK'
```

Then redeploy the semantic view (see `docs/setup_guide.md` §9).

**Q: Is the SQL generated by Cortex Analyst auditable?**

Yes. The "View generated SQL" expandable in the Ask Liquidity page shows the exact
SQL that was generated and executed. Every answer is fully traceable.

---

## Performance

**Q: Why is Snowpark faster than PySpark for this workload?**

Snowpark Python runs natively on the Snowflake query engine. The DataFrame operations
are converted to optimised SQL and executed by the Snowflake engine without any
serialisation overhead. PySpark via Spark Connect involves gRPC serialisation between
the Python client and the Spark cluster, adding latency on small-to-medium datasets.

For very large datasets (100M+ rows), Spark's distributed execution model can
outperform Snowpark on raw throughput — but for typical daily LCR runs (1–10M
positions aggregated to Gold), Snowpark is faster.

**Q: What warehouse size is recommended for production LCR runs?**

For this demo dataset (~1.3M rows):
- `COMPUTE_WH` (XSmall): adequate for Polars, Modin, Snowpark
- `LIQUIDITY_WH` (Medium): required for PySpark/Scala Spark Connect

For a production dataset at 10–50× scale:
- Snowpark: Large warehouse recommended
- PySpark/Scala: XLarge warehouse or consider multi-cluster

**Q: Can warehouse auto-scaling handle peak load at month-end?**

Yes. Set `MAX_CLUSTER_COUNT` on the warehouse to allow multi-cluster scaling during
peak periods. Snowflake auto-scales up and back down automatically.

---

## Security and Governance

**Q: How is access controlled to the liquidity data?**

Standard Snowflake RBAC applies. Recommended pattern:
- `LIQUIDITY_READER` role: SELECT on RESULTS and GOLD schemas
- `LIQUIDITY_ANALYST` role: SELECT on all schemas, USAGE on LIQUIDITY_WH
- `LIQUIDITY_ADMIN` role: Full access including Bronze, scenario creation

**Q: Does the Cortex Analyst semantic view respect row-level security?**

Cortex Analyst queries run with the permissions of the authenticated user. If a user
does not have SELECT on `GOLD.OUTFLOWS_BY_CATEGORY`, the SQL generated by Cortex
Analyst will fail. Row Access Policies can be applied to any of the underlying tables
and will be enforced transparently.

**Q: Where are PAT tokens stored?**

In `~/.snowflake/connections.toml` on the local machine. This file is listed in
`.gitignore` and must never be committed. PATs can be revoked instantly in Snowsight
(Profile → Programmatic Access Tokens) if compromised.
