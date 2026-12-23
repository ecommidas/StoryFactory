"""Opt-in smoke test against a real, separately configured TTS-Story service.

Set STORYFACTORY_TTS_E2E=1 plus URL, engine and voice-assignment environment
variables to run. It submits exactly one short job and never auto-retries.
"""
import json
import os
import time

import pytest

from storyfactory.audio_production import TTSStoryClient
from storyfactory.audio_quality import inspect_audio_file


_ENABLED = os.getenv("STORYFACTORY_TTS_E2E") == "1"
pytestmark = pytest.mark.skipif(not _ENABLED, reason="Set STORYFACTORY_TTS_E2E=1 to enable live TTS test")


def test_real_tts_story_generate_download_and_quality_check(tmp_path):
    base_url = os.environ["STORYFACTORY_TTS_E2E_URL"]
    engine_id = os.environ["STORYFACTORY_TTS_E2E_ENGINE"]
    voice_json = os.environ["STORYFACTORY_TTS_E2E_VOICES"]
    api_key = os.getenv("STORYFACTORY_TTS_E2E_API_KEY", "")
    timeout = int(os.getenv("STORYFACTORY_TTS_E2E_TIMEOUT", "300"))
    voices = json.loads(voice_json)
    assert isinstance(voices, dict) and voices

    client = TTSStoryClient(base_url, api_key, timeout=30)
    status = client.status()
    assert isinstance(status, dict)
    engine_status = client.engines()
    assert engine_status is not None

    # A deliberately short, original test passage; the test submits only once.
    text = "[narrator]This is a short audio production test. The narrator speaks clearly.[/narrator]"
    job = client.generate(
        text, engine_id, voices, output_format="mp3",
        split_by_chapter=False, generate_full_story=True,
    )
    job_id = job["job_id"]
    deadline = time.monotonic() + max(30, min(timeout, 1800))
    final_state = None
    while time.monotonic() < deadline:
        final_state = client.job_details(job_id)
        raw = str(final_state.get("status", "running")).lower()
        if raw in {"completed", "complete", "success"}:
            break
        if raw in {"failed", "error"}:
            pytest.fail(f"TTS-Story job {job_id} failed: {final_state.get('error', raw)}")
        time.sleep(3)
    else:
        pytest.fail(f"TTS-Story job {job_id} did not complete within the configured timeout")

    output = tmp_path / f"tts-e2e-{job_id}.mp3"
    client.download(job_id, output)
    assert output.is_file() and output.stat().st_size > 256
    report = inspect_audio_file(output)
    assert report["status"] != "error", report
    assert report["duration_seconds"] is None or report["duration_seconds"] > 0
