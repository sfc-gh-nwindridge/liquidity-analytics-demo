# Modin Notebooks

LCR, NSFR, Traditional Ratios, and WAM/WAL calculations using **Modin Pandas** —
a drop-in pandas replacement with a Ray parallel backend.

## Files

| File | Description |
|------|-------------|
| `lcr_calculation_modin.py` | Liquidity Coverage Ratio |
| `nsfr_ratios_wamwal_modin.py` | NSFR + Traditional Ratios + WAM/WAL |

## Running

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python lcr_calculation_modin.py
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python nsfr_ratios_wamwal_modin.py
```

## Key Pattern

The entire migration from pandas is **one import line**:

```python
import modin.pandas as pd   # THE one-line change — everything else is identical
import pandas as _pd        # keep pure pandas only for Snowflake write_pandas
```

### Converting back to pandas for write

`write_pandas` requires a real pandas DataFrame, not a Modin proxy:

```python
pdf = results_df._to_pandas() if hasattr(results_df, "_to_pandas") else results_df.to_pandas()
```

## Versions

Modin 0.37.1 + Ray 2.55.1 backend, Python 3.11.
