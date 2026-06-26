# Snowflake vs Databricks — Liquidity Analytics Platform Comparison

**Audience**: SE, AE, or technical champion preparing for a competitive conversation
**Use case**: Investment bank regulatory liquidity calculations (LCR, NSFR, stress testing)
**Positioning**: This document addresses the specific claim that Databricks is required
for PySpark/Scala Spark workloads and is a superior compute platform for this use case.

---

## Executive Summary

| Dimension | Snowflake | Databricks |
|-----------|-----------|------------|
| Run existing PySpark code | ✅ Via Spark Connect — no rewrites | ✅ Native |
| Run existing Scala Spark code | ✅ Via snowpark-submit JAR | ✅ Native |
| Data movement required | ❌ None — compute runs where data lives | ⚠️ Must copy data from Snowflake |
| Framework choice | ✅ Spark + Polars + Modin + Snowpark + Pandas | ⚠️ Spark-centric (Pandas API on Spark) |
| Scenario isolation (ZCC) | ✅ Instant, near-zero storage cost | ⚠️ Delta Clone or full table copy |
| AI / natural language analytics | ✅ Cortex Analyst + semantic views | ✅ Genie + Unity Catalog |
| Single platform for data + compute | ✅ Yes | ❌ Requires Snowflake for data storage |
| Operational complexity | ✅ One platform to manage | ⚠️ Two platforms (Snowflake + Databricks) |

**Bottom line**: Databricks offers nothing for this use case that Snowflake cannot
match — and Snowflake eliminates the data movement, cost duplication, and operational
overhead that comes with running a separate compute platform.

---

## 1. Code Portability

### The Customer's Concern
> *"Our Strats team has years of PySpark and Scala Spark code. We can't rewrite it."*

### Snowflake

Snowflake supports Apache Spark natively via **Spark Connect**:

- **PySpark**: `snowpark_connect.init_spark_session()` replaces `SparkSession.builder`.
  One changed line. All DataFrame operations, SQL queries, and write operations
  are identical.

- **Scala Spark**: Standard SBT project, compiled to a fat JAR, submitted via
  `snowpark-submit`. The JAR uses the standard Spark Connect client — the same
  artifact that would run against a local Spark cluster.

**Proof from this demo**: The PySpark and Scala Spark LCR calculations produce
identical results to Polars, Modin, and Snowpark — verified in CI on every commit.

```python
# Before (Databricks)
spark = SparkSession.builder.appName("LCR").getOrCreate()

# After (Snowflake) — one line changed
from snowflake import snowpark_connect
spark = snowpark_connect.init_spark_session()

# Everything below is identical
df = spark.sql("SELECT * FROM LIQUIDITY_DEMO.GOLD.HQLA_BY_LEVEL")
```

### Databricks

Databricks is the native Spark platform. No changes required for existing Spark code.

### Verdict

**Snowflake matches Databricks on code portability.** The one-line change for PySpark
is lower friction than the data migration required to run Databricks against
Snowflake-hosted data.

---

## 2. Data Movement

### The Customer's Concern
> *"Our data is in Snowflake. Does that create a problem for Databricks?"*

### Snowflake

**Zero data movement.** Compute runs directly against Snowflake tables.
- No egress from Snowflake
- No ingestion into Databricks
- No sync lag — calculations always run against the latest data
- No egress charges (Snowflake egress: ~$0.08–$0.15/GB depending on region)
- Dynamic Tables keep Gold layer fresh automatically — no manual pipeline

### Databricks

Data must move from Snowflake to Databricks before computation:

1. **Option A — Snowflake Connector for Spark**: Reads Snowflake tables via JDBC
   or the Spark connector. Each job re-reads data from Snowflake on execution.
   Creates query load on Snowflake warehouse even for Databricks jobs.

2. **Option B — Export to Delta Lake**: Copy data to cloud storage (S3/ADLS/GCS),
   maintain Delta tables in sync with Snowflake. Double storage cost. Sync lag.

3. **Option C — Databricks Lakehouse Federation**: Query Snowflake tables via
   federation. Performance limited by cross-system query latency. Still incurs
   Snowflake query credit consumption.

**True cost of data movement (illustrative, 1TB daily position file)**:

| Cost Component | Snowflake | Databricks |
|---------------|-----------|------------|
| Data egress (1TB/day × 250 days) | $0 | ~$3,000–$7,500/yr |
| Duplicate storage (Delta Lake) | $0 | ~$2,300/yr (S3 at $23/TB/month) |
| Sync pipeline maintenance | $0 | Engineering time |
| Stale data risk | None | Possible (sync lag) |

### Verdict

**Snowflake advantage — significant.** Data movement is not just a cost issue;
it is a correctness and governance issue. Calculations running against copied data
cannot guarantee they are using the same positions as the authoritative source.

---

## 3. Framework Choice

### The Customer's Concern
> *"Our team uses different tools — some use Spark, some use Python/Pandas. Do we
> have to standardise?"*

### Snowflake

Five production-grade frameworks, all tested and verified on this use case:

| Framework | Type | Best for |
|-----------|------|---------|
| **PySpark** | Spark Connect | Existing PySpark code, Spark-familiar teams |
| **Scala Spark** | snowpark-submit JAR | Existing Scala Spark code, typed APIs |
| **Polars** | Rust-based DataFrame | High-performance Python, Arrow-native I/O |
| **Modin** | Pandas drop-in | Teams with existing pandas code (one import change) |
| **Snowpark** | Native Snowflake | New development, fastest execution, SQL-native teams |

All five produce **identical results** to one decimal place — verified by the
`TestFrameworkParity` integration test suite on every CI run.

### Databricks

Databricks is Spark-centric. Options for non-Spark Python:
- **Pandas API on Spark** (`pyspark.pandas`): A Spark-backed pandas-like API.
  Not a true pandas implementation — some pandas methods are unsupported or behave
  differently. Not a drop-in replacement.
- **Polars / Modin on Databricks**: Can be installed as libraries, but run on the
  Databricks driver node only — no distributed execution. For large datasets,
  memory-constrained.
- **Python notebooks**: Standard Python available, but without distributed compute
  for heavy workloads.

### Verdict

**Snowflake advantage.** Snowflake offers genuine multi-framework support —
not just "Spark plus some Python libraries". Each framework is a first-class
execution path with distributed compute. Databricks is a Spark platform with
Python compatibility bolted on.

---

## 4. Scenario Isolation

### The Customer's Concern
> *"How do we run stress scenarios without corrupting production data or duplicating
> our entire dataset?"*

### Snowflake

**Zero-Copy Clone (ZCC)** creates an instant, isolated copy of any table or schema
using metadata pointers. Storage cost only accrues for rows that are actually modified.

For this demo:
- Clone 10 Gold tables: **< 3 seconds**
- Storage overhead before modifications: **~0 bytes** (metadata pointers only)
- After stress parameter updates (modify ~10K rows): **< 1MB per scenario**
- Cleanup: `DROP SCHEMA` — instant

Transient schemas with `DATA_RETENTION_TIME_IN_DAYS = 0` eliminate Time Travel
storage overhead entirely.

```sql
-- One stored procedure call creates a full isolated scenario environment
CALL LIQUIDITY_DEMO.SCENARIOS.CREATE_SCENARIO(
    'BASEL_STRESS', 'Basel Stress', 'REGULATORY', '...', 'nwindridge'
);
-- Creates SCN_BASEL_STRESS schema with ZCC of all 6 Gold tables in <3 seconds
```

### Databricks

**Delta Lake Shallow Clone** is Databricks' equivalent feature:

- Creates a metadata clone of a Delta table pointing to the original Parquet files
- Comparable to Snowflake ZCC for simple table clones
- **Key difference**: Requires data to be in Delta format in cloud storage.
  If source data is in Snowflake, you must first export to Delta Lake before cloning.

For a Snowflake-hosted dataset:
1. Export Gold tables from Snowflake to Delta format in S3/ADLS
2. Create Delta shallow clones for each scenario
3. Apply stress parameter updates
4. Run Spark calculations against Delta clones
5. Write results back to Snowflake
6. Clean up Delta tables and cloud storage

Every scenario run involves steps 1 and 5 — data movement in both directions.

### Verdict

**Snowflake advantage — clear.** ZCC on Snowflake-native data is instant and
near-free. The Databricks equivalent requires exporting data out of Snowflake,
creating cloud storage infrastructure for Delta Lake, and managing cleanup.
The operational overhead grows with the number of scenarios.

---

## 5. DevOps and Collaboration

### The Customer's Concern
> *"How do we manage code versions, deployments, and team collaboration?"*

### Snowflake

- **Snowflake Git Integration**: Native repo object (`CREATE GIT REPOSITORY`) syncs
  a GitHub/GitLab/Bitbucket repo directly into Snowflake. SQL files execute via
  `EXECUTE IMMEDIATE FROM @repo/branches/main/sql/file.sql`.
- **GitHub Actions CI/CD**: 5-job pipeline — SQL lint → unit tests → integration
  tests → Scala JAR build → deploy to Snowflake. Deployment requires manual approval
  for production.
- **Schema per developer**: `CREATE SCHEMA ... CLONE GOLD` gives each developer
  an isolated Gold layer for development without touching production.
- **Snowflake CLI (`snow`)**: Full deployment automation for SQL, notebooks,
  Streamlit apps, and stage files.

### Databricks

- **Databricks Repos**: Git integration for notebooks and Python files within
  the Databricks workspace. Less flexible than native GitHub Actions workflows.
- **Databricks Asset Bundles**: YAML-based deployment framework (relatively new,
  GA in 2024). Comparable to Snowflake CLI for deployment automation.
- **Workspace isolation**: Separate Databricks workspaces per environment (dev/prod)
  adds infrastructure cost and management overhead.
- **Unity Catalog**: Governance layer for Databricks — comparable to Snowflake's
  built-in access control and data governance.

### Verdict

**Comparable, with Snowflake advantage on simplicity.** Both platforms have mature
DevOps stories. Snowflake's advantage is that the entire stack — data, compute,
governance, deployment — lives in one platform with one CLI, one permissions model,
and one cost center.

---

## 6. AI Integration

### The Customer's Concern
> *"We want analysts and executives to query liquidity data without writing SQL."*

### Snowflake

**Cortex Analyst** converts natural language to SQL against a **semantic view** —
a YAML-defined business model that adds context, synonyms, metric definitions,
and verified queries on top of physical tables.

- Deployed as a first-class Snowflake object (`LIQUIDITY_DEMO.RESULTS.LIQUIDITY_ANALYTICS`)
- Accessible via REST API, embedded in Streamlit, or through Snowsight
- Every answer is backed by auditable, visible SQL
- Verified Query Records (VQRs) ensure consistent answers to common questions
- No data leaves Snowflake to generate the answer

From this demo:
```
Q: "Are we compliant with both LCR and NSFR?"
A: LCR 189.4% ✓  NSFR 160.4% ✓  [SQL shown on request]
```

### Databricks

**Databricks Genie** (GA 2024) provides a similar natural language interface backed
by Unity Catalog metadata:

- Requires Unity Catalog for table metadata and lineage
- Accessible via Databricks workspace and API
- Answers backed by generated SQL (auditable)

**Key difference for this use case**: If your data is in Snowflake and you want
to use Genie, Databricks must be able to query that data — either via Lakehouse
Federation (with latency and credential complexity) or by copying data to Delta Lake.
Cortex Analyst queries data that already lives in Snowflake, with no movement.

### Verdict

**Comparable features, Snowflake advantage on data proximity.** Both platforms
have production-grade AI analytics. For data that lives in Snowflake, Cortex
Analyst is simpler to deploy and eliminates cross-system complexity.

---

## 7. Total Cost of Ownership

### Snowflake — Single Platform Model

| Cost Component | Notes |
|---------------|-------|
| Compute credits | Warehouse usage only — pay per second |
| Storage | Compressed, deduplicated. ZCC adds near-zero overhead. |
| Egress | None for internal compute |
| Licensing | Snowflake platform license includes Cortex Analyst, Dynamic Tables, Git Integration |

### Databricks — Dual Platform Model

| Cost Component | Notes |
|---------------|-------|
| Databricks DBUs | All-Purpose or Jobs compute |
| Snowflake compute | Still required — data lives in Snowflake; queries still run here |
| Snowflake storage | Full dataset stored in Snowflake |
| Delta Lake storage | Duplicate storage if using Delta for scenarios/ML |
| Data egress | Snowflake → cloud storage → Databricks on each job run |
| Databricks licensing | Enterprise tier required for Unity Catalog, Genie |
| Operational overhead | Two platforms, two support contracts, two monitoring tools |

### Illustrative Annual Cost Difference (representative $500B bank)

| Scenario | Platform(s) | Estimated Annual Compute Cost |
|----------|-------------|-------------------------------|
| Snowflake only (this demo approach) | Snowflake | Existing contract |
| Databricks for LCR/NSFR only | Snowflake + Databricks | Existing + Databricks contract + egress |

> **Note**: Actual costs depend on data volumes, job frequency, and contract terms.
> This comparison is directional. Engage your Snowflake AE for a formal TCO model.

### Verdict

**Snowflake advantage — measurable.** The dual-platform model creates additive
cost (Databricks license + egress + duplicate storage) with no technical benefit
for this use case. Every calculation that runs on Snowflake eliminates a
corresponding Databricks compute charge and an egress charge.

---

## 8. File-Based Workflows

### The Customer's Concern
> *"Our Strats team receives flat files from risk systems and runs their own
> calculation scripts locally. How does that fit in?"*

### Snowflake

All 5 framework scripts support a `DATA_MODE=file` flag that reads from CSV files
on a Snowflake stage instead of tables. The calculation logic is identical — only
the data source changes.

```bash
# Table mode (default) — reads from Gold Dynamic Tables
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python lcr_calculation_snowpark.py

# File mode — reads from stage CSV
DATA_MODE=file SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python lcr_calculation_snowpark.py
```

Gold-equivalent CSVs are generated alongside the Bronze data and uploaded to stage:
```
@LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/gold/lcr_inputs.csv
@LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/gold/nsfr_inputs.csv
```

Scenario-adjusted CSV files are also available:
```
@LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/scenarios/BASEL_STRESS/lcr_inputs.csv
```

Strats can point their existing scripts at these stage paths or download the CSVs —
the workflow they know keeps working, with the data governed in Snowflake.

### Databricks

Databricks natively reads from cloud storage (S3, ADLS, GCS) using `spark.read.csv()`.
If Strats' files are already in cloud storage, Databricks handles them well.

If files originate in Snowflake, they must be exported first — adding a step.

### Verdict

**Comparable.** Both platforms can handle file-based workflows. Snowflake's
advantage is that stage files and table data coexist in the same governed platform,
so Strats can switch between file and table mode without leaving the ecosystem.

---

## Summary Scorecard

| Dimension | Snowflake | Databricks | Winner |
|-----------|:---------:|:----------:|--------|
| Run existing PySpark code | ✅ | ✅ | Tie |
| Run existing Scala Spark code | ✅ | ✅ | Tie |
| Zero data movement | ✅ | ❌ | **Snowflake** |
| Framework breadth | ✅ 5 frameworks | ⚠️ Spark-centric | **Snowflake** |
| Scenario isolation (for Snowflake data) | ✅ Instant ZCC | ⚠️ Requires export first | **Snowflake** |
| DevOps maturity | ✅ | ✅ | Tie |
| AI / NL analytics | ✅ | ✅ | Tie |
| Single platform TCO | ✅ | ❌ | **Snowflake** |
| File-based workflows | ✅ | ✅ | Tie |

**Snowflake wins 4, ties 5, loses 0.**

The ties are genuine — Databricks is a strong platform. But for data that already
lives in Snowflake, every technical capability Databricks offers can be matched on
Snowflake, while Snowflake eliminates data movement, cost duplication, and the
operational burden of managing a second platform.

---

## Recommended Response to "We Need Databricks"

> *"What specific capability do you need from Databricks that you believe Snowflake
> cannot provide?"*

This forces specificity. The most common answers and responses:

| Customer says | Response |
|--------------|---------|
| "We need PySpark" | Spark Connect — same code, one import changed. Live demo available. |
| "We need Scala Spark" | snowpark-submit JAR — standard SBT build, runs unchanged. |
| "We need Delta Lake" | For what purpose? Scenario isolation → ZCC is superior. ML training → discuss scope. |
| "We already have a Databricks contract" | When does it renew? What's the incremental cost of adding this workload? |
| "Our team knows Databricks" | They know Spark. Spark runs on Snowflake. The platform changes, the code doesn't. |
| "Databricks is better for ML" | LCR/NSFR is a deterministic regulatory calculation, not an ML workload. Snowflake ML Registry handles model deployment if needed. |
