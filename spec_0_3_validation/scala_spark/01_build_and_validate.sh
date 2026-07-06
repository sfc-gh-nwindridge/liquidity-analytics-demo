#!/bin/bash
# SPEC 0.3: Scala Spark JAR Build & Validation
# Run from spec_0_3_validation/scala_spark/ directory
# Usage: bash 01_build_and_validate.sh

set -e
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

echo "=== SPEC 0.3: Scala Spark JAR Build & Validation ==="
echo ""

# Step 1: Compile and package
echo "Step 1: Compiling Scala Spark project with SBT assembly..."
sbt clean assembly

# Step 2: Verify JAR was created
JAR_PATH="target/scala-2.12/liquidity-calcs.jar"
if [ -f "$JAR_PATH" ]; then
    SIZE=$(du -sh "$JAR_PATH" | cut -f1)
    echo ""
    echo "✓ JAR created successfully: $JAR_PATH ($SIZE)"
else
    echo "✗ JAR not found at expected path: $JAR_PATH"
    exit 1
fi

# Step 3: Check JAR manifest
echo ""
echo "Step 3: Verifying JAR manifest..."
unzip -p "$JAR_PATH" META-INF/MANIFEST.MF 2>/dev/null | head -5 || echo "(manifest check skipped)"

echo ""
echo "Step 4: Upload JAR to Snowflake (requires snowsql or snow CLI)..."
echo "  Command to run manually:"
echo "  snow sql -q \"PUT file://$SCRIPT_DIR/$JAR_PATH @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/ OVERWRITE=TRUE\" --connection demo_nwindridge"
echo ""
echo "  Or via SnowSQL:"
echo "  PUT file://$SCRIPT_DIR/$JAR_PATH @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/ OVERWRITE=TRUE;"

echo ""
echo "Step 5: Run JAR via snowpark-submit (requires snowpark-connect CLI)..."
echo "  Command to run after uploading:"
echo "  snow snowpark-connect submit --main-class com.snowflake.liquidity.LiquidityHelloWorld \\"
echo "      --jar @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_STAGE/jars/liquidity-calcs.jar \\"
echo "      --warehouse LIQUIDITY_WH \\"
echo "      --connection demo_nwindridge"

echo ""
echo "=== Scala JAR Build: COMPLETE ==="
echo "Next: Upload JAR to Snowflake stage and test via snowpark-submit"
