# Customisation Guide

How to adapt the Liquidity Analytics Demo for a specific account or region.

---

## 1. Adjusting Data Volumes

The default dataset represents a single large investment bank (~$500B balance sheet,
1.3M positions). To scale up or down, edit `data/generators/generate_bronze_data.py`:

```python
# Near the top of generate_bronze_data.py — adjust these multipliers
SCALE_FACTOR = 1.0          # 1.0 = default (~1.3M rows)
                            # 0.1 = quick test (~130K rows, ~3 min ingestion)
                            # 2.0 = larger bank (~2.6M rows, ~15 min ingestion)

NUM_ENTITIES = 5            # Number of legal entities (default: 5)
CURRENCIES   = ["USD", "EUR", "GBP", "JPY"]   # Currencies per entity
```

**Regenerating data after a scale change**:
```bash
python data/generators/generate_bronze_data.py
python data/generators/ingest_bronze.py
# Wait for Dynamic Tables to refresh (~5 min), then re-run frameworks
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python notebooks/snowpark/lcr_calculation_snowpark.py
```

**Target LCR after regeneration**: The calibration scripts in `data/generators/`
are tuned to produce ~189% group LCR. If a scale change shifts the result significantly,
re-run calibration:
```bash
python data/generators/final_calibration.py
snow sql -f sql/05_fix_calibration.sql --connection demo_nwindridge
```

---

## 2. Adding a New Scenario

See `docs/scenario_guide.md` for full detail. Quick reference:

### Step 1 — Define the scenario

```sql
CALL LIQUIDITY_DEMO.SCENARIOS.CREATE_SCENARIO(
    'MY_SCENARIO',          -- unique ID (no spaces)
    'My Scenario Name',
    'CUSTOM',
    'Description of what this scenario models',
    '<your-username>'
);
```

### Step 2 — Apply parameter overrides

```sql
-- Example: model a 50% increase in retail deposit run-off
UPDATE LIQUIDITY_DEMO.SCN_MY_SCENARIO.OUTFLOWS_BY_CATEGORY
SET outflow_30d_usd = outflow_30d_usd * 1.5
WHERE outflow_category IN ('RETAIL_STABLE', 'RETAIL_UNSTABLE');
```

### Step 3 — Run and verify

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/snowpark/run_scenario.py --scenario MY_SCENARIO
```

### Step 4 — Add to Streamlit

In `streamlit/app.py`, find the Scenario Analysis page and add your scenario to
the `SCENARIOS` list:

```python
SCENARIOS = ["BAU", "BASEL_STRESS", "RATE_SHOCK_300BP", "COMBINED_STRESS", "MY_SCENARIO"]
```

Re-upload: `snow sql --connection demo_nwindridge --query "PUT file://streamlit/app.py @LIQUIDITY_DEMO.STREAMLIT.APP_STAGE OVERWRITE=TRUE AUTO_COMPRESS=FALSE"`

---

## 3. Modifying a Calculation

All calculation logic lives in the framework notebooks under `notebooks/`. Each
framework implements the same formulas — change once, then propagate.

### Example: Adjust the LCR inflow cap

The Basel III inflow cap is 75% of outflows. To change it (e.g. for a jurisdiction
that uses 80%):

In **all 5 framework LCR files**, find the inflow cap line:
```python
# PySpark / Polars / Modin / Snowpark — same logic in each
capped_inflows = min(total_inflows, 0.75 * total_outflows)   # ← change 0.75 to 0.80
```

In **Scala** (`LCRCalculation.scala`):
```scala
val cappedInflows = totalInflows.min(totalOutflows * 0.75)   // ← change 0.75 to 0.80
```

After editing, re-run all frameworks and verify parity:
```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge pytest tests/integration/test_pipeline.py::TestFrameworkParity -v
```

### Adding a New Metric (e.g. Leverage Ratio)

1. Add a new Gold Dynamic Table in `sql/03_gold_dynamic_tables.sql` with the
   aggregated inputs
2. Create new calculation scripts in each `notebooks/<framework>/` directory
3. Add a results table in `sql/06_results_schema.sql`
4. Add a new page or section to `streamlit/app.py`
5. Add the new metric to `semantic_view/liquidity_analytics.yaml` and redeploy

---

## 4. Adding a New Entity or Currency

Entities and currencies are defined in `data/generators/generate_bronze_data.py`.
To add a new entity (e.g. ENTITY_06 in CHF):

```python
ENTITIES = ["ENTITY_01", "ENTITY_02", "ENTITY_03", "ENTITY_04", "ENTITY_05", "ENTITY_06"]
CURRENCIES = {
    "ENTITY_06": ["CHF", "EUR"],
    # ... existing entities ...
}
```

Re-run data generation and ingestion, then re-run all frameworks.

---

## 5. Rebranding for a Specific Account

### Bank Name

To reference a specific bank name in the Streamlit app:

In `streamlit/app.py`, find the sidebar caption and Overview page title:
```python
st.sidebar.caption("Balance sheet: ~$500B (representative)")
# Change to:
st.sidebar.caption("Balance sheet: ~$1.2T (illustrative)")
```

### Logo

The Streamlit app currently shows the Snowflake logo in the sidebar:
```python
st.sidebar.image(
    "https://upload.wikimedia.org/wikipedia/commons/thumb/f/ff/Snowflake_Logo.svg/...",
    width=180
)
```

To replace with a customer co-branded logo, upload an image to the App Stage:
```bash
snow sql --connection demo_nwindridge \
  --query "PUT file://path/to/logo.png @LIQUIDITY_DEMO.STREAMLIT.APP_STAGE OVERWRITE=TRUE AUTO_COMPRESS=FALSE"
```

Then reference it in `app.py`:
```python
st.sidebar.image("logo.png", width=180)
```

### Colour Scheme

Framework colours are defined near the top of `app.py`:
```python
COLORS = {
    "PYSPARK":     "#E37400",
    "SCALA_SPARK": "#B91C1C",
    "POLARS":      "#2563EB",
    "MODIN":       "#16A34A",
    "SNOWPARK":    "#29B5E8",   # ← Snowflake blue
}
```

Adjust to match customer brand colours if needed.

### Balance Sheet Size

The default demo uses ~$500B as the representative balance sheet. If the customer
has a known balance sheet size, update the sidebar caption and any references in
the Overview page narrative text.

---

## 6. Pointing at a Different Snowflake Account

To deploy a fresh copy for a new customer demo account:

1. Update `~/.snowflake/connections.toml` with the new account's connection details
2. Run the setup script with the new connection name:
   ```bash
   ./scripts/setup.sh --connection new_account_connection
   ```

The setup script is fully parameterised — it uses `$SNOWFLAKE_CONNECTION_NAME`
throughout and creates all objects fresh in the target account.
