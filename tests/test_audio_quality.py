import json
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


def test_compressed_audio_without_ffprobe_keeps_portable_dependency_light(tmp_path):
    path = tmp_path / "sample.mp3"
    path.write_bytes(b"ID3" + b"x" * 400)
    report = inspect_audio_file(path, ffprobe_path="", ffmpeg_path="")
    assert report["status"] == "passed"
    assert report["duration_seconds"] is None
    assert "ffmpeg" in report["note"].lower()


def test_compressed_audio_runs_ffprobe_and_ffmpeg_waveform_qc(tmp_path, monkeypatch):
    import subprocess

    path = tmp_path / "sample.mp3"
    path.write_bytes(b"not-decoded-by-test")
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args[0])
        if args[0] == "probe-test":
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps({
                "format": {"duration": "12.5", "format_name": "mp3"},
                "streams": [{"codec_type": "audio", "codec_name": "mp3",
                             "sample_rate": "44100", "channels": 2}],
            }), stderr="")
        return subprocess.CompletedProcess(args, 0, stdout="",
            stderr="max_volume: -0.5 dB\nmean_volume: -22.0 dB\nsilence_duration: 2.5")

    monkeypatch.setattr(subprocess, "run", fake_run)
    report = inspect_audio_file(path, ffprobe_path="probe-test", ffmpeg_path="ffmpeg-test")
    assert calls == ["probe-test", "ffmpeg-test"]
    assert report["duration_seconds"] == 12.5
    assert report["codec"] == "mp3"
    assert report["peak_dbfs"] == -0.5
    codes = {issue["code"] for issue in report["issues"]}
    assert "clipping_risk" in codes
    assert "long_silence" in codes
    assert "compressed_decode" in report["checks"]


def test_compressed_audio_detects_decode_failure(tmp_path, monkeypatch):
    import subprocess

    path = tmp_path / "broken.m4a"
    path.write_bytes(b"not-audio")

    def fake_run(args, **kwargs):
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="invalid data")

    monkeypatch.setattr(subprocess, "run", fake_run)
    report = inspect_audio_file(path, ffprobe_path="probe-test", ffmpeg_path="ffmpeg-test")
    assert report["status"] == "error"
    assert any(issue["code"] == "invalid_compressed_audio" for issue in report["issues"])


def test_chunk_metadata_flags_missing_invalid_and_duration_outliers():
    report = analyze_chunk_metadata([
        {"duration_seconds": 2}, {"duration_seconds": 2.1},
        {"duration_seconds": 1.9}, {"duration_seconds": 20},
        {"duration_seconds": None}, {"duration_seconds": 0},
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
