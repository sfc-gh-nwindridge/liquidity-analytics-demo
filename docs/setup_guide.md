# Setup Guide — Liquidity Analytics Demo

This guide enables any Snowflake SE to reproduce the full demo environment from scratch.
Estimated time: **45–60 minutes** end-to-end (most of which is data ingestion running unattended).

---

## Table of Contents

1. [Overview](#1-overview)
2. [Prerequisites](#2-prerequisites)
3. [Snowflake Account Setup](#3-snowflake-account-setup)
4. [Repository Setup](#4-repository-setup)
5. [Data Generation and Ingestion](#5-data-generation-and-ingestion)
6. [Schema Deployment](#6-schema-deployment)
7. [Running All 5 Compute Frameworks](#7-running-all-5-compute-frameworks)
8. [Deploying the Streamlit App](#8-deploying-the-streamlit-app)
9. [Deploying the Semantic View](#9-deploying-the-semantic-view)
10. [Running Scenarios](#10-running-scenarios)
11. [Developer Workflow](#11-developer-workflow)
12. [File-Based Workflows for Strats and Quants](#12-file-based-workflows-for-strats-and-quants)
13. [Suggested Demo Flow](#13-suggested-demo-flow)
14. [Troubleshooting](#14-troubleshooting)

---

## 1. Overview

### What This Demo Shows

This demo proves that **Snowflake is a superior compute platform to Databricks** for
investment bank regulatory analytics — using Morgan Stanley ISG's own Liquidity risk
use case as the proof point.

**The core claim**: PySpark and Scala Spark code runs identically on Snowflake via
Spark Connect, with zero data movement, alongside 3 additional Python frameworks
(Polars, Modin, Snowpark) — all producing identical LCR/NSFR results.

**Key capabilities demonstrated**:

| Capability | Demo Evidence |
|------------|---------------|
| Code portability | Identical PySpark + Scala Spark code runs on Snowflake |
| Framework flexibility | 5 frameworks, identical results |
| Zero data movement | Data never leaves Snowflake |
| Scenario isolation | Zero-Copy Clone stress testing (instant, near-zero storage) |
| AI analytics | Cortex Analyst natural language queries via Ask Liquidity page |
| Enterprise governance | Dynamic Tables, automatic refresh, medallion architecture |

### What Gets Built

- **38 Bronze tables** (~1.3M synthetic rows) modelling a representative $500B investment bank
- **8 Silver Dynamic Tables** (5-min lag) — enriched and joined positions
- **10 Gold Dynamic Tables** (15-min lag) — aggregated, calculation-ready inputs
- **4 Results tables** — LCR, NSFR, Traditional Ratios, WAM/WAL across 5 frameworks
- **4 Stress scenarios** via Zero-Copy Clone engine
- **6-page Streamlit app** with real-time dashboards and AI chat
- **Cortex Analyst semantic view** with 10 verified queries

---

## 2. Prerequisites

### Snowflake Account

| Requirement | Detail |
|-------------|--------|
| Edition | Enterprise or higher (required for Dynamic Tables) |
| Role | ACCOUNTADMIN (or SYSADMIN + USERADMIN for restricted setup) |
| Region | Any; demo was built on `gf50857.eu-central-1` |
| Feature flags | Streamlit in Snowflake, Cortex Analyst, Spark Connect — all GA |

### Warehouses to Create

```sql
CREATE WAREHOUSE COMPUTE_WH
  WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE;

CREATE WAREHOUSE LIQUIDITY_WH
  WAREHOUSE_SIZE = MEDIUM AUTO_SUSPEND = 60 AUTO_RESUME = TRUE;
```

`LIQUIDITY_WH` (Medium) is needed for PySpark/Scala Spark via Spark Connect.
`COMPUTE_WH` (XSmall) handles everything else.

### Compute Pool (Scala Spark only)

```sql
CREATE COMPUTE POOL LIQUIDITY_SPARK_POOL
  MIN_NODES = 1 MAX_NODES = 3
  INSTANCE_FAMILY = CPU_X64_XS
  AUTO_RESUME = TRUE AUTO_SUSPEND_SECS = 300;
```

### Local Tools

| Tool | Version | Install |
|------|---------|---------|
| Python | 3.11 | `conda create -n liquidity python=3.11` |
| Snowflake CLI | Latest | `pip install snowflake-cli-labs` |
| Java | 11+ | `brew install openjdk@11` (macOS) |
| SBT | 1.9+ | `brew install sbt` (macOS) |
| uv | Latest | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |

### Python Packages

```bash
conda activate liquidity
pip install \
  snowflake-connector-python \
  snowflake-snowpark-python \
  snowflake-cli-labs \
  polars==1.42.0 \
  modin[ray]==0.37.1 \
  ray==2.55.1 \
  pandas \
  pytest \
  requests \
  pyyaml
```

---

## 3. Snowflake Account Setup

### 3.1 Authentication — Programmatic Access Token (PAT)

PAT eliminates browser OAuth popups during the demo. Highly recommended.

1. In Snowsight: **Profile → Programmatic Access Tokens → Generate Token**
2. Set expiry to 90+ days
3. Copy the token — you will add it to `connections.toml` below

### 3.2 Configure Connections

Create `~/.snowflake/connections.toml`:

```toml
[demo_nwindridge]
account = "<your-account-identifier>"
user = "<your-username>"
authenticator = "PROGRAMMATIC_ACCESS_TOKEN"
token = "<your-PAT-token>"
role = "ACCOUNTADMIN"
warehouse = "COMPUTE_WH"

[spark-connect]
account = "<your-account-identifier>"
user = "<your-username>"
authenticator = "PROGRAMMATIC_ACCESS_TOKEN"
token = "<your-PAT-token>"
warehouse = "LIQUIDITY_WH"
database = "LIQUIDITY_DEMO"
schema = "BRONZE"

[snowpark-submit]
account = "<your-account-identifier>"
user = "<your-username>"
authenticator = "PROGRAMMATIC_ACCESS_TOKEN"
token = "<your-PAT-token>"
warehouse = "LIQUIDITY_WH"
database = "LIQUIDITY_DEMO"
schema = "BRONZE"
compute_pool = "LIQUIDITY_SPARK_POOL"
```

> **Security**: Never commit this file. It is listed in `.gitignore`.

### 3.3 Test Connectivity

```bash
snow connection test --connection demo_nwindridge
snow connection test --connection spark-connect
```

Both should return `Connection demo_nwindridge is valid`.

---

## 4. Repository Setup

### Clone

```bash
git clone https://github.com/<org>/liquidity-demo.git
cd liquidity-demo
```

### Optional: Snowflake Git Integration

To sync this repo directly into Snowflake (enabling `EXECUTE IMMEDIATE FROM @repo/`):

```bash
# See docs/git_integration_setup.md for full instructions
```

---

## 5. Data Generation and Ingestion

### 5.1 Generate Synthetic Bronze Data

This creates 38 CSV files totalling ~1.3M rows in `data/bronze/` (gitignored).
The generator fetches real US Treasury CUSIPs from TreasuryDirect and uses FDIC
quarterly financials to calibrate realistic balance sheet proportions.

```bash
conda activate liquidity
cd data/generators
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python generate_bronze_data.py
```

**Expected output**: `Generated 38 CSV files with 1,276,110 total rows`
**Time**: ~3 minutes

### 5.2 Deploy Bronze DDL

```bash
snow sql -f sql/01_bronze_ddl.sql --connection demo_nwindridge
```

This creates `LIQUIDITY_DEMO` database, all schemas, the `LIQUIDITY_STAGE` stage,
and 38 Bronze tables with clustering keys.

### 5.3 Ingest Bronze Data

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python data/generators/ingest_bronze.py
```

Uploads all CSVs to stage and runs `COPY INTO` for each table.
**Time**: ~8 minutes

### 5.4 Verify Ingestion

```bash
snow sql --connection demo_nwindridge \
  -q "SELECT table_name, row_count FROM LIQUIDITY_DEMO.INFORMATION_SCHEMA.TABLES
      WHERE table_schema='BRONZE' ORDER BY row_count DESC LIMIT 5"
```

Expected top tables: `RETAIL_DEPOSITS` (~400K), `LOANS_PORTFOLIO` (~300K), `SME_DEPOSITS` (~200K).

---

## 6. Schema Deployment

Run the SQL scripts in order. Each is idempotent (`CREATE OR REPLACE`).

```bash
# Silver Dynamic Tables (5-min lag)
snow sql -f sql/02_silver_dynamic_tables.sql --connection demo_nwindridge

# Gold Dynamic Tables (15-min lag)
snow sql -f sql/03_gold_dynamic_tables.sql --connection demo_nwindridge
snow sql -f sql/03b_gold_remaining.sql --connection demo_nwindridge

# Calibration fix (adjusts wholesale run-off factors)
snow sql -f sql/05_fix_calibration.sql --connection demo_nwindridge

# Results schema (empty tables awaiting framework runs)
snow sql -f sql/06_results_schema.sql --connection demo_nwindridge

# Scenario engine (stored procedure + SCENARIOS schema)
snow sql -f sql/08_scenario_procedures.sql --connection demo_nwindridge
snow sql -f sql/09_scenario_results_tables.sql --connection demo_nwindridge
```

### Wait for Dynamic Tables to Refresh

Silver and Gold Dynamic Tables refresh automatically. Check status:

```bash
snow sql --connection demo_nwindridge \
  -q "SELECT name, state, last_completed_dependency_refresh_timestamp
      FROM LIQUIDITY_DEMO.INFORMATION_SCHEMA.DYNAMIC_TABLES
      ORDER BY name"
```

All tables should show `state = RUNNING` or `INITIALIZED`. First refresh takes ~3 minutes.

---

## 7. Running All 5 Compute Frameworks

Run these in any order — each writes to a different row in the Results tables tagged
with `FRAMEWORK = 'PYSPARK'` etc.

### Snowpark (fastest, no extra setup)

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/snowpark/lcr_calculation_snowpark.py

SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/snowpark/nsfr_ratios_wamwal_snowpark.py
```

### Polars

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/polars/lcr_calculation_polars.py

SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/polars/nsfr_ratios_wamwal_polars.py
```

### Modin

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/modin/lcr_calculation_modin.py

SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/modin/nsfr_ratios_wamwal_modin.py
```

### PySpark (requires `spark-connect` connection)

```bash
SNOWFLAKE_CONNECTION_NAME=spark-connect \
  python notebooks/pyspark/lcr_calculation_pyspark.py

SNOWFLAKE_CONNECTION_NAME=spark-connect \
  python notebooks/pyspark/nsfr_ratios_wamwal_pyspark.py
```

### Scala Spark

**Step 1 — Build the fat JAR:**

```bash
cd notebooks/scala
sbt clean assembly
# Output: target/scala-2.12/liquidity-calcs-scala.jar (~70MB)
cd ../..
```

**Step 2 — Upload JAR to stage:**

```bash
snow sql --connection demo_nwindridge \
  --query "PUT file://notebooks/scala/target/scala-2.12/liquidity-calcs-scala.jar \
           @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE"
```

**Step 3 — Submit Scala jobs** (monitor in Snowsight → Monitoring → Services & Jobs):

```bash
# LCR
snow snowpark job create \
  --compute-pool LIQUIDITY_SPARK_POOL \
  --artifact @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/liquidity-calcs-scala.jar \
  --main-class com.snowflake.liquidity.LCRCalculation \
  --connection snowpark-submit

# NSFR, Ratios, WAM/WAL (separate jobs to avoid gRPC timeout)
snow snowpark job create --compute-pool LIQUIDITY_SPARK_POOL \
  --artifact @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/liquidity-calcs-scala.jar \
  --main-class com.snowflake.liquidity.ScalaNSFR --connection snowpark-submit

snow snowpark job create --compute-pool LIQUIDITY_SPARK_POOL \
  --artifact @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/liquidity-calcs-scala.jar \
  --main-class com.snowflake.liquidity.ScalaRatios --connection snowpark-submit

snow snowpark job create --compute-pool LIQUIDITY_SPARK_POOL \
  --artifact @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/liquidity-calcs-scala.jar \
  --main-class com.snowflake.liquidity.ScalaWAMWAL --connection snowpark-submit
```

> **Note on log noise**: Scala jobs emit `REGISTER_PENDING_SNOWPARK_SUBMIT_JOB`
> warnings at startup — this is a known internal telemetry function not available on
> demo accounts. It does not affect results (exit code 0). For the customer demo,
> navigate directly to Snowsight → Services & Jobs rather than showing raw logs.

### Verify Framework Parity

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge pytest tests/integration/ -v
```

All 13 tests must pass, including `test_all_frameworks_identical_group_lcr`.

Alternatively, run the quick SQL check:

```bash
snow sql --connection demo_nwindridge \
  -q "SELECT framework,
        ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100,1) AS lcr_pct
      FROM LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS
      GROUP BY 1 ORDER BY 1"
```

All 5 frameworks must show the same `LCR_PCT`.

---

## 8. Deploying the Streamlit App

### 8.1 Create the App Object (first time only)

```sql
CREATE OR REPLACE STREAMLIT LIQUIDITY_DEMO.STREAMLIT.LIQUIDITY_ANALYTICS
  ROOT_LOCATION = '@LIQUIDITY_DEMO.STREAMLIT.APP_STAGE'
  MAIN_FILE = 'app.py'
  QUERY_WAREHOUSE = LIQUIDITY_WH
  TITLE = 'Liquidity Analytics | Snowflake Platform Demo';
```

### 8.2 Upload App Files

```bash
snow sql --connection demo_nwindridge \
  --query "PUT file://streamlit/app.py \
           @LIQUIDITY_DEMO.STREAMLIT.APP_STAGE OVERWRITE=TRUE AUTO_COMPRESS=FALSE"

snow sql --connection demo_nwindridge \
  --query "PUT file://streamlit/environment.yml \
           @LIQUIDITY_DEMO.STREAMLIT.APP_STAGE OVERWRITE=TRUE AUTO_COMPRESS=FALSE"
```

### 8.3 Access the App

Open in Snowsight: **Projects → Streamlit → LIQUIDITY_ANALYTICS**

Or use the direct URL (replace account locator):
```
https://app.snowflake.com/<ORG>/<ACCOUNT>/#/streamlit-apps/LIQUIDITY_DEMO.STREAMLIT.LIQUIDITY_ANALYTICS
```

---

## 9. Deploying the Semantic View

The semantic view powers the **Ask Liquidity** page in the Streamlit app.

```bash
# Install uv if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

SKILL_BASE_DIR="/Applications/Snowflake CoCo.app/Contents/Resources/app/resources/snowflake/skills/cortex-code-skills/semantic-view"

cd "${SKILL_BASE_DIR}" && SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  uv run python scripts/upload_semantic_view_yaml.py \
  "$(pwd -P)/../../../../../../demos/MS/Liquidity/liquidity_demo_spec_verify_environment/semantic_view/liquidity_analytics.yaml" \
  "LIQUIDITY_DEMO.RESULTS" \
  --connection demo_nwindridge
```

Or from the repo root using the raw Snowflake API:

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python - <<'EOF'
import snowflake.connector, yaml, json, requests

conn = snowflake.connector.connect(connection_name="demo_nwindridge")
with open("semantic_view/liquidity_analytics.yaml") as f:
    model = yaml.safe_load(f)

token = conn.rest.token
host = "gf50857.eu-central-1.snowflakecomputing.com"
resp = requests.put(
    f"https://{host}/api/v2/databases/LIQUIDITY_DEMO/schemas/RESULTS/semantic-views/LIQUIDITY_ANALYTICS",
    headers={"Authorization": f'Snowflake Token="{token}"',
             "Content-Type": "application/yaml"},
    data=open("semantic_view/liquidity_analytics.yaml").read(),
)
print(resp.status_code, resp.text[:200])
EOF
```

### Verify

```bash
snow sql --connection demo_nwindridge \
  -q "SHOW SEMANTIC VIEWS IN DATABASE LIQUIDITY_DEMO"
```

Should show `LIQUIDITY_ANALYTICS` in `RESULTS` schema.

---

## 10. Running Scenarios

### Run All Pre-Built Scenarios

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/snowpark/run_scenario.py --all
```

### Run a Single Scenario

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/snowpark/run_scenario.py --scenario BASEL_STRESS
```

### Verify Results

```bash
snow sql --connection demo_nwindridge \
  -q "SELECT scenario_id,
        ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100,1) AS lcr_pct,
        IFF(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)>=1,'COMPLIANT','NON-COMPLIANT') AS status
      FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_LCR_RESULTS
      GROUP BY 1 ORDER BY lcr_pct DESC"
```

Expected:

| SCENARIO_ID | LCR_PCT | STATUS |
|-------------|---------|--------|
| BAU | 189.4 | COMPLIANT |
| RATE_SHOCK_300BP | 136.1 | COMPLIANT |
| BASEL_STRESS | 65.6 | NON-COMPLIANT |
| COMBINED_STRESS | 56.7 | NON-COMPLIANT |

---

## 11. Developer Workflow

### Creating a Dev Schema

Each developer should work in an isolated clone of Gold to avoid touching shared data:

```sql
CREATE TRANSIENT SCHEMA IF NOT EXISTS LIQUIDITY_DEMO.DEV_<YOUR_USERNAME>
  DATA_RETENTION_TIME_IN_DAYS = 0
  CLONE LIQUIDITY_DEMO.GOLD;
```

Then set:
```bash
export SNOWFLAKE_SCHEMA=DEV_<YOUR_USERNAME>
```

### Feature Branch Workflow

```bash
git checkout dev
git pull
git checkout -b feature/my-change
# ... make changes ...
pytest tests/unit/ -v                                      # must pass locally
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge pytest tests/integration/ -v  # must pass
git add . && git commit -m "feat(scope): description"
git push -u origin feature/my-change
# Open PR targeting dev
```

See `docs/devops_playbook.md` for full branching rules, commit conventions, and PR checklist.

---

## 12. File-Based Workflows for Strats and Quants

The demo supports reading calculation inputs from CSV files on a Snowflake stage,
rather than tables. This mirrors how Strats/Quants teams typically work — they
receive flat files from risk systems and run their own calculation engines on them.

### Available Gold-Equivalent CSV Files

After running the data generation, Gold-equivalent CSVs exist on stage:

```
@LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/gold/
├── lcr_inputs.csv
├── nsfr_inputs.csv
├── traditional_ratio_inputs.csv
└── wam_wal_inputs.csv
```

### Reading from Files vs Tables

All 5 framework scripts support a `--mode file` flag (or `DATA_MODE = 'FILE'` env var):

```bash
# Table mode (default — reads from Gold Dynamic Tables)
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python notebooks/snowpark/lcr_calculation_snowpark.py

# File mode (reads from stage CSV)
DATA_MODE=file SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/snowpark/lcr_calculation_snowpark.py
```

Results are tagged with `DATA_MODE = 'FILE'` or `'TABLE'` in the Results tables,
so you can compare both in the Framework Comparison page.

### Scenario Files

Stress scenario CSV files are also generated in file mode:

```bash
# Creates scenario-adjusted CSVs at @stage/scenarios/BASEL_STRESS/lcr_inputs.csv
DATA_MODE=file SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/snowpark/run_scenario.py --scenario BASEL_STRESS
```

---

## 13. Suggested Demo Flow

**Total time: 25–30 minutes**

### Opening (2 min)

> *"Today I want to show you that Snowflake can run your existing PySpark and Scala Spark
> liquidity calculations — the same code, no rewrites — and do it with zero data movement,
> five framework choices, and built-in AI analytics."*

Navigate to: **Snowsight → Projects → Streamlit → LIQUIDITY_ANALYTICS**

### 1. Overview Page (3 min)

- Show the group LCR (189.4%) and NSFR (160.4%) headline metrics
- Point out the entity-level breakdown — ENTITY_04/EUR at 24% is a real compliance concern
- *"This is a representative $500B balance sheet. All data lives in Snowflake."*

### 2. Framework Comparison Page (5 min)

- Select LCR from the dropdown
- Show all 5 frameworks produce **exactly the same result** — 189.4%
- *"This is the proof point. We ran PySpark, Scala Spark, Polars, Modin, and Snowpark.
  All 5 agree to one decimal place. Your existing code runs here unchanged."*
- Show execution times — Snowpark fastest (~18s), PySpark ~40s

### 3. Scenario Analysis Page (5 min)

- Select **Basel Stress** scenario
- *"This is what regulators care about — what happens to your LCR under a stress event?"*
- Show LCR drops from 189.4% → 65.6% — a regulatory breach
- *"We ran this in under 3 seconds using Zero-Copy Clone. No data was duplicated.
  On Databricks, this would require copying your data out of Snowflake first."*

### 4. Regulatory Dashboard Page (3 min)

- Walk through HQLA composition — 82% L1, 14% L2A, 3.4% L2B
- Show the LCR gauge clearly above 100%
- *"This is the executive view. Your Head of Liquidity sees this every morning."*

### 5. Ask Liquidity Page (5 min)

- Click **"Are we compliant with both LCR and NSFR?"**
- Show the result: LCR 189.4% ✓, NSFR 160.4% ✓
- Click **"Show me the impact of the Basel Stress scenario on LCR"**
- *"That's natural language — no SQL, no BI tool configuration. Powered by Cortex Analyst."*
- Ask a freeform question: *"Which entity has the greatest outflow exposure?"*

### 6. Code Portability Close (3 min)

Back in Snowsight, show:
- **Monitoring → Services & Jobs** — find the Scala Spark job
- *"This is your Scala code. The same JAR that would run on Databricks submitted here.
  The data never moved. There's no egress bill."*

### Wrap-up (2 min)

> *"Five frameworks. Identical results. Zero data movement. Instant scenario isolation.
> And natural language analytics on top. Everything you get from Databricks, without
> the complexity of managing a separate compute platform."*

---

## 14. Troubleshooting

### Dynamic Tables not refreshing

```sql
-- Check for errors
SELECT name, state, error_message
FROM LIQUIDITY_DEMO.INFORMATION_SCHEMA.DYNAMIC_TABLES
WHERE error_message IS NOT NULL;

-- Manual refresh
ALTER DYNAMIC TABLE LIQUIDITY_DEMO.SILVER.ENRICHED_SECURITIES REFRESH;
```

### LCR result is not 189.4%

The LCR is sensitive to the calibration. If you regenerated data and see a different value:

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python data/generators/final_calibration.py
snow sql -f sql/05_fix_calibration.sql --connection demo_nwindridge
# Wait 5 min for Gold DTs to refresh, then re-run Snowpark
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python notebooks/snowpark/lcr_calculation_snowpark.py
```

### PySpark: `Connection spark-connect not found`

Ensure `~/.snowflake/connections.toml` has a `[spark-connect]` block.
See Section 3.2 above.

### Scala build fails: `snowpark-connect-java-client not found`

The JAR must be in `notebooks/scala/lib/`:

```bash
curl -L -o notebooks/scala/lib/snowpark-connect-java-client_2.12-1.0.0.jar \
  "https://repo1.maven.org/maven2/com/snowflake/snowpark-connect-java-client_2.12/1.0.0/snowpark-connect-java-client_2.12-1.0.0.jar"
```

Then rebuild: `cd notebooks/scala && sbt clean assembly`

### Scala jobs emit `REGISTER_PENDING_SNOWPARK_SUBMIT_JOB` warnings

This is expected on demo accounts — an internal telemetry function is unavailable.
The job completes successfully (exit code 0). Filter logs with:
```bash
2>&1 | grep -v "REGISTER_PENDING\|Failed to call REGISTER"
```

For the customer demo, show **Snowsight → Monitoring → Services & Jobs** instead of raw CLI output.

### Streamlit app shows blank page

Force a refresh of the app:
```bash
# Re-upload app.py to force Streamlit to reload
snow sql --connection demo_nwindridge \
  --query "PUT file://streamlit/app.py @LIQUIDITY_DEMO.STREAMLIT.APP_STAGE OVERWRITE=TRUE AUTO_COMPRESS=FALSE"
```

### `Ask Liquidity` page returns "I cannot answer this question"

The question likely references a column or table not yet in the semantic view.
Check `semantic_view/liquidity_analytics.yaml` to confirm the relevant table and columns
are defined. Redeploy with Section 9 above after editing the YAML.

### PAT token expired

Generate a new PAT in Snowsight (Profile → Programmatic Access Tokens) and update
all three `[connection]` blocks in `~/.snowflake/connections.toml`.
Current token expires: **2026-09-23**.

---

## Appendix: Full Object Inventory

```sql
-- Count all objects in LIQUIDITY_DEMO
SELECT table_schema, table_type, COUNT(*) AS object_count
FROM LIQUIDITY_DEMO.INFORMATION_SCHEMA.TABLES
GROUP BY 1, 2 ORDER BY 1, 2;
```

Expected output:

| SCHEMA | TYPE | COUNT |
|--------|------|-------|
| BRONZE | BASE TABLE | 38 |
| GOLD | BASE TABLE (Dynamic) | 10 |
| RESULTS | BASE TABLE | 4 |
| SCENARIOS | BASE TABLE | 3 |
| SCENARIOS | VIEW | 2 |
| SILVER | BASE TABLE (Dynamic) | 8 |
| STREAMLIT | — | 1 app |
