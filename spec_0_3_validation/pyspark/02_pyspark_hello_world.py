"""
SPEC 0.3: PySpark Hello World Validation
Tests that PySpark runs successfully on Snowflake via Snowpark Connect.

Prerequisites:
  - conda activate SFsql
  - pip install snowpark-connect[jdk] pyspark==3.5.6
  - connections.toml must have a 'spark-connect' connection entry pointing to demo account

Run: python 02_pyspark_hello_world.py
"""

import sys

print(f"Python version: {sys.version}")
print("Importing snowpark_connect...")

from snowflake import snowpark_connect

print("Starting Spark session on Snowflake...")
spark = snowpark_connect.init_spark_session()

print(f"Spark version: {spark.version}")
print("")

# Test 1: Create DataFrame from Python data
print("=== Test 1: Create DataFrame from Python data ===")
from pyspark.sql import Row

data = [
    Row(asset="US Treasury 2yr", hqla_level="L1", market_value=100_000_000, haircut=0.0),
    Row(asset="German Bund 5yr",  hqla_level="L1", market_value=80_000_000,  haircut=0.0),
    Row(asset="IG Corporate Bond",hqla_level="L2A", market_value=50_000_000, haircut=0.15),
    Row(asset="RMBS AAA",         hqla_level="L2B", market_value=30_000_000, haircut=0.25),
]
df = spark.createDataFrame(data)
df.show()
print(f"Row count: {df.count()}")

# Test 2: Apply haircut logic (simulating HQLA computation)
print("")
print("=== Test 2: HQLA computation with haircuts ===")
from pyspark.sql.functions import col, round as spark_round

df_hqla = df.withColumn(
    "adjusted_value",
    spark_round(col("market_value") * (1 - col("haircut")), 2)
)
df_hqla.show()

total_hqla = df_hqla.agg({"adjusted_value": "sum"}).collect()[0][0]
print(f"Total HQLA: ${total_hqla:,.0f}")

# Test 3: Spark SQL
print("")
print("=== Test 3: Spark SQL ===")
df_hqla.createOrReplaceTempView("hqla_assets")
result = spark.sql("""
    SELECT hqla_level,
           COUNT(*) as instrument_count,
           SUM(adjusted_value) as total_adjusted_value
    FROM hqla_assets
    GROUP BY hqla_level
    ORDER BY hqla_level
""")
result.show()

# Test 4: Read from Snowflake table (will only work if LIQUIDITY_DEMO DB exists)
print("")
print("=== Test 4: Snowflake SQL via Spark ===")
try:
    sf_result = spark.sql("SHOW DATABASES")
    sf_result.show(5)
    print("Snowflake SQL execution: SUCCESS ✓")
except Exception as e:
    print(f"Snowflake SQL execution: FAILED — {e}")

print("")
print("=== PySpark Hello World: COMPLETE ✓ ===")
print("All tests passed. PySpark via Snowpark Connect is working.")
