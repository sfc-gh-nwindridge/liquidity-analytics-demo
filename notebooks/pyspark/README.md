# PySpark Notebooks

LCR, NSFR, Traditional Ratios, and WAM/WAL calculations via **Apache Spark Connect**.

The PySpark code runs directly on Snowflake infrastructure — no data movement, no
separate Databricks cluster. The same `.py` files that run on a local Spark cluster
run identically here via `snowpark_connect.init_spark_session()`.

## Files

| File | Description |
|------|-------------|
| `lcr_calculation_pyspark.py` | Liquidity Coverage Ratio (30-day) |
| `nsfr_ratios_wamwal_pyspark.py` | NSFR + Traditional Ratios + WAM/WAL |

## Running

```bash
# Requires spark-connect connection in ~/.snowflake/connections.toml
SNOWFLAKE_CONNECTION_NAME=spark-connect python lcr_calculation_pyspark.py
SNOWFLAKE_CONNECTION_NAME=spark-connect python nsfr_ratios_wamwal_pyspark.py
```

## Key Pattern

```python
from snowflake import snowpark_connect
spark = snowpark_connect.init_spark_session()          # replaces SparkSession.builder
df = spark.sql("SELECT * FROM LIQUIDITY_DEMO.GOLD.HQLA_BY_LEVEL")
results.write.mode("append").saveAsTable("LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS")
```

The `spark-connect` connection points to `LIQUIDITY_WH` warehouse as the compute engine.
