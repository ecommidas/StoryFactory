"""Lightweight, deterministic audio QC for Story Factory outputs.

No network calls and no heavyweight audio stack. WAV files receive basic PCM
checks; compressed formats receive filesystem/metadata checks only.
"""
from __future__ import annotations

import math
import statistics
import wave
from pathlib import Path


def inspect_audio_file(path):
    target = Path(path)
    issues = []
    result = {
        "path": str(target),
        "exists": target.is_file(),
        "size_bytes": 0,
        "format": target.suffix.lower().lstrip("."),
        "duration_seconds": None,
        "checks": [],
        "issues": issues,
    }
    if not target.is_file():
        issues.append(_issue("error", "missing_file", "Không tìm thấy file audio."))
        result["status"] = _status(issues)
        return result
    try:
        size = target.stat().st_size
    except OSError as exc:
        issues.append(_issue("error", "stat_failed", f"Không đọc được metadata file: {exc}"))
        return result
    result["size_bytes"] = size
    if size == 0:
        issues.append(_issue("error", "empty_file", "File audio có dung lượng 0 byte."))
        result["status"] = _status(issues)
        return result
    result["checks"].append("file_exists")
    if size < 256:
        issues.append(_issue("warning", "very_small_file", "File rất nhỏ; có thể là output lỗi hoặc bị cắt cụt."))
    if result["format"] == "wav":
        _inspect_wav(target, result)
    else:
        result["checks"].append("container_file_present")
        result["note"] = (
            "Đã kiểm tra file và dung lượng. Chưa phân tích waveform/silence cho định dạng nén "
            "để tránh thêm dependency giải mã audio vào Portable EXE."
        )
    result["status"] = _status(issues)
    return result


def _inspect_wav(path, result):
    try:
        with wave.open(str(path), "rb") as audio:
            frames = audio.getnframes()
            rate = audio.getframerate()
            width = audio.getsampwidth()
            channels = audio.getnchannels()
            if rate <= 0 or channels <= 0 or width not in (1, 2, 3, 4):
                raise wave.Error("Thông số PCM không hợp lệ")
            duration = frames / float(rate)
            result["duration_seconds"] = round(duration, 3)
            result["sample_rate"] = rate
            result["channels"] = channels
            result["sample_width_bytes"] = width
            result["checks"].append("wav_header")
            if frames == 0 or duration <= 0:
                result["issues"].append(_issue("error", "no_audio_frames", "WAV không có frame audio."))
                return
            raw = audio.readframes(frames)
        if not raw:
            result["issues"].append(_issue("error", "no_audio_data", "WAV không chứa dữ liệu PCM."))
            return
        if not any(raw):
            result["issues"].append(_issue("error", "digital_silence", "WAV chỉ chứa mẫu số 0 (digital silence)."))
        else:
            result["checks"].append("nonzero_pcm")
        if duration < 0.25:
            result["issues"].append(_issue("warning", "very_short_audio", "Audio ngắn hơn 0,25 giây."))
    except (wave.Error, EOFError, OSError) as exc:
        result["issues"].append(_issue("error", "invalid_wav", f"Không đọc được WAV: {exc}"))


def analyze_chunk_metadata(chunks, *, duration_ratio=3.0):
    """Flag missing timing and duration outliers without downloading chunk audio."""
    items = [chunk for chunk in (chunks or []) if isinstance(chunk, dict)]
    durations = []
    missing_duration = []
    invalid_duration = []
    for index, chunk in enumerate(items):
        value = chunk.get("duration_seconds")
        try:
            number = float(value)
        except (TypeError, ValueError):
            missing_duration.append(index)
            continue
        if not math.isfinite(number) or number <= 0:
            invalid_duration.append(index)
            continue
        durations.append((index, number))
    valid_values = [value for _, value in durations]
    median = statistics.median(valid_values) if valid_values else None
    outliers = []
    if median and median > 0:
        for index, value in durations:
            if value > median * duration_ratio or value < median / duration_ratio:
                outliers.append({"index": index, "duration_seconds": value})
    issues = []
    if not items:
        issues.append(_issue("warning", "no_chunks", "Không có metadata chunk để kiểm tra."))
    if missing_duration:
        issues.append(_issue("warning", "missing_chunk_duration",
                             f"{len(missing_duration)} chunk chưa có thông tin thời lượng."))
    if invalid_duration:
        issues.append(_issue("warning", "invalid_chunk_duration",
                             f"{len(invalid_duration)} chunk có thời lượng không hợp lệ."))
    if outliers:
        issues.append(_issue("warning", "chunk_duration_outlier",
                             f"{len(outliers)} chunk có thời lượng lệch đáng kể so với median."))
    return {
        "chunk_count": len(items),
        "timed_chunk_count": len(durations),
        "missing_duration_indices": missing_duration,
        "invalid_duration_indices": invalid_duration,
        "median_duration_seconds": round(median, 3) if median is not None else None,
        "duration_outliers": outliers,
        "issues": issues,
        "status": _status(issues),
        "note": "Phân tích metadata; không đánh giá phát âm, ngữ điệu hay độ tự nhiên của giọng đọc.",
    }


def build_quality_report(paths=(), chunks=()):
    files = [inspect_audio_file(path) for path in paths]
    chunk_report = analyze_chunk_metadata(chunks)
    issues = [issue for item in files for issue in item["issues"]] + chunk_report["issues"]
    return {
        "status": _status(issues),
        "file_count": len(files),
        "files": files,
        "chunks": chunk_report,
        "issues": issues,
    }


def _issue(severity, code, message):
    return {"severity": severity, "code": code, "message": message}


def _status(issues):
    severities = {item.get("severity") for item in issues}
    if "error" in severities:
        return "error"
    if "warning" in severities:
        return "warning"
    return "passed"
