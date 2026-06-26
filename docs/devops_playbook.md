# DevOps Playbook — Liquidity Analytics Demo

## Overview

This playbook defines the development workflow, CI/CD pipeline, branching strategy,
and ways of working for the Liquidity Analytics Demo project.

---

## 1. Repository Structure

```
liquidity-demo/
├── .github/
│   └── workflows/
│       └── liquidity-demo-ci.yml     # CI/CD pipeline
├── data/
│   ├── generators/                   # Synthetic data generation scripts
│   │   ├── generate_bronze_data.py
│   │   ├── calibrate_lcr.py
│   │   └── ingest_bronze.py
│   └── samples/                      # Small sample CSVs for quick-start (git-tracked)
├── docs/
│   ├── devops_playbook.md            # This file
│   ├── git_integration_setup.md      # Snowflake Git Integration guide
│   ├── demo_script.md                # Live demo talking points (SPEC 9.3)
│   ├── snowflake_vs_databricks.md    # Competitive comparison (SPEC 9.4)
│   └── architecture.md              # Architecture diagrams
├── notebooks/
│   ├── pyspark/                      # PySpark Spark Connect notebooks
│   ├── scala/                        # Scala Spark (SBT project + JAR)
│   ├── polars/                       # Polars notebooks
│   ├── modin/                        # Modin Pandas notebooks
│   └── snowpark/                     # Snowpark Python notebooks
├── semantic_view/
│   └── liquidity_analytics.yaml     # Cortex Analyst semantic view
├── sql/                              # All DDL/DML scripts (symlinked from spec_1_data_generation/sql)
│   ├── 02_bronze_ddl.sql
│   ├── 03_silver_dynamic_tables.sql
│   ├── 04_gold_dynamic_tables.sql
│   ├── 07_results_schema.sql
│   ├── 09c_scenario_proc_v2.sql
│   └── 10_scenario_results_tables.sql
├── streamlit/
│   ├── app.py                        # Main SiS application (6 pages)
│   └── environment.yml               # Pinned package versions
├── tests/
│   ├── unit/                         # Pure Python formula tests (no Snowflake)
│   └── integration/                  # End-to-end tests against live Snowflake
├── .gitignore
└── README.md
```

---

## 2. Branch Strategy

```
main  ←─── protected; auto-deploys to Snowflake on merge
  │
  ├── dev  ←── shared integration branch; auto-deploys to DEV schema
  │     │
  │     └── feature/xxx  ←── developer branches; PR → dev
  │
  └── hotfix/xxx  ←── urgent fixes direct to main (with review)
```

### Rules

| Branch | Protection | Deploys to | Requires |
|--------|-----------|------------|---------|
| `main` | ✅ Protected | Snowflake PROD | 1 approval + all CI checks |
| `dev` | ✅ Protected | Snowflake DEV schema | All CI checks |
| `feature/*` | ❌ Open | Nothing (local only) | — |
| `hotfix/*` | ❌ Open | Nothing | PR direct to main |

### Naming Conventions

```
feature/spec-8-devops
feature/add-scenario-ui
hotfix/fix-lcr-inflow-cap
```

---

## 3. Environments

| Environment | Schema / Database | Purpose | Access |
|-------------|-------------------|---------|--------|
| **Local** | Developer's own Snowflake schema `DEV_<USER>` | Personal development, quick iteration | Developer only |
| **DEV** | `LIQUIDITY_DEMO` on `gf50857.eu-central-1` | Shared integration testing | SE team |
| **PROD** | `LIQUIDITY_DEMO` on `gf50857.eu-central-1` | Live customer demo | SE lead only |

> **Note:** For this demo project, DEV and PROD share the same Snowflake account but use
> different warehouses (`COMPUTE_WH` for dev work, `LIQUIDITY_WH` for demo runs).
> A future multi-account setup would use separate accounts.

### Schema per Developer (Local Development)

Each developer creates their own isolated schema to avoid collisions:

```sql
CREATE SCHEMA IF NOT EXISTS LIQUIDITY_DEMO.DEV_NWINDRIDGE CLONE LIQUIDITY_DEMO.GOLD;
```

Use the `SNOWFLAKE_SCHEMA` environment variable to point notebooks at your dev schema
rather than the shared GOLD schema.

---

## 4. Local Development Workflow

### Prerequisites

```bash
# 1. Clone the repo
git clone https://github.com/<org>/liquidity-demo.git
cd liquidity-demo

# 2. Set up Python environment
conda create -n liquidity python=3.11
conda activate liquidity
pip install snowflake-connector-python snowflake-snowpark-python \
    polars modin[ray] ray pandas pytest

# 3. Authenticate to Snowflake (PAT — no browser popup)
# Add to ~/.snowflake/connections.toml — see README for template

# 4. Create your dev schema (one-time)
snow sql --connection demo_nwindridge \
  -q "CREATE SCHEMA IF NOT EXISTS LIQUIDITY_DEMO.DEV_$(whoami | tr '[:lower:]' '[:upper:]') CLONE LIQUIDITY_DEMO.GOLD"
```

### Daily Workflow

```bash
# 1. Pull latest
git checkout dev && git pull

# 2. Create feature branch
git checkout -b feature/my-change

# 3. Make changes, test locally
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python notebooks/snowpark/lcr_calculation_snowpark.py

# 4. Run unit tests
pytest tests/unit/ -v

# 5. Commit (conventional commits)
git add .
git commit -m "feat: add Basel IV scenario parameters"

# 6. Push and open PR → dev
git push -u origin feature/my-change
# Open PR on GitHub targeting dev branch
```

---

## 5. Commit Conventions

Format: `<type>(<scope>): <short description>`

| Type | When to use |
|------|-------------|
| `feat` | New feature or calculation |
| `fix` | Bug fix |
| `refactor` | Code restructure without behaviour change |
| `test` | Adding or updating tests |
| `docs` | Documentation only |
| `ci` | CI/CD pipeline changes |
| `sql` | SQL DDL/DML changes |
| `data` | Data generation / calibration changes |

Examples:
```
feat(scenario): add COMBINED_STRESS scenario parameters
fix(polars): lowercase column names after Arrow fetch
sql(gold): add OUTFLOWS_BY_CATEGORY dynamic table
docs(devops): add branching strategy guide
ci: add Scala JAR build to GitHub Actions
```

---

## 6. CI/CD Pipeline

The pipeline in `.github/workflows/liquidity-demo-ci.yml` runs 5 jobs:

```
PR opened / push to dev or main
           │
    ┌──────┴───────────────────┐
    │                          │
validate-sql             unit-tests
(sqlfluff lint)         (pytest tests/unit/)
    │                          │
    └──────────┬───────────────┘
               │
       integration-tests          build-scala
       (pytest tests/integration/) (sbt assembly)
               │                          │
               └──────────┬───────────────┘
                           │ (main only)
                        deploy
                  (SQL + JAR + Streamlit + semantic view)
```

### Adding GitHub Secrets

Go to **Settings → Secrets and variables → Actions** and add:

| Secret | Value |
|--------|-------|
| `SNOWFLAKE_USER` | `nwindridge` |
| `SNOWFLAKE_PAT` | Your PAT token (expires 2026-09-23) |

### Deployment Protection

The `deploy` job uses the `production` GitHub Environment, which requires
manual approval from the SE lead before deploying to the live demo account.
Configure this under **Settings → Environments → production**.

---

## 7. Artifact Management

| Artifact | Location | Versioned by |
|----------|----------|-------------|
| Scala fat JAR | `@LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/` | Git tag + CI upload |
| Bronze CSVs | `@LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/` | Re-generated from scripts |
| Semantic view YAML | `semantic_view/liquidity_analytics.yaml` | Git |
| Streamlit app | `@LIQUIDITY_DEMO.STREAMLIT.APP_STAGE` | CI upload on merge to main |
| Snowpark JAR client | `notebooks/scala/lib/` | Git (small; unmanaged dep) |

---

## 8. Testing Strategy

### Unit Tests (`tests/unit/`)

Test calculation logic in pure Python with no Snowflake dependency.
Each test provides known inputs and asserts the correct regulatory output.

```python
# tests/unit/test_lcr_formula.py
def test_lcr_with_inflow_cap():
    hqla = 100.0
    outflows = 80.0
    inflows = 70.0  # exceeds 75% cap (60.0), so capped
    nco = outflows - min(inflows, 0.75 * outflows)  # 80 - 60 = 20
    lcr = hqla / nco  # 5.0
    assert round(lcr, 1) == 5.0

def test_lcr_compliant_threshold():
    assert (150.0 / 100.0) >= 1.0   # 150% > 100% minimum
    assert (85.0 / 100.0) < 1.0     # 85% < 100% minimum — non-compliant
```

### Integration Tests (`tests/integration/`)

Connect to Snowflake and verify end-to-end pipeline correctness:

```python
# tests/integration/test_framework_parity.py
def test_all_frameworks_identical_lcr():
    """All 5 frameworks must produce the same group LCR to 1 decimal place."""
    conn = snowflake.connector.connect(connection_name="demo_nwindridge")
    cur = conn.cursor()
    cur.execute("""
        SELECT framework,
               ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100, 1) AS lcr
        FROM LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS
        GROUP BY 1
    """)
    results = {row[0]: row[1] for row in cur.fetchall()}
    lcr_values = list(results.values())
    assert len(set(lcr_values)) == 1, f"Framework LCR mismatch: {results}"
```

### Regression Guard

The integration test suite acts as a regression guard — any change to the
calculation logic or data pipeline that shifts LCR/NSFR by more than 0.1%
will fail the CI checks and block deployment.

---

## 9. Rollback Strategy

| Layer | Rollback method |
|-------|----------------|
| SQL DDL | `git revert` + re-run deploy job |
| Streamlit app | Re-upload previous `app.py` from git history |
| Data / Bronze tables | Snowflake Time Travel (`AT TIMESTAMP =>`) |
| Semantic view | Re-upload previous YAML from git history |
| Scala JAR | Re-upload previous JAR artifact from GitHub Actions |
| Dynamic Tables (Silver/Gold) | Automatic refresh from Bronze — no manual rollback needed |

---

## 10. Pull Request Checklist

Before merging any PR, verify:

- [ ] All CI checks pass (SQL lint, unit tests, integration tests, Scala build)
- [ ] PR description explains the change and links to the spec number (e.g. `SPEC 8.0`)
- [ ] No credentials, tokens, or `.env` files added to the commit
- [ ] Unit tests added or updated for any calculation logic change
- [ ] `docs/` updated if architecture or workflow changed
- [ ] Reviewed by at least one other SE before merging to `main`
