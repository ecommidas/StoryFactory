from types import SimpleNamespace

from storyfactory.providers import _read_usage


def test_openai_compatible_usage_is_normalized():
    response = SimpleNamespace(usage=SimpleNamespace(
        prompt_tokens=120, completion_tokens=80, total_tokens=200))
    assert _read_usage(response, "openai") == {
        "input_tokens": 120, "output_tokens": 80, "total_tokens": 200,
    }


def test_gemini_usage_is_normalized():
    response = SimpleNamespace(usage_metadata=SimpleNamespace(
        prompt_token_count=50, candidates_token_count=25, total_token_count=75))
    assert _read_usage(response, "gemini") == {
        "input_tokens": 50, "output_tokens": 25, "total_tokens": 75,
    }


def test_missing_usage_is_reported_as_unavailable():
    assert _read_usage(SimpleNamespace(), "openai") is None
