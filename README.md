# Liquidity Analytics Demo
### Snowflake Platform — Morgan Stanley ISG Proof of Concept

A comprehensive investment bank liquidity analytics platform demonstrating that
PySpark and Scala Spark code runs **identically on Snowflake** via Spark Connect,
with **zero data movement** — the core proof point against Databricks.

---

## What This Demo Proves

| Claim | Evidence |
|-------|---------|
| Code portability | Identical PySpark + Scala Spark code runs on Snowflake via Spark Connect |
| Framework flexibility | 5 compute frameworks (PySpark, Scala Spark, Polars, Modin, Snowpark) all produce identical LCR/NSFR results |
| Zero data movement | Data never leaves Snowflake — no egress, no stale copies, no sync lag |
| Scenario isolation | Zero-Copy Clone scenario engine creates instant stress test environments with minimal storage cost |
| AI-ready | Natural language liquidity queries via Cortex Analyst semantic view |

---

## Live Demo

- **Streamlit App**: `https://app.snowflake.com/SFSEEUROPE/demo_nwindridge/#/streamlit-apps/LIQUIDITY_DEMO.STREAMLIT.LIQUIDITY_ANALYTICS`
- **Account**: `gf50857.eu-central-1` (demo_nwindridge)
- **Database**: `LIQUIDITY_DEMO`

---

## Architecture

```
Bronze (38 tables, 1.3M rows)
  └── Silver (8 Dynamic Tables, 5 min lag)   — enriched, joined, classified
        └── Gold (10 Dynamic Tables, 15 min lag)  — aggregated, calc-ready
              └── Results (4 tables)          — LCR, NSFR, Ratios, WAM/WAL
              └── Scenarios (ZCC schemas)     — SCN_BASEL_STRESS, SCN_RATE_SHOCK_300BP, …

Compute Layer (5 frameworks, all read from Gold, all write to Results):
  PySpark (Spark Connect)  │  Scala Spark (snowpark-submit JAR)
  Polars                   │  Modin Pandas
                Snowpark Python

Intelligence:
  Semantic View: LIQUIDITY_DEMO.RESULTS.LIQUIDITY_ANALYTICS
  Streamlit app: 6 pages including "Ask Liquidity" (Cortex Analyst chat)
```

---

## Key Results

| Metric | Value | Regulatory Min | Status |
|--------|-------|---------------|--------|
| Group LCR | **189.4%** | 100% | ✅ Compliant |
| Group NSFR | **160.4%** | 100% | ✅ Compliant |
| Basel Stress LCR | **65.6%** | 100% | ❌ Breach (stress scenario) |
| Combined Stress LCR | **56.7%** | 100% | ❌ Breach (worst case) |
| Framework parity | **5/5 identical** | — | ✅ Proven |

---

## Documentation

| Document | Description |
|----------|-------------|
| [docs/setup_guide.md](docs/setup_guide.md) | **Full setup guide** — reproduce the demo end-to-end from scratch (~45 min) |
| [docs/architecture.md](docs/architecture.md) | Medallion architecture, object inventory, data flow timings |
| [docs/calculations.md](docs/calculations.md) | Basel III LCR/NSFR/Ratios/WAM/WAL formula reference |
| [docs/scenario_guide.md](docs/scenario_guide.md) | Zero-Copy Clone scenario design, pre-built scenarios, add-your-own |
| [docs/devops_playbook.md](docs/devops_playbook.md) | Branching, CI/CD, environments, PR checklist, rollback |
| [docs/git_integration_setup.md](docs/git_integration_setup.md) | Snowflake native Git Integration (repo object, auto-sync) |

---

## Quick Start

### Prerequisites

- Snowflake account with ACCOUNTADMIN
- Python 3.11 (conda env `SFsql` recommended)
- Java 11+ (for Scala Spark)
- Snowflake CLI (`pip install snowflake-cli-labs`)

### 1. Clone and configure

```bash
git clone https://github.com/<org>/liquidity-demo.git
cd liquidity-demo

# Add to ~/.snowflake/connections.toml:
# [demo_nwindridge]
# account = "gf50857.eu-central-1"
# user = "nwindridge"
# authenticator = "PROGRAMMATIC_ACCESS_TOKEN"
# token = "<your-PAT>"
# role = "ACCOUNTADMIN"
# warehouse = "COMPUTE_WH"
```

### 2. Deploy the schema

```bash
snow sql -f sql/02_bronze_ddl.sql --connection demo_nwindridge
snow sql -f sql/03_silver_dynamic_tables.sql --connection demo_nwindridge
snow sql -f sql/04_gold_dynamic_tables.sql --connection demo_nwindridge
snow sql -f sql/04b_gold_remaining.sql --connection demo_nwindridge
snow sql -f sql/07_results_schema.sql --connection demo_nwindridge
snow sql -f sql/09c_scenario_proc_v2.sql --connection demo_nwindridge
snow sql -f sql/10_scenario_results_tables.sql --connection demo_nwindridge
```

### 3. Generate and ingest data

```bash
conda activate SFsql
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python data/generators/generate_bronze_data.py
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python data/generators/ingest_bronze.py
```

### 4. Run calculations

```bash
# Snowpark (fastest, no extra setup)
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python notebooks/snowpark/lcr_calculation_snowpark.py
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python notebooks/snowpark/nsfr_ratios_wamwal_snowpark.py

# PySpark via Spark Connect
SNOWFLAKE_CONNECTION_NAME=spark-connect python notebooks/pyspark/lcr_calculation_pyspark.py

# Polars
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python notebooks/polars/lcr_calculation_polars.py

# Modin
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python notebooks/modin/lcr_calculation_modin.py
```

### 5. Build and deploy Scala JAR

```bash
cd notebooks/scala
sbt clean assembly
snow sql \
  --query "PUT file://target/scala-2.12/liquidity-calcs-scala.jar @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE" \
  --connection demo_nwindridge
```

### 6. Run stress scenarios

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python notebooks/snowpark/run_scenario.py --all
```

### 7. Deploy Streamlit app

```bash
snow sql \
  --query "PUT file://streamlit/app.py @LIQUIDITY_DEMO.STREAMLIT.APP_STAGE OVERWRITE=TRUE AUTO_COMPRESS=FALSE" \
  --connection demo_nwindridge
snow sql \
  --query "PUT file://streamlit/environment.yml @LIQUIDITY_DEMO.STREAMLIT.APP_STAGE OVERWRITE=TRUE AUTO_COMPRESS=FALSE" \
  --connection demo_nwindridge
```

### 8. Run tests

```bash
# Unit tests (no Snowflake needed)
pytest tests/unit/ -v

# Integration tests (requires live connection)
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge pytest tests/integration/ -v
```

---

## Repository Structure

```
├── .github/workflows/      # CI/CD pipeline (GitHub Actions)
├── data/generators/        # Synthetic data generation scripts
├── docs/                   # Playbooks, demo script, architecture
├── notebooks/
│   ├── pyspark/            # PySpark Spark Connect calculations
│   ├── scala/              # Scala Spark SBT project
│   ├── polars/             # Polars calculations
│   ├── modin/              # Modin Pandas calculations
│   └── snowpark/           # Snowpark calculations + scenario runner
├── semantic_view/          # Cortex Analyst YAML
├── sql/                    # DDL and DML scripts
├── streamlit/              # 6-page SiS application
└── tests/                  # Unit (19) + Integration (13) tests
```

---

## DevOps

See [`docs/devops_playbook.md`](docs/devops_playbook.md) for:
- Branching strategy and PR process
- CI/CD pipeline breakdown
- Environment management (DEV / PROD)
- Rollback procedures

See [`docs/git_integration_setup.md`](docs/git_integration_setup.md) for
connecting this repo directly to Snowflake via native Git Integration.

---

## Connections Required

| Connection name | Purpose | Warehouse |
|----------------|---------|-----------|
| `demo_nwindridge` | All Python frameworks, tests, deployments | COMPUTE_WH |
| `spark-connect` | PySpark via Spark Connect | LIQUIDITY_WH |
| `snowpark-submit` | Scala Spark via snowpark-submit | LIQUIDITY_WH |

All connections use PAT authentication (`PROGRAMMATIC_ACCESS_TOKEN`).
PAT expires **2026-09-23** — rotate before the MS demo.
