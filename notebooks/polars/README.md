# Polars Notebooks

LCR, NSFR, Traditional Ratios, and WAM/WAL calculations using **Polars** — a
Rust-powered DataFrame library with lazy evaluation and Arrow-native I/O.

## Files

| File | Description |
|------|-------------|
| `lcr_calculation_polars.py` | Liquidity Coverage Ratio |
| `nsfr_ratios_wamwal_polars.py` | NSFR + Traditional Ratios + WAM/WAL |

## Running

```bash
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python lcr_calculation_polars.py
SNOWFLAKE_CONNECTION_NAME=demo_nwindridge python nsfr_ratios_wamwal_polars.py
```

## Key Patterns

### Reading from Snowflake (Arrow fetch + lowercase fix)

```python
import polars as pl

def read_table(sql: str) -> pl.LazyFrame:
    cur.execute(sql)
    arrow = cur.fetch_arrow_all()
    df = pl.from_arrow(arrow)
    # Snowflake Arrow returns UPPERCASE column names — must lowercase
    return df.rename({c: c.lower() for c in df.columns}).lazy()
```

### Writing to Snowflake (requires UPPERCASE columns)

```python
from snowflake.connector.pandas_tools import write_pandas

pdf = results_df.collect().to_pandas()
pdf.columns = [c.upper() for c in pdf.columns]   # write_pandas requires uppercase
write_pandas(conn, pdf, "LCR_FRAMEWORK_RESULTS", schema="RESULTS",
             database="LIQUIDITY_DEMO", auto_create_table=False)
```

## Version

Polars 1.42.0, tested with Python 3.11.
