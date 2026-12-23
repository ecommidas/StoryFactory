"""Deterministic audio QC with optional FFmpeg decoding.

The base Portable build has no audio-decoding dependency. When ffprobe/ffmpeg
are installed separately, compressed files receive metadata, decode, silence,
level and clipping-risk checks. No audio is uploaded or modified.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import statistics
import subprocess
import wave
from pathlib import Path


def inspect_audio_file(path, *, ffprobe_path=None, ffmpeg_path=None, timeout=120):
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
        result["status"] = _status(issues)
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
        _inspect_compressed(
            target, result,
            ffprobe_path=ffprobe_path,
            ffmpeg_path=ffmpeg_path,
            timeout=timeout,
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


def _inspect_compressed(path, result, *, ffprobe_path=None, ffmpeg_path=None, timeout=120):
    probe = (shutil.which("ffprobe") if ffprobe_path is None else (ffprobe_path or None))
    decoder = (shutil.which("ffmpeg") if ffmpeg_path is None else (ffmpeg_path or None))
    if not probe:
        result["checks"].append("container_file_present")
        result["note"] = "Chỉ kiểm tra file/dung lượng. Cài FFmpeg (ffprobe + ffmpeg) để phân tích metadata và waveform cho MP3/M4A/OGG."
        return
    try:
        completed = subprocess.run(
            [probe, "-v", "error", "-show_entries",
             "format=duration,format_name:stream=codec_type,codec_name,sample_rate,channels",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=min(max(int(timeout), 1), 120),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        result["issues"].append(_issue("warning", "ffprobe_unavailable", f"Không chạy được ffprobe: {exc}"))
        return
    if completed.returncode != 0:
        result["issues"].append(_issue("error", "invalid_compressed_audio", "ffprobe không đọc được container audio."))
        return
    try:
        metadata = json.loads(completed.stdout or "{}")
        streams = [item for item in metadata.get("streams", []) if item.get("codec_type") == "audio"]
        if not streams:
            raise ValueError("missing audio stream")
        stream = streams[0]
        duration = float(metadata.get("format", {}).get("duration", 0))
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("invalid duration")
        result["duration_seconds"] = round(duration, 3)
        result["codec"] = stream.get("codec_name")
        result["sample_rate"] = int(stream["sample_rate"]) if stream.get("sample_rate") else None
        result["channels"] = int(stream["channels"]) if stream.get("channels") else None
        result["container"] = metadata.get("format", {}).get("format_name")
        result["checks"].append("compressed_metadata")
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        result["issues"].append(_issue("error", "invalid_audio_metadata", "Container không có metadata audio hợp lệ."))
        return
    if not decoder:
        result["note"] = "Đã đọc metadata bằng ffprobe; chưa có ffmpeg để decode waveform."
        return
    try:
        decoded = subprocess.run(
            [decoder, "-hide_banner", "-nostats", "-v", "info", "-i", str(path),
             "-map", "0:a:0", "-vn", "-af",
             "volumedetect,silencedetect=noise=-50dB:d=2",
             "-f", "null", "-"],
            capture_output=True, text=True, timeout=min(max(int(timeout), 1), 120),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        result["issues"].append(_issue("warning", "ffmpeg_unavailable", f"Không chạy được ffmpeg: {exc}"))
        return
    if decoded.returncode != 0:
        result["issues"].append(_issue("error", "audio_decode_failed", "ffmpeg không giải mã được audio hoàn chỉnh."))
        return
    log = (decoded.stderr or "") + "\n" + (decoded.stdout or "")
    max_match = re.search(r"max_volume:\\s*(-?inf|[-+]?\\d+(?:\\.\\d+)?)\\s*dB", log, re.I)
    mean_match = re.search(r"mean_volume:\\s*(-?inf|[-+]?\\d+(?:\\.\\d+)?)\\s*dB", log, re.I)
    if not max_match:
        result["issues"].append(_issue("warning", "waveform_metrics_missing", "ffmpeg không trả về chỉ số mức âm thanh."))
        return
    max_volume = float("-inf") if max_match.group(1).lower() == "-inf" else float(max_match.group(1))
    mean_volume = None
    if mean_match:
        mean_volume = float("-inf") if mean_match.group(1).lower() == "-inf" else float(mean_match.group(1))
    result["peak_dbfs"] = max_volume if math.isfinite(max_volume) else None
    result["mean_dbfs"] = mean_volume if mean_volume is not None and math.isfinite(mean_volume) else None
    result["checks"].extend(["compressed_decode", "waveform_levels"])
    if math.isinf(max_volume) and max_volume < 0:
        result["issues"].append(_issue("error", "digital_silence", "Audio giải mã chỉ chứa digital silence."))
    elif max_volume >= -0.1:
        result["issues"].append(_issue("warning", "clipping_risk", "Peak gần 0 dBFS; có nguy cơ clipping."))
    if mean_volume is not None and math.isfinite(mean_volume) and mean_volume < -35:
        result["issues"].append(_issue("warning", "very_low_mean_level", "Mức âm lượng trung bình rất thấp."))
    silence_durations = [float(value) for value in re.findall(r"silence_duration:\\s*([0-9]+(?:\\.[0-9]+)?)", log)]
    long_silences = [value for value in silence_durations if value >= 2.0]
    result["long_silence_count"] = len(long_silences)
    result["long_silence_seconds"] = round(sum(long_silences), 3)
    if long_silences:
        result["issues"].append(_issue("warning", "long_silence", f"Phát hiện {len(long_silences)} khoảng im lặng liên tục từ 2 giây trở lên."))
    result["note"] = "Đã decode waveform; QC kỹ thuật không đánh giá phát âm, ngữ điệu hoặc độ tự nhiên của giọng đọc."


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


def build_quality_report(paths=(), chunks=(), *, ffprobe_path=None, ffmpeg_path=None, timeout=120):
    files = [
        inspect_audio_file(path, ffprobe_path=ffprobe_path, ffmpeg_path=ffmpeg_path, timeout=timeout)
        for path in paths
    ]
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
