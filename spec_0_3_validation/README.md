# SPEC 0.3 — Spark Connect Validation Checklist

## Overview
This folder contains all scripts to validate PySpark and Scala Spark
running on Snowflake via Snowpark Connect.

**Snowpark Connect endpoint:** `SNOWHOUSE.snowpark.pdxaac.snowflakecomputing.com:443`

---

## Pre-requisites Confirmed
- [x] SBT 1.12.11 installed
- [x] Java OpenJDK 21 ARM64 (matches machine architecture)
- [x] Python 3.11.9 available in `SFsql` conda env
- [x] Snowpark Connect endpoint confirmed on account

---

## Step 1: Setup Demo Database
Run in Snowflake UI (as ACCOUNTADMIN) or via Snowflake CLI:

```bash
snow sql -f sql/01_setup_demo_database.sql --connection demo_nwindridge
```

**Expected outcome:** `LIQUIDITY_DEMO` database with BRONZE, SILVER, GOLD, PLATINUM, RESULTS, SCENARIOS schemas.

---

## Step 2: Setup connections.toml for Spark Connect

Add this entry to `~/.snowflake/connections.toml`:

```toml
[spark-connect]
host   = "gf50857.eu-central-1.snowflakecomputing.com"
account = "gf50857.eu-central-1"
user   = "nwindridge"
authenticator = "OAUTH_AUTHORIZATION_CODE"
warehouse = "LIQUIDITY_WH"
database  = "LIQUIDITY_DEMO"
schema    = "BRONZE"
```

---

## Step 3: Install PySpark + Snowpark Connect

```bash
conda activate SFsql
cd pyspark/
bash 01_install_and_test.sh
```

**Expected outcome:** Script prints `=== PySpark Hello World: COMPLETE ✓ ===`

---

## Step 4: Build Scala Spark JAR

```bash
cd scala_spark/
bash 01_build_and_validate.sh
```

**Expected outcome:** 
- `target/scala-2.12/liquidity-calcs.jar` created
- Script prints `=== Scala JAR Build: COMPLETE ===`

---

## Step 5: Upload and Run Scala JAR

```bash
# Upload JAR
snow sql --connection demo_nwindridge -q \
  "PUT file://$(pwd)/scala_spark/target/scala-2.12/liquidity-calcs.jar \
   @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/ OVERWRITE=TRUE"

# Run via snowpark-submit
snow snowpark-connect submit \
  --main-class com.snowflake.liquidity.LiquidityHelloWorld \
  --jar @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/liquidity-calcs.jar \
  --warehouse LIQUIDITY_WH \
  --connection demo_nwindridge
```

**Expected outcome:** Same HQLA computation output as PySpark test.

---

## Verification Checklist

- [ ] Database `LIQUIDITY_DEMO` created with all schemas
- [ ] Stage `LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE` created
- [ ] PySpark test runs and prints "COMPLETE ✓"
- [ ] Scala JAR compiles without errors
- [ ] Scala JAR runs on Snowflake and produces same HQLA output
- [ ] Both frameworks show identical `Total HQLA` value

**Once all boxes checked: SPEC 0.3 is COMPLETE — proceed to SPEC 1 (Data Generation)**
