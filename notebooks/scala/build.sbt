name         := "liquidity-calcs-scala"
version      := "1.0.0"
scalaVersion := "2.12.18"

val sparkVersion = "3.5.6"

libraryDependencies ++= Seq(
  "org.apache.spark" %% "spark-connect-client-jvm" % sparkVersion
)

resolvers += Resolver.mavenCentral

assembly / assemblyMergeStrategy := {
  case PathList("META-INF", xs @ _*) => MergeStrategy.discard
  case "reference.conf"              => MergeStrategy.concat
  case _                             => MergeStrategy.first
}

assembly / assemblyJarName := "liquidity-calcs-scala.jar"
