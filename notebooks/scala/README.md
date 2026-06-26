# Scala Spark Notebooks

LCR, NSFR, Traditional Ratios, and WAM/WAL calculations in **Scala Spark**,
demonstrating true code portability: the same Scala code that runs on Databricks
runs on Snowflake via `snowpark-submit`.

## Project Structure

```
scala/
├── build.sbt                        # SBT build (Scala 2.12, Spark 3.5.6)
├── lib/
│   └── snowpark-connect-java-client_2.12-1.0.0.jar  # Unmanaged dep (POM bug workaround)
├── project/
│   ├── build.properties             # SBT version
│   └── plugins.sbt                  # sbt-assembly plugin
└── src/main/scala/com/snowflake/liquidity/
    ├── LCRCalculation.scala         # Main LCR job
    ├── SingleCalcJobs.scala         # NSFR, Ratios, WAM/WAL (separate objects)
    └── NSFRRatiosWAMWAL.scala       # Combined NSFR + Ratios + WAM/WAL
```

## Building the JAR

```bash
cd notebooks/scala
sbt clean assembly
# Output: target/scala-2.12/liquidity-calcs-scala.jar
```

## Deploying to Snowflake

```bash
snow sql \
  --query "PUT file://target/scala-2.12/liquidity-calcs-scala.jar \
           @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE" \
  --connection demo_nwindridge
```

## Running via snowpark-submit

```bash
# LCR
snow snowpark job create \
  --compute-pool LIQUIDITY_SPARK_POOL \
  --artifact @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/liquidity-calcs-scala.jar \
  --main-class com.snowflake.liquidity.LCRCalculation \
  --connection snowpark-submit

# NSFR
snow snowpark job create \
  --compute-pool LIQUIDITY_SPARK_POOL \
  --artifact @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/liquidity-calcs-scala.jar \
  --main-class com.snowflake.liquidity.ScalaNSFR \
  --connection snowpark-submit
```

Monitor jobs: **Snowsight → Monitoring → Services & Jobs**

## Known Issue: POM Bug Workaround

`snowpark-connect-java-client` is not resolvable via Maven because its published POM
contains the literal string `${scala.binary.version}` rather than a resolved version.

**Fix**: Downloaded JAR manually and placed in `lib/` as an unmanaged SBT dependency:
```
curl -L -o lib/snowpark-connect-java-client_2.12-1.0.0.jar \
  "https://repo1.maven.org/maven2/com/snowflake/snowpark-connect-java-client_2.12/1.0.0/snowpark-connect-java-client_2.12-1.0.0.jar"
```

## Scala 2.12 Gotchas

- No numeric literal separators: use `100000000.0` not `100_000_000.0`
- gRPC session has a ~5-minute timeout: keep individual jobs short; split multi-step work into separate `object` classes (see `SingleCalcJobs.scala`)
