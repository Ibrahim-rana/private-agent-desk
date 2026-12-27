"""Daily health of the agent, from its event log, with Apache Spark.

    spark-submit analytics/daily_metrics.py events.jsonl metrics/
"""
import sys

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import BooleanType, IntegerType, LongType, StringType, StructField, StructType

SCHEMA = StructType([
    StructField("enquiry_id", LongType()), StructField("desk", StringType()), StructField("status", StringType()),
    StructField("drafted", BooleanType()), StructField("unchanged", BooleanType()), StructField("day", StringType()), StructField("kind", StringType()),
    StructField("name", StringType()), StructField("ok", BooleanType()), StructField("ms", IntegerType()),
    StructField("tokens_in", IntegerType()), StructField("tokens_out", IntegerType())])


def daily(events: DataFrame) -> DataFrame:
    # First one row per enquiry, so a chatty enquiry does not count more than a quick one.
    per_enquiry = events.groupBy("day", "desk", "enquiry_id").agg(
        F.first("status").alias("status"),
        F.first("drafted").alias("drafted"),
        F.first("unchanged").alias("unchanged"),
        F.sum(F.when(F.col("kind") == "model", F.col("ms")).otherwise(0)).alias("model_ms"),
        F.sum(F.col("tokens_in") + F.col("tokens_out")).alias("tokens"),
        F.sum(F.when((F.col("kind") == "tool") & ~F.col("ok"), 1).otherwise(0)).alias("tool_errors"),
        F.max(F.when((F.col("name") == "grounding") & ~F.col("ok"), 1).otherwise(0)).alias("caught"))
    sent_draft = (F.col("status") == "sent") & F.col("drafted")
    return per_enquiry.groupBy("day", "desk").agg(
        F.count("*").alias("enquiries"),
        F.round(F.avg((~F.col("drafted")).cast("int")), 3).alias("handed_over_rate"),
        F.round(F.avg(F.when(sent_draft, F.col("unchanged").cast("int"))), 3).alias("sent_unchanged_rate"),
        F.sum("caught").alias("drafts_stopped_by_checks"),
        F.sum("tool_errors").alias("tool_errors"),
        F.expr("percentile(model_ms, 0.95)").cast("int").alias("p95_model_ms"),
        F.sum("tokens").alias("tokens")).orderBy("day", "desk")


if __name__ == "__main__":
    spark = SparkSession.builder.appName("agent-daily-metrics").config("spark.ui.enabled", "false").getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    result = daily(spark.read.schema(SCHEMA).json(sys.argv[1]))
    result.write.mode("overwrite").partitionBy("day").parquet(sys.argv[2])
    result.show(50, truncate=False)
    spark.stop()
