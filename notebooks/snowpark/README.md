# Snowpark Notebooks

LCR, NSFR, Traditional Ratios, WAM/WAL, and Scenario Runner using **Snowpark Python** —
Snowflake's native DataFrame API. No Spark cluster, no external compute — pure Snowflake.

## Files

| File | Description |
|------|-------------|
| `lcr_calculation_snowpark.py` | Liquidity Coverage Ratio |
| `nsfr_ratios_wamwal_snowpark.py` | NSFR + Traditional Ratios + WAM/WAL |
| `run_scenario.py` | Scenario pipeline runner (all frameworks) |

## Running

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python lcr_calculation_snowpark.py
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python nsfr_ratios_wamwal_snowpark.py

# Run a specific scenario
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python run_scenario.py --scenario BASEL_STRESS

# Run all 4 scenarios
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python run_scenario.py --all
```

## Key Pattern

```python
from snowflake.snowpark import Session

session = Session.builder.config("connection_name", "demo_nwindridge").create()
df = session.table("LIQUIDITY_DEMO.GOLD.HQLA_BY_LEVEL")
results_df.write.mode("append").save_as_table("LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS")
```

## Scenarios Available

| Scenario ID | Description | Key Parameter Change |
|-------------|-------------|---------------------|
| `BAU` | Business-as-usual baseline | — |
| `BASEL_STRESS` | Regulatory stress test | Retail run-off 5×, wholesale 2.5× |
| `RATE_SHOCK_300BP` | +300bp interest rate shock | Repo haircuts increase, HQLA prices fall |
| `COMBINED_STRESS` | Worst case (bank run + rate shock) | All stress parameters simultaneously |

## Performance Note

Snowpark is typically the fastest framework in this demo because it runs
natively on the Snowflake query engine — no serialisation overhead, no
data movement between driver and executor.
