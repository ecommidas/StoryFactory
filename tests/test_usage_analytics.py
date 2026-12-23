from storyfactory.usage_analytics import summarize_usage


def test_usage_analytics_aggregates_generation_and_benchmark_records():
    result = summarize_usage(
        generation_records=[{
            "provider_id": "gemini", "model_id": "flash", "task_type": "chapter",
            "status": "success", "duration_ms": 1200,
            "usage_json": '{"input_tokens": 100, "output_tokens": 50, "total_tokens": 150}',
        }],
        benchmark_attempts=[{
            "provider_id": "groq", "model_id": "oss", "stage": "evaluation",
            "status": "failed", "duration_ms": 300,
            "usage_json": "null",
        }],
    )
    assert result["totals"]["calls"] == 2
    assert result["totals"]["success"] == 1
    assert result["totals"]["errors"] == 1
    assert result["totals"]["total_tokens"] == 150
    assert result["totals"]["usage_unavailable"] == 1
    assert result["totals"]["duration_ms"] == 1500
    assert result["by_model_task"][0]["provider"] == "gemini"


def test_usage_analytics_handles_invalid_and_negative_usage_without_inventing_cost():
    result = summarize_usage([{
        "provider_id": "p", "model_id": "m", "task_type": "outline",
        "status": "success", "duration_ms": -10,
        "usage_json": '{"input_tokens": -5, "output_tokens": "bad"}',
    }])
    assert result["totals"]["input_tokens"] == 0
    assert result["totals"]["output_tokens"] == 0
    assert result["totals"]["total_tokens"] == 0
    assert result["totals"]["usage_unavailable"] == 0
    assert "cost" not in result["totals"]


def test_usage_analytics_accepts_dict_usage_and_missing_metadata():
    result = summarize_usage([
        {"provider_id": "p", "model_id": "m", "task_type": "outline",
         "status": "completed", "usage": {"input_tokens": 7, "output_tokens": 3}},
        {"provider_id": "p", "model_id": "m", "task_type": "chapter",
         "status": "running", "usage_json": "not-json"},
    ])
    assert result["totals"]["total_tokens"] == 10
    assert result["totals"]["usage_unavailable"] == 1
