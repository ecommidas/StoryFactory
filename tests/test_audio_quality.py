import wave

from storyfactory.audio_quality import (
    analyze_chunk_metadata,
    build_quality_report,
    inspect_audio_file,
)


def _write_wav(path, samples):
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(8000)
        audio.writeframes(samples)


def test_inspect_audio_file_reports_missing_and_empty(tmp_path):
    missing = inspect_audio_file(tmp_path / "missing.mp3")
    assert missing["status"] == "error"
    assert missing["issues"][0]["code"] == "missing_file"

    empty_path = tmp_path / "empty.mp3"
    empty_path.write_bytes(b"")
    empty = inspect_audio_file(empty_path)
    assert empty["status"] == "error"
    assert empty["issues"][0]["code"] == "empty_file"


def test_inspect_wav_detects_digital_silence(tmp_path):
    path = tmp_path / "silence.wav"
    _write_wav(path, b"\x00\x00" * 8000)
    report = inspect_audio_file(path)
    assert report["duration_seconds"] == 1.0
    assert report["status"] == "error"
    assert any(issue["code"] == "digital_silence" for issue in report["issues"])


def test_inspect_wav_accepts_nonzero_pcm(tmp_path):
    path = tmp_path / "speech.wav"
    _write_wav(path, b"\x01\x00" * 8000)
    report = inspect_audio_file(path)
    assert report["status"] == "passed"
    assert "wav_header" in report["checks"]
    assert "nonzero_pcm" in report["checks"]


def test_compressed_audio_is_checked_without_claiming_waveform_analysis(tmp_path):
    path = tmp_path / "sample.mp3"
    path.write_bytes(b"ID3" + b"x" * 400)
    report = inspect_audio_file(path)
    assert report["status"] == "passed"
    assert report["duration_seconds"] is None
    assert "waveform" in report["note"]


def test_chunk_metadata_flags_missing_invalid_and_duration_outliers():
    report = analyze_chunk_metadata([
        {"duration_seconds": 2},
        {"duration_seconds": 2.1},
        {"duration_seconds": 1.9},
        {"duration_seconds": 20},
        {"duration_seconds": None},
        {"duration_seconds": 0},
    ])
    codes = {issue["code"] for issue in report["issues"]}
    assert report["chunk_count"] == 6
    assert report["timed_chunk_count"] == 4
    assert "missing_chunk_duration" in codes
    assert "invalid_chunk_duration" in codes
    assert "chunk_duration_outlier" in codes
    assert report["status"] == "warning"


def test_build_quality_report_aggregates_file_and_chunk_issues(tmp_path):
    path = tmp_path / "silent.wav"
    _write_wav(path, b"\x00\x00" * 8000)
    report = build_quality_report([path], [{"duration_seconds": None}])
    assert report["status"] == "error"
    assert report["file_count"] == 1
    assert report["chunks"]["chunk_count"] == 1
