package com.snowflake.liquidity

import org.apache.spark.sql.SparkSession
import org.apache.spark.sql.functions._
import java.time.Instant

/**
 * SPEC 4.6-4.8: NSFR + Traditional Ratios + WAM/WAL — Scala Spark
 */
object NSFRRatiosWAMWAL {

  val FRAMEWORK = "SCALA_SPARK"
  val DATABASE  = "LIQUIDITY_DEMO"
  val DATA_MODE = sys.env.getOrElse("LCR_DATA_MODE", "TABLE")

  def main(args: Array[String]): Unit = {
    val tStart = System.currentTimeMillis()
    println(s"${"="*60}\n NSFR + Ratios + WAM/WAL — $FRAMEWORK\n${"="*60}")

    val spark = SparkSession.builder().appName("NSFR_Ratios_WAMWAL_Scala").getOrCreate()
    import spark.implicits._
    val ts = Instant.now().toString

    val nsfrDf   = spark.sql(s"SELECT * FROM $DATABASE.GOLD.NSFR_COMPONENTS")
    val ratiosDf = spark.sql(s"SELECT * FROM $DATABASE.GOLD.TRADITIONAL_RATIO_INPUTS")
    val wamDf    = spark.sql(s"SELECT * FROM $DATABASE.GOLD.WAM_WAL_INPUTS")

    // ── NSFR ──────────────────────────────────────────────
    val asfDf = nsfrDf.filter(col("side") === "ASF").groupBy("entity_id","currency")
      .agg(sum("stable_funding_usd").alias("total_asf_usd"))
    val rsfDf = nsfrDf.filter(col("side") === "RSF").groupBy("entity_id","currency")
      .agg(sum("stable_funding_usd").alias("total_rsf_usd"))
    val nsfrResult = asfDf.join(rsfDf, Seq("entity_id","currency"), "inner")
      .withColumn("nsfr_ratio",     col("total_asf_usd") / col("total_rsf_usd"))
      .withColumn("nsfr_pct",       round(col("nsfr_ratio") * 100.0, 1))
      .withColumn("nsfr_compliant", col("nsfr_ratio") >= lit(1.0))
    val gn = nsfrResult.agg(sum("total_asf_usd").alias("a"), sum("total_rsf_usd").alias("r"))
      .withColumn("p", round(col("a")/col("r")*100.0,1))
    val gnRow = gn.collect()(0)
    println(s"NSFR: ASF=${"%.1f".format(gnRow.getAs[Double]("a")/1e9)}B  NSFR=${gnRow.getAs[Double]("p")}%")
    val execSecs1 = (System.currentTimeMillis() - tStart) / 1000.0
    spark.sql(s"DELETE FROM $DATABASE.RESULTS.NSFR_FRAMEWORK_RESULTS WHERE framework='$FRAMEWORK'")
    nsfrResult.select(lit(FRAMEWORK).alias("framework"), col("entity_id"), col("currency"),
      col("total_asf_usd"), col("total_rsf_usd"), col("nsfr_ratio"), col("nsfr_pct"), col("nsfr_compliant"),
      lit(execSecs1).alias("execution_seconds"), lit(ts).cast("timestamp").alias("execution_timestamp"),
      lit(DATA_MODE).alias("data_mode")
    ).write.mode("append").saveAsTable(s"$DATABASE.RESULTS.NSFR_FRAMEWORK_RESULTS")

    // ── Traditional Ratios ────────────────────────────────
    val ratiosResult = ratiosDf
      .withColumn("current_ratio", round(col("current_assets_usd")      / col("current_liabilities_usd"), 3))
      .withColumn("quick_ratio",   round(col("quick_assets_usd")         / col("current_liabilities_usd"), 3))
      .withColumn("cash_ratio",    round(col("cash_and_equivalents_usd") / col("current_liabilities_usd"), 3))
    ratiosResult.select("entity_id","currency","current_ratio","quick_ratio","cash_ratio").show(10, truncate = false)
    val execSecs2 = (System.currentTimeMillis() - tStart) / 1000.0
    spark.sql(s"DELETE FROM $DATABASE.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS WHERE framework='$FRAMEWORK'")
    ratiosResult.select(lit(FRAMEWORK).alias("framework"), col("entity_id"), col("currency"),
      col("current_ratio"), col("quick_ratio"), col("cash_ratio"),
      lit(execSecs2).alias("execution_seconds"), lit(ts).cast("timestamp").alias("execution_timestamp"),
      lit(DATA_MODE).alias("data_mode")
    ).write.mode("append").saveAsTable(s"$DATABASE.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS")

    // ── WAM / WAL ─────────────────────────────────────────
    val wamResult = wamDf.groupBy("entity_id","currency","hqla_level")
      .agg(sum("wam_numerator").alias("wn"), sum("wal_numerator").alias("ln"), sum("total_market_value_usd").alias("mv"))
      .withColumn("wam_years", round(col("wn")/col("mv")/lit(365.0), 2))
      .withColumn("wal_years", round(col("ln")/col("mv")/lit(365.0), 2))
    wamResult.select("entity_id","currency","hqla_level","wam_years","wal_years").show(12, truncate = false)
    val execSecs3 = (System.currentTimeMillis() - tStart) / 1000.0
    spark.sql(s"DELETE FROM $DATABASE.RESULTS.WAM_WAL_FRAMEWORK_RESULTS WHERE framework='$FRAMEWORK'")
    wamResult.select(lit(FRAMEWORK).alias("framework"), col("entity_id"), col("currency"), col("hqla_level"),
      col("wam_years"), col("wal_years"), col("mv").alias("total_market_value_usd"),
      lit(execSecs3).alias("execution_seconds"), lit(ts).cast("timestamp").alias("execution_timestamp"),
      lit(DATA_MODE).alias("data_mode")
    ).write.mode("append").saveAsTable(s"$DATABASE.RESULTS.WAM_WAL_FRAMEWORK_RESULTS")

    println(s"\n$FRAMEWORK NSFR+Ratios+WAM/WAL COMPLETE ✓  (${"%.1f".format((System.currentTimeMillis()-tStart)/1000.0)}s)")
    spark.stop()
  }
}
