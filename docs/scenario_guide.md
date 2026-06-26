# Scenario Guide

## How the Scenario Engine Works

Scenarios use Snowflake **Zero-Copy Clones (ZCC)** to create instant, isolated
copies of the Gold layer with no data duplication until data changes.

```
GOLD schema (production baseline)
    │
    │  CREATE_SCENARIO('BASEL_STRESS', ...) stored procedure
    │
    ▼
LIQUIDITY_DEMO.SCN_BASEL_STRESS  (transient schema, 0-day Time Travel)
    ├── HQLA_BY_LEVEL         ← ZCC of GOLD.HQLA_BY_LEVEL
    ├── OUTFLOWS_BY_CATEGORY  ← ZCC of GOLD.OUTFLOWS_BY_CATEGORY
    ├── INFLOWS_BY_CATEGORY   ← ZCC of GOLD.INFLOWS_BY_CATEGORY
    ├── LCR_INPUTS            ← ZCC of GOLD.LCR_INPUTS (recalculated after updates)
    ├── NSFR_INPUTS           ← ZCC of GOLD.NSFR_INPUTS
    └── TRADITIONAL_RATIO_INPUTS ← ZCC of GOLD.TRADITIONAL_RATIO_INPUTS

After cloning, scenario parameters are applied via UPDATE statements.
Calculations run against SCN_* tables, writing results to SCENARIOS.SCENARIO_LCR_RESULTS.
```

**Why transient schemas?** Zero Time Travel = zero storage retention cost.
The scenario data only exists as long as the schema exists. Scenarios older than
7 days are automatically dropped by a daily Snowflake Task.

---

## Pre-Built Scenarios

### BAU (Business as Usual)

The production baseline. Results match `RESULTS.LCR_FRAMEWORK_RESULTS` exactly.

| Metric | Value |
|--------|-------|
| Group LCR | 189.4% |
| Group NSFR | 160.4% |
| Status | COMPLIANT |

### BASEL_STRESS

Regulatory stress scenario per BCBS 238 supervisory scenario requirements.

| Parameter | BAU | Stress |
|-----------|-----|--------|
| Retail run-off rate | 3–10% | ×5 multiplier |
| Wholesale run-off rate | 25–100% | ×2.5 multiplier |
| HQLA L2A haircut | 15% | 20% |
| HQLA market values | Unchanged | −3% on L2/L2B |

| Metric | Value |
|--------|-------|
| Group LCR | **65.6%** |
| Group NSFR | — |
| Status | **NON-COMPLIANT** |

**Demo talking point**: A bank run + counterparty withdrawal scenario breaches
the 100% LCR floor. This is exactly what regulators use to size capital buffers.

### RATE_SHOCK_300BP

+300 basis point parallel shift in the yield curve.

| Parameter | Effect |
|-----------|--------|
| HQLA market values | Repriced (longer duration = larger fall) |
| Repo haircuts | Increase on duration positions |
| Derivative margin calls | Increase |

| Metric | Value |
|--------|-------|
| Group LCR | **136.1%** |
| Status | COMPLIANT (buffers absorb the shock) |

**Demo talking point**: Rate shocks hurt but the bank survives. Demonstrates
adequate HQLA buffer above the regulatory floor.

### COMBINED_STRESS

Simultaneous application of both BASEL_STRESS and RATE_SHOCK parameters —
the worst-case "bank run during a rate crisis" scenario.

| Metric | Value |
|--------|-------|
| Group LCR | **56.7%** |
| Status | **NON-COMPLIANT** (most severe breach) |

---

## Running Scenarios

### Via Python (Snowpark runner)

```bash
# Single scenario
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/snowpark/run_scenario.py --scenario BASEL_STRESS

# All 4 scenarios
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/snowpark/run_scenario.py --all
```

### Via SQL (direct stored procedure call)

```sql
CALL LIQUIDITY_DEMO.SCENARIOS.CREATE_SCENARIO(
    'CUSTOM_01',
    'My Custom Scenario',
    'CUSTOM',
    'Testing higher retail run-off',
    'nwindridge'
);
```

### Viewing Results

```sql
-- All scenarios side by side
SELECT * FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_COMPARISON ORDER BY group_lcr_pct DESC;

-- Single scenario detail
SELECT entity_id, currency, ROUND(lcr_pct, 1) AS lcr_pct, lcr_compliant
FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_LCR_RESULTS
WHERE scenario_id = 'BASEL_STRESS'
ORDER BY lcr_pct;
```

---

## Adding a New Scenario

1. **Call the stored procedure** with a unique scenario ID:

```sql
CALL LIQUIDITY_DEMO.SCENARIOS.CREATE_SCENARIO(
    'IDIOSYNCRATIC_STRESS',
    'Idiosyncratic Stress',
    'CUSTOM',
    'Single name counterparty default scenario',
    'nwindridge'
);
```

2. **Apply your parameter overrides** to the cloned tables:

```sql
-- Example: increase run-off on wholesale deposits by 50%
UPDATE LIQUIDITY_DEMO.SCN_IDIOSYNCRATIC_STRESS.OUTFLOWS_BY_CATEGORY
SET outflow_30d_usd = outflow_30d_usd * 1.5
WHERE outflow_category IN ('WHOLESALE_NON_OP_BANK', 'WHOLESALE_NON_OP_CORPORATE');
```

3. **Run calculations** against the scenario schema:

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge \
  python notebooks/snowpark/run_scenario.py --scenario IDIOSYNCRATIC_STRESS
```

4. **Query results**:

```sql
SELECT * FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_COMPARISON
WHERE scenario_id IN ('BAU', 'IDIOSYNCRATIC_STRESS');
```

5. **Cleanup** (optional — auto-drops after 7 days):

```sql
DROP SCHEMA IF EXISTS LIQUIDITY_DEMO.SCN_IDIOSYNCRATIC_STRESS;
DELETE FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIOS WHERE scenario_id = 'IDIOSYNCRATIC_STRESS';
```

---

## Storage Cost

Because scenario schemas are **transient** with `DATA_RETENTION_TIME_IN_DAYS = 0`,
Zero-Copy Clone incurs near-zero storage overhead. Storage cost only accrues for
rows that are **modified** after cloning — i.e., only the overridden parameter rows,
not the full Gold tables.

Gold tables are small aggregations (~10K rows total) so even a fully modified
scenario clone adds <1MB of storage per scenario.
