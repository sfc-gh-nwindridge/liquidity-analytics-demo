package com.snowflake.liquidity

import org.apache.spark.sql.SparkSession
import org.apache.spark.sql.functions._
import java.time.Instant

/**
 * SPEC 4.2: LCR Calculation — Scala Spark (Snowpark Connect)
 *
 * Identical calculation logic to lcr_calculation_pyspark.py.
 * Both read the same Gold tables and produce the same results —
 * proving code portability across PySpark and Scala Spark.
 *
 * Formula:
 *   LCR = HQLA / Net Cash Outflows (30-day) >= 100%
 *   Net Cash Outflows = Outflows - min(Inflows, 75% x Outflows)
 *
 * Build:  sbt clean assembly
 * Submit: snowpark-submit --class com.snowflake.liquidity.LCRCalculation \
 *           --snowflake-connection-name snowpark-submit \
 *           --wait-for-completion target/scala-2.12/liquidity-calcs-scala.jar
 */
object LCRCalculation {

  val FRAMEWORK = "SCALA_SPARK"
  val DATABASE  = "LIQUIDITY_DEMO"
  val DATA_MODE = sys.env.getOrElse("LCR_DATA_MODE", "TABLE")

  def main(args: Array[String]): Unit = {

    val tTotalStart = System.currentTimeMillis()

    println("=" * 60)
    println(s" LCR Calculation — $FRAMEWORK")
    println(s" Data mode: $DATA_MODE")
    println(s" Started:   ${Instant.now()}")
    println("=" * 60)

    val spark = SparkSession.builder()
      .appName("LCR_Calculation_ScalaSpark")
      .getOrCreate()

    import spark.implicits._

    val tSparkReady = System.currentTimeMillis()
    println(s"\nSpark session ready in ${(tSparkReady - tTotalStart) / 1000.0}s  |  v${spark.version}")

    // ── Load Data ────────────────────────────────────────────
    val tLoadStart = System.currentTimeMillis()

    val hqlaRawDf   = spark.sql(s"SELECT * FROM $DATABASE.GOLD.HQLA_BY_LEVEL")
    val outflowsDf  = spark.sql(s"SELECT * FROM $DATABASE.GOLD.OUTFLOWS_BY_CATEGORY")
    val inflowsDf   = spark.sql(s"SELECT * FROM $DATABASE.GOLD.INFLOWS_BY_CATEGORY")
    val nostroDf    = spark.sql(
      s"""SELECT entity_id, currency, SUM(balance_usd) AS nostro_usd
          FROM $DATABASE.BRONZE.NOSTRO_BALANCES
          GROUP BY entity_id, currency"""
    )

    val hqlaCount    = hqlaRawDf.count()
    val outflowCount = outflowsDf.count()
    val inflowCount  = inflowsDf.count()
    val tLoadEnd     = System.currentTimeMillis()

    println(s"Data loaded in ${(tLoadEnd - tLoadStart) / 1000.0}s  |  " +
            s"HQLA:$hqlaCount  Outflows:$outflowCount  Inflows:$inflowCount")

    // ── Step 1: HQLA by entity+currency ──────────────────────
    val hqlaByEntity = hqlaRawDf.groupBy("entity_id", "currency").agg(
      sum("hqla_usd_capped").alias("hqla_securities_usd"),
      sum(when(col("hqla_level") === "L1",  col("hqla_usd_capped")).otherwise(0)).alias("l1_hqla_usd"),
      sum(when(col("hqla_level") === "L2A", col("hqla_usd_capped")).otherwise(0)).alias("l2a_hqla_usd"),
      sum(when(col("hqla_level") === "L2B", col("hqla_usd_capped")).otherwise(0)).alias("l2b_hqla_usd")
    )

    val hqlaDf = hqlaByEntity
      .join(nostroDf, Seq("entity_id", "currency"), "left")
      .withColumn("nostro_usd",     coalesce(col("nostro_usd"),     lit(0.0)))
      .withColumn("total_hqla_usd", col("hqla_securities_usd") + col("nostro_usd"))

    println("\n=== HQLA by Entity & Currency ===")
    hqlaDf.select(
      col("entity_id"), col("currency"),
      round(col("nostro_usd")    / 1e9, 2).alias("nostro_bn"),
      round(col("l1_hqla_usd")  / 1e9, 2).alias("l1_bn"),
      round(col("l2a_hqla_usd") / 1e9, 2).alias("l2a_bn"),
      round(col("l2b_hqla_usd") / 1e9, 2).alias("l2b_bn"),
      round(col("total_hqla_usd") / 1e9, 2).alias("total_hqla_bn")
    ).orderBy("entity_id", "currency").show(20)

    // ── Step 2: Total outflows ────────────────────────────────
    val totalOutflows = outflowsDf.groupBy("entity_id", "currency").agg(
      sum("outflow_30d_usd").alias("total_outflows_usd"),
      sum(when(col("outflow_category").like("RETAIL%"),    col("outflow_30d_usd")).otherwise(0)).alias("retail_out"),
      sum(when(col("outflow_category").like("WHOLESALE%"), col("outflow_30d_usd")).otherwise(0)).alias("wholesale_out"),
      sum(when(col("outflow_category").like("REPO%"),      col("outflow_30d_usd")).otherwise(0)).alias("repo_out"),
      sum(when(col("outflow_category") === "DERIVATIVE_OUTFLOWS", col("outflow_30d_usd")).otherwise(0)).alias("deriv_out")
    )

    // ── Step 3: Total inflows (raw) ───────────────────────────
    val totalInflowsRaw = inflowsDf.groupBy("entity_id", "currency").agg(
      sum("inflow_30d_usd").alias("total_inflows_raw_usd")
    )

    // ── Step 4: LCR = HQLA / (Outflows - min(Inflows, 75%*Outflows)) ──
    val lcrDf = hqlaDf
      .join(totalOutflows, Seq("entity_id", "currency"), "inner")
      .join(totalInflowsRaw, Seq("entity_id", "currency"), "left")
      .withColumn("total_inflows_raw_usd",   coalesce(col("total_inflows_raw_usd"), lit(0.0)))
      .withColumn("inflow_cap_usd",           col("total_outflows_usd") * lit(0.75))
      .withColumn("total_inflows_capped_usd", least(col("total_inflows_raw_usd"), col("inflow_cap_usd")))
      .withColumn("net_cash_outflows_usd",    col("total_outflows_usd") - col("total_inflows_capped_usd"))
      .withColumn("lcr_ratio",                col("total_hqla_usd") / col("net_cash_outflows_usd"))
      .withColumn("lcr_pct",                  round(col("lcr_ratio") * 100.0, 1))
      .withColumn("lcr_compliant",            col("lcr_ratio") >= lit(1.0))
      .withColumn("framework",                lit(FRAMEWORK))
      .withColumn("data_mode",                lit(DATA_MODE))

    println("\n=== LCR Results by Entity & Currency ===")
    lcrDf.select(
      col("entity_id"), col("currency"),
      round(col("total_hqla_usd")           / 1e9, 2).alias("hqla_bn"),
      round(col("total_outflows_usd")        / 1e9, 2).alias("outflows_bn"),
      round(col("total_inflows_capped_usd")  / 1e9, 2).alias("inflows_cap_bn"),
      round(col("net_cash_outflows_usd")     / 1e9, 2).alias("nco_bn"),
      col("lcr_pct"),
      col("lcr_compliant")
    ).orderBy("entity_id", "currency").show(20)

    // ── Consolidated Group LCR ────────────────────────────────
    val groupLcr = lcrDf.agg(
      sum("total_hqla_usd").alias("hqla"),
      sum("total_outflows_usd").alias("outflows"),
      sum("total_inflows_capped_usd").alias("inflows_capped"),
      sum("net_cash_outflows_usd").alias("nco")
    ).withColumn("group_lcr_pct", round(col("hqla") / col("nco") * 100.0, 1))

    println("\n=== Consolidated Group LCR ===")
    groupLcr.select(
      round(col("hqla")           / 1e9, 2).alias("hqla_bn"),
      round(col("outflows")       / 1e9, 2).alias("outflows_bn"),
      round(col("inflows_capped") / 1e9, 2).alias("inflows_cap_bn"),
      round(col("nco")            / 1e9, 2).alias("nco_bn"),
      col("group_lcr_pct")
    ).show()

    val groupResult  = groupLcr.collect()(0)
    val groupLcrPct  = groupResult.getAs[Double]("group_lcr_pct")
    println(s"  Group LCR = $groupLcrPct%  " +
            s"${if (groupLcrPct >= 100.0) "COMPLIANT ✓" else "NON-COMPLIANT ✗"}")

    // ── HQLA breakdown by level ───────────────────────────────
    println("\n=== HQLA Composition by Level ===")
    hqlaRawDf.groupBy("hqla_level").agg(
      sum("hqla_usd_capped").alias("usd"),
      sum("position_count").alias("positions")
    ).withColumn("bn", round(col("usd") / 1e9, 2))
     .select("hqla_level", "bn", "positions")
     .orderBy("hqla_level")
     .show()

    val tCalcEnd = System.currentTimeMillis()
    val executionSeconds = (tCalcEnd - tTotalStart) / 1000.0
    val ts = Instant.now().toString

    // ── Write Results ─────────────────────────────────────────
    val tWriteStart = System.currentTimeMillis()

    val resultsDf = lcrDf.select(
      lit(FRAMEWORK).alias("framework"),
      col("entity_id"),
      col("currency"),
      col("total_hqla_usd"),
      col("total_outflows_usd"),
      col("total_inflows_capped_usd"),
      col("net_cash_outflows_usd"),
      col("lcr_ratio"),
      col("lcr_pct"),
      col("lcr_compliant"),
      lit(executionSeconds).alias("execution_seconds"),
      lit(ts).cast("timestamp").alias("execution_timestamp"),
      lit(DATA_MODE).alias("data_mode")
    )

    spark.sql(
      s"DELETE FROM $DATABASE.RESULTS.LCR_FRAMEWORK_RESULTS " +
      s"WHERE framework = '$FRAMEWORK' AND data_mode = '$DATA_MODE'"
    )
    resultsDf.write.mode("append").saveAsTable(s"$DATABASE.RESULTS.LCR_FRAMEWORK_RESULTS")

    val rowsWritten = resultsDf.count()
    val tEnd        = System.currentTimeMillis()

    println(s"\n${"=" * 60}")
    println(s" $FRAMEWORK LCR COMPLETE ✓")
    println(s"${"=" * 60}")
    println(s" Spark session start:  ${(tSparkReady - tTotalStart) / 1000.0}s")
    println(s" Data load:            ${(tLoadEnd   - tLoadStart)   / 1000.0}s")
    println(s" Calculation:          ${(tCalcEnd   - tLoadEnd)     / 1000.0}s")
    println(s" Write to results:     ${(tEnd       - tWriteStart)  / 1000.0}s")
    println(s" Total:                ${(tEnd       - tTotalStart)  / 1000.0}s")
    println(s" Rows written:         $rowsWritten")
    println(s" Table:                $DATABASE.RESULTS.LCR_FRAMEWORK_RESULTS")
    println(s" Framework:            $FRAMEWORK")

    spark.stop()
  }
}
