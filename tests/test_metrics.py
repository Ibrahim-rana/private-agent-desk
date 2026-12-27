import json

import pytest

pytest.importorskip("pyspark")
from pyspark.sql import SparkSession  # noqa: E402

from analytics.daily_metrics import SCHEMA, daily  # noqa: E402


@pytest.fixture(scope="module")
def spark():
    s = SparkSession.builder.master("local[2]").config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "2").getOrCreate()
    yield s
    s.stop()


def test_daily_numbers(spark, tmp_path):
    def e(i, kind, name, ok=True, ms=0, status="sent", drafted=True, unchanged=True):
        return dict(enquiry_id=i, desk="tutoring", status=status, drafted=drafted, unchanged=unchanged, day="2026-12-27", kind=kind, name=name,
                    ok=ok, ms=ms, tokens_in=10, tokens_out=5)
    rows = [e(1, "model", "chat", ms=100), e(1, "tool", "look_up", ok=False), e(1, "model", "chat", ms=300),
            e(2, "model", "chat", ms=1000, unchanged=False), e(2, "check", "grounding", ok=False),
            e(3, "check", "screen", ok=False, drafted=False, unchanged=False)]   # a person wrote and sent this one
    path = tmp_path / "events.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows))
    r = daily(spark.read.schema(SCHEMA).json(str(path))).collect()[0].asDict()
    assert (r["enquiries"], r["handed_over_rate"], r["sent_unchanged_rate"]) == (3, 0.333, 0.5)
    assert (r["tool_errors"], r["drafts_stopped_by_checks"], r["p95_model_ms"], r["tokens"]) == (1, 1, 940, 90)
