package com.snowflake.liquidity

import org.apache.spark.sql.SparkSession
import org.apache.spark.sql.functions._
import java.time.Instant

object ScalaNSFR {
  val FRAMEWORK = "SCALA_SPARK"; val DB = "LIQUIDITY_DEMO"
  def main(args: Array[String]): Unit = {
    val t = System.currentTimeMillis()
    val spark = SparkSession.builder().appName("NSFR_Scala").getOrCreate()
    val ts    = Instant.now().toString
    val nsfr  = spark.sql(s"SELECT * FROM $DB.GOLD.NSFR_COMPONENTS")
    val asf   = nsfr.filter(col("side")==="ASF").groupBy("entity_id","currency").agg(sum("stable_funding_usd").alias("total_asf_usd"))
    val rsf   = nsfr.filter(col("side")==="RSF").groupBy("entity_id","currency").agg(sum("stable_funding_usd").alias("total_rsf_usd"))
    val res   = asf.join(rsf,Seq("entity_id","currency"),"inner")
      .withColumn("nsfr_ratio",    col("total_asf_usd")/col("total_rsf_usd"))
      .withColumn("nsfr_pct",      round(col("nsfr_ratio")*100.0,1))
      .withColumn("nsfr_compliant",col("nsfr_ratio")>=lit(1.0))
    val secs = (System.currentTimeMillis()-t)/1000.0
    spark.sql(s"DELETE FROM $DB.RESULTS.NSFR_FRAMEWORK_RESULTS WHERE framework='$FRAMEWORK'")
    res.select(lit(FRAMEWORK).alias("framework"),col("entity_id"),col("currency"),col("total_asf_usd"),col("total_rsf_usd"),col("nsfr_ratio"),col("nsfr_pct"),col("nsfr_compliant"),lit(secs).alias("execution_seconds"),lit(ts).cast("timestamp").alias("execution_timestamp"),lit("TABLE").alias("data_mode")).write.mode("append").saveAsTable(s"$DB.RESULTS.NSFR_FRAMEWORK_RESULTS")
    val g = res.agg(sum("total_asf_usd").alias("a"),sum("total_rsf_usd").alias("r")).withColumn("p",round(col("a")/col("r")*100.0,1)).collect()(0)
    println(s"SCALA_SPARK NSFR=${g.getAs[Double]("p")}%  COMPLETE ✓  (${secs}s)")
    spark.stop()
  }
}

object ScalaRatios {
  val FRAMEWORK = "SCALA_SPARK"; val DB = "LIQUIDITY_DEMO"
  def main(args: Array[String]): Unit = {
    val t  = System.currentTimeMillis()
    val spark = SparkSession.builder().appName("Ratios_Scala").getOrCreate()
    val ts = Instant.now().toString
    val res = spark.sql(s"SELECT * FROM $DB.GOLD.TRADITIONAL_RATIO_INPUTS")
      .filter(col("current_liabilities_usd")>lit(0))
      .withColumn("current_ratio",round(col("current_assets_usd")/col("current_liabilities_usd"),3))
      .withColumn("quick_ratio",  round(col("quick_assets_usd")/col("current_liabilities_usd"),3))
      .withColumn("cash_ratio",   round(col("cash_and_equivalents_usd")/col("current_liabilities_usd"),3))
    val secs = (System.currentTimeMillis()-t)/1000.0
    spark.sql(s"DELETE FROM $DB.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS WHERE framework='$FRAMEWORK'")
    res.select(lit(FRAMEWORK).alias("framework"),col("entity_id"),col("currency"),col("current_ratio"),col("quick_ratio"),col("cash_ratio"),lit(secs).alias("execution_seconds"),lit(ts).cast("timestamp").alias("execution_timestamp"),lit("TABLE").alias("data_mode")).write.mode("append").saveAsTable(s"$DB.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS")
    println(s"SCALA_SPARK Ratios COMPLETE ✓  (${secs}s)")
    spark.stop()
  }
}

object ScalaWAMWAL {
  val FRAMEWORK = "SCALA_SPARK"; val DB = "LIQUIDITY_DEMO"
  def main(args: Array[String]): Unit = {
    val t  = System.currentTimeMillis()
    val spark = SparkSession.builder().appName("WAMWAL_Scala").getOrCreate()
    val ts = Instant.now().toString
    val res = spark.sql(s"SELECT * FROM $DB.GOLD.WAM_WAL_INPUTS")
      .groupBy("entity_id","currency","hqla_level")
      .agg(sum("wam_numerator").alias("wn"),sum("wal_numerator").alias("ln"),sum("total_market_value_usd").alias("mv"))
      .withColumn("wam_years",round(col("wn")/col("mv")/lit(365.0),2))
      .withColumn("wal_years",round(col("ln")/col("mv")/lit(365.0),2))
    val secs = (System.currentTimeMillis()-t)/1000.0
    spark.sql(s"DELETE FROM $DB.RESULTS.WAM_WAL_FRAMEWORK_RESULTS WHERE framework='$FRAMEWORK'")
    res.select(lit(FRAMEWORK).alias("framework"),col("entity_id"),col("currency"),col("hqla_level"),col("wam_years"),col("wal_years"),col("mv").alias("total_market_value_usd"),lit(secs).alias("execution_seconds"),lit(ts).cast("timestamp").alias("execution_timestamp"),lit("TABLE").alias("data_mode")).write.mode("append").saveAsTable(s"$DB.RESULTS.WAM_WAL_FRAMEWORK_RESULTS")
    println(s"SCALA_SPARK WAM/WAL COMPLETE ✓  (${secs}s)")
    spark.stop()
  }
}
