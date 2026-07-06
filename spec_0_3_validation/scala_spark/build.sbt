name := "liquidity-demo-scala"
version := "0.1.0"
scalaVersion := "2.12.18"

// Spark dependencies (provided scope for deployment - included in cluster)
val sparkVersion = "3.5.6"

libraryDependencies ++= Seq(
  // Spark Connect JVM client (brings Spark Connect protocol support)
  "org.apache.spark" %% "spark-connect-client-jvm" % sparkVersion
  // snowpark-connect-java-client is in lib/ as an unmanaged JAR
  // (Snowflake's POM has a ${scala.binary.version} bug that breaks SBT resolution)
)

resolvers ++= Seq(
  Resolver.mavenCentral,
  "Sonatype Central" at "https://central.sonatype.com/repository/maven-central/"
)

assembly / assemblyMergeStrategy := {
  case PathList("META-INF", xs @ _*) => MergeStrategy.discard
  case "reference.conf"              => MergeStrategy.concat
  case _                             => MergeStrategy.first
}

// Output JAR name
assembly / assemblyJarName := "liquidity-calcs.jar"
