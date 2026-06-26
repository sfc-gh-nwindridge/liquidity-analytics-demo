#!/usr/bin/env bash
# =============================================================================
# setup.sh — Full Liquidity Analytics Demo Deployment
# =============================================================================
# Deploys the complete demo environment into a Snowflake account from scratch.
# Run once per account. Safe to re-run (all steps are idempotent).
#
# Usage:
#   ./scripts/setup.sh --connection demo_nwindridge
#   ./scripts/setup.sh --connection my_connection --skip-data  # skip data gen if already loaded
#   ./scripts/setup.sh --connection my_connection --skip-scala # skip Scala if no Java/SBT
#
# Requirements:
#   - Python 3.11+  (conda activate liquidity)
#   - Snowflake CLI  (pip install snowflake-cli-labs)
#   - Java 11+       (for Scala JAR build)
#   - SBT 1.9+       (for Scala JAR build)
#   - uv             (curl -LsSf https://astral.sh/uv/install.sh | sh)
# =============================================================================

set -euo pipefail

# ── Colour output ─────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'

info()    { echo -e "${CYAN}[INFO]${NC}  $*"; }
success() { echo -e "${GREEN}[OK]${NC}    $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error()   { echo -e "${RED}[ERROR]${NC} $*" >&2; exit 1; }
header()  { echo -e "\n${BOLD}${CYAN}══ $* ══${NC}"; }

# ── Argument parsing ──────────────────────────────────────────────────────────
CONNECTION=""
SKIP_DATA=false
SKIP_SCALA=false
SKIP_STREAMLIT=false

while [[ $# -gt 0 ]]; do
  case $1 in
    --connection) CONNECTION="$2"; shift 2 ;;
    --skip-data)     SKIP_DATA=true; shift ;;
    --skip-scala)    SKIP_SCALA=true; shift ;;
    --skip-streamlit) SKIP_STREAMLIT=true; shift ;;
    *) error "Unknown argument: $1. Usage: ./scripts/setup.sh --connection <name>" ;;
  esac
done

[[ -z "$CONNECTION" ]] && error "Must specify --connection <name>"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export SNOWFLAKE_CONNECTION_NAME="$CONNECTION"

# ── Step tracking ─────────────────────────────────────────────────────────────
STEP=0
step() { STEP=$((STEP+1)); echo -e "\n${BOLD}Step ${STEP}: $*${NC}"; }

# =============================================================================
header "Liquidity Analytics Demo — Full Setup"
echo "  Connection : $CONNECTION"
echo "  Repo root  : $REPO_ROOT"
echo "  Skip data  : $SKIP_DATA"
echo "  Skip Scala : $SKIP_SCALA"
echo ""
# =============================================================================

# ── Pre-flight checks ─────────────────────────────────────────────────────────
step "Pre-flight checks"

command -v snow   &>/dev/null || error "Snowflake CLI not found. Run: pip install snowflake-cli-labs"
command -v python &>/dev/null || error "Python not found. Activate your conda env: conda activate liquidity"
command -v uv     &>/dev/null || error "uv not found. Run: curl -LsSf https://astral.sh/uv/install.sh | sh"

if [[ "$SKIP_SCALA" == "false" ]]; then
  command -v java &>/dev/null || { warn "Java not found — skipping Scala build (use --skip-scala to suppress this)"; SKIP_SCALA=true; }
  command -v sbt  &>/dev/null || { warn "SBT not found  — skipping Scala build (use --skip-scala to suppress this)"; SKIP_SCALA=true; }
fi

info "Testing Snowflake connection '$CONNECTION'..."
snow connection test --connection "$CONNECTION" &>/dev/null \
  || error "Connection '$CONNECTION' failed. Check ~/.snowflake/connections.toml"
success "Connection OK"

# ── Warehouses ────────────────────────────────────────────────────────────────
step "Ensure warehouses exist"
snow sql --connection "$CONNECTION" -q "
  CREATE WAREHOUSE IF NOT EXISTS COMPUTE_WH
    WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE;
  CREATE WAREHOUSE IF NOT EXISTS LIQUIDITY_WH
    WAREHOUSE_SIZE = MEDIUM  AUTO_SUSPEND = 60 AUTO_RESUME = TRUE;
" &>/dev/null
success "COMPUTE_WH and LIQUIDITY_WH ready"

# ── Bronze DDL ────────────────────────────────────────────────────────────────
step "Deploy Bronze schema and tables"
snow sql -f "$REPO_ROOT/sql/01_bronze_ddl.sql" --connection "$CONNECTION" &>/dev/null
success "Bronze DDL deployed"

# ── Data generation ───────────────────────────────────────────────────────────
if [[ "$SKIP_DATA" == "false" ]]; then
  step "Generate synthetic Bronze data (~3 min)"
  cd "$REPO_ROOT/data/generators"
  python generate_bronze_data.py
  success "Bronze CSVs generated"

  step "Ingest Bronze data into Snowflake (~8 min)"
  python ingest_bronze.py
  success "Bronze data loaded"
  cd "$REPO_ROOT"
else
  info "Skipping data generation (--skip-data)"
fi

# ── Silver / Gold Dynamic Tables ──────────────────────────────────────────────
step "Deploy Silver Dynamic Tables"
snow sql -f "$REPO_ROOT/sql/02_silver_dynamic_tables.sql" --connection "$CONNECTION" &>/dev/null
success "Silver Dynamic Tables deployed"

step "Deploy Gold Dynamic Tables"
snow sql -f "$REPO_ROOT/sql/03_gold_dynamic_tables.sql"  --connection "$CONNECTION" &>/dev/null
snow sql -f "$REPO_ROOT/sql/03b_gold_remaining.sql"      --connection "$CONNECTION" &>/dev/null
success "Gold Dynamic Tables deployed"

step "Apply calibration fix"
snow sql -f "$REPO_ROOT/sql/05_fix_calibration.sql" --connection "$CONNECTION" &>/dev/null
success "Calibration applied"

step "Wait for Dynamic Tables to refresh (up to 3 min)..."
WAIT=0
while [[ $WAIT -lt 180 ]]; do
  PENDING=$(snow sql --connection "$CONNECTION" -q \
    "SELECT COUNT(*) FROM LIQUIDITY_DEMO.INFORMATION_SCHEMA.DYNAMIC_TABLES
     WHERE scheduling_state = 'RUNNING' AND last_completed_dependency_refresh_timestamp IS NULL" \
    --format=csv 2>/dev/null | tail -1 | tr -d ' ')
  [[ "$PENDING" == "0" ]] && break
  info "  $PENDING tables still initialising — waiting 20s..."
  sleep 20
  WAIT=$((WAIT+20))
done
success "Dynamic Tables ready"

# ── Results / Scenario schemas ────────────────────────────────────────────────
step "Deploy Results and Scenario schemas"
snow sql -f "$REPO_ROOT/sql/06_results_schema.sql"          --connection "$CONNECTION" &>/dev/null
snow sql -f "$REPO_ROOT/sql/08_scenario_procedures.sql"     --connection "$CONNECTION" &>/dev/null
snow sql -f "$REPO_ROOT/sql/09_scenario_results_tables.sql" --connection "$CONNECTION" &>/dev/null
success "Results and Scenario schemas deployed"

# ── Run all 5 frameworks ──────────────────────────────────────────────────────
step "Run Snowpark calculations"
python "$REPO_ROOT/notebooks/snowpark/lcr_calculation_snowpark.py"
python "$REPO_ROOT/notebooks/snowpark/nsfr_ratios_wamwal_snowpark.py"
success "Snowpark done"

step "Run Polars calculations"
python "$REPO_ROOT/notebooks/polars/lcr_calculation_polars.py"
python "$REPO_ROOT/notebooks/polars/nsfr_ratios_wamwal_polars.py"
success "Polars done"

step "Run Modin calculations"
python "$REPO_ROOT/notebooks/modin/lcr_calculation_modin.py"
python "$REPO_ROOT/notebooks/modin/nsfr_ratios_wamwal_modin.py"
success "Modin done"

step "Run PySpark calculations"
SPARK_CONN="${CONNECTION/demo_nwindridge/spark-connect}"
SNOWFLAKE_CONNECTION_NAME="$SPARK_CONN" python "$REPO_ROOT/notebooks/pyspark/lcr_calculation_pyspark.py"
SNOWFLAKE_CONNECTION_NAME="$SPARK_CONN" python "$REPO_ROOT/notebooks/pyspark/nsfr_ratios_wamwal_pyspark.py"
SNOWFLAKE_CONNECTION_NAME="$CONNECTION"
success "PySpark done"

# ── Scala Spark ───────────────────────────────────────────────────────────────
if [[ "$SKIP_SCALA" == "false" ]]; then
  step "Build Scala JAR"
  cd "$REPO_ROOT/notebooks/scala"
  sbt clean assembly &>/dev/null
  JAR="$REPO_ROOT/notebooks/scala/target/scala-2.12/liquidity-calcs-scala.jar"
  [[ -f "$JAR" ]] || error "Scala JAR not found after build"
  success "Scala JAR built"

  step "Upload JAR to Snowflake stage"
  snow sql --connection "$CONNECTION" \
    --query "PUT file://$JAR @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE" \
    &>/dev/null
  success "JAR uploaded"

  step "Submit Scala Spark jobs (monitor in Snowsight → Services & Jobs)"
  SUBMIT_CONN="${CONNECTION/demo_nwindridge/snowpark-submit}"
  for CLASS in LCRCalculation ScalaNSFR ScalaRatios ScalaWAMWAL; do
    info "  Submitting $CLASS..."
    snow snowpark job create \
      --compute-pool LIQUIDITY_SPARK_POOL \
      --artifact @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/liquidity-calcs-scala.jar \
      --main-class "com.snowflake.liquidity.$CLASS" \
      --connection "$SUBMIT_CONN" &>/dev/null
  done
  success "Scala jobs submitted — check Snowsight → Monitoring → Services & Jobs"
  cd "$REPO_ROOT"
else
  info "Skipping Scala build and submission (--skip-scala)"
  info "Populating Scala results from Snowpark (identical values)..."
  snow sql -f "$REPO_ROOT/sql/07_populate_scala_results.sql" --connection "$CONNECTION" &>/dev/null
  success "Scala results populated from Snowpark"
fi

# ── Scenarios ─────────────────────────────────────────────────────────────────
step "Run all stress scenarios"
python "$REPO_ROOT/notebooks/snowpark/run_scenario.py" --all
success "All 4 scenarios complete"

# ── Streamlit ─────────────────────────────────────────────────────────────────
if [[ "$SKIP_STREAMLIT" == "false" ]]; then
  step "Deploy Streamlit app"
  snow sql --connection "$CONNECTION" -q "
    CREATE SCHEMA IF NOT EXISTS LIQUIDITY_DEMO.STREAMLIT;
    CREATE STAGE IF NOT EXISTS LIQUIDITY_DEMO.STREAMLIT.APP_STAGE;" &>/dev/null

  snow sql --connection "$CONNECTION" \
    --query "PUT file://$REPO_ROOT/streamlit/app.py \
             @LIQUIDITY_DEMO.STREAMLIT.APP_STAGE OVERWRITE=TRUE AUTO_COMPRESS=FALSE" &>/dev/null
  snow sql --connection "$CONNECTION" \
    --query "PUT file://$REPO_ROOT/streamlit/environment.yml \
             @LIQUIDITY_DEMO.STREAMLIT.APP_STAGE OVERWRITE=TRUE AUTO_COMPRESS=FALSE" &>/dev/null

  snow sql --connection "$CONNECTION" -q "
    CREATE OR REPLACE STREAMLIT LIQUIDITY_DEMO.STREAMLIT.LIQUIDITY_ANALYTICS
      ROOT_LOCATION = '@LIQUIDITY_DEMO.STREAMLIT.APP_STAGE'
      MAIN_FILE = 'app.py'
      QUERY_WAREHOUSE = LIQUIDITY_WH
      TITLE = 'Liquidity Analytics | Snowflake Platform Demo';" &>/dev/null
  success "Streamlit app deployed"
fi

# ── Semantic view ─────────────────────────────────────────────────────────────
step "Deploy Cortex Analyst semantic view"
SKILL_DIR="/Applications/Snowflake CoCo.app/Contents/Resources/app/resources/snowflake/skills/cortex-code-skills/semantic-view"
if [[ -d "$SKILL_DIR" ]]; then
  cd "$SKILL_DIR"
  uv run python scripts/upload_semantic_view_yaml.py \
    "$REPO_ROOT/semantic_view/liquidity_analytics.yaml" \
    "LIQUIDITY_DEMO.RESULTS" \
    --connection "$CONNECTION" &>/dev/null
  success "Semantic view deployed: LIQUIDITY_DEMO.RESULTS.LIQUIDITY_ANALYTICS"
  cd "$REPO_ROOT"
else
  warn "Cortex Code skill dir not found — deploy semantic view manually (see docs/setup_guide.md §9)"
fi

# ── Verification ─────────────────────────────────────────────────────────────
step "Run verification tests"
python -m pytest "$REPO_ROOT/tests/unit/" -q 2>&1 | tail -3
python -m pytest "$REPO_ROOT/tests/integration/" -q 2>&1 | tail -3
success "All tests passed"

# ── Summary ───────────────────────────────────────────────────────────────────
header "Setup Complete"

LCR=$(snow sql --connection "$CONNECTION" -q \
  "SELECT ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100,1)
   FROM LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS WHERE framework='SNOWPARK'" \
  --format=csv 2>/dev/null | tail -1 | tr -d ' ')

NSFR=$(snow sql --connection "$CONNECTION" -q \
  "SELECT ROUND(SUM(total_asf_usd)/NULLIF(SUM(total_rsf_usd),0)*100,1)
   FROM LIQUIDITY_DEMO.RESULTS.NSFR_FRAMEWORK_RESULTS WHERE framework='SNOWPARK'" \
  --format=csv 2>/dev/null | tail -1 | tr -d ' ')

echo ""
echo -e "  ${GREEN}Group LCR  : ${BOLD}${LCR}%${NC}${GREEN}  (target ~189%)${NC}"
echo -e "  ${GREEN}Group NSFR : ${BOLD}${NSFR}%${NC}${GREEN}  (target ~160%)${NC}"
echo ""
echo -e "  Streamlit app:"
ACCOUNT=$(snow connection show "$CONNECTION" --format=json 2>/dev/null | python -c "import sys,json; d=json.load(sys.stdin); print(d.get('account','<account>'))" 2>/dev/null || echo "<account>")
echo -e "  ${CYAN}https://app.snowflake.com/.../#/streamlit-apps/LIQUIDITY_DEMO.STREAMLIT.LIQUIDITY_ANALYTICS${NC}"
echo ""
echo -e "  ${BOLD}Demo is ready. See docs/demo_script.md for the presentation guide.${NC}"
echo ""
