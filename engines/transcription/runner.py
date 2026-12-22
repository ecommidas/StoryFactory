"""Child-process entry point for the optional faster-whisper environment."""
from __future__ import annotations

import json
import sys
import traceback


def main():
    try:
        request = json.load(sys.stdin)
        from faster_whisper import WhisperModel
        kwargs = {
            "device": request.get("device", "cpu"),
            "compute_type": request.get("compute_type", "int8"),
            "cpu_threads": int(request.get("cpu_threads") or 2),
        }
        model = WhisperModel(request.get("model_id", "small"), **kwargs)
        segments_iter, info = model.transcribe(
            request["audio_path"],
            language=request.get("language") or None,
            beam_size=5,
            vad_filter=True,
            condition_on_previous_text=True,
        )
        segments = []
        texts = []
        for segment in segments_iter:
            text = (segment.text or "").strip()
            if text:
                texts.append(text)
                segments.append({
                    "start": round(float(segment.start), 3),
                    "end": round(float(segment.end), 3),
                    "text": text,
                })
        transcript = "\n".join(texts).strip()
        if not transcript:
            raise RuntimeError("Không nhận diện được lời nói trong file audio.")
        import faster_whisper
        result = {
            "text": transcript,
            "language": str(getattr(info, "language", "") or ""),
            "duration_seconds": float(getattr(info, "duration", 0.0) or 0.0),
            "segments": segments,
            "engine_version": str(getattr(faster_whisper, "__version__", "") or ""),
        }
        print(json.dumps({"ok": True, "result": result}, ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
