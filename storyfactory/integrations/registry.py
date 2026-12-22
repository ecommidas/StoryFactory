from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from .base import EngineHealth


class EngineRegistry:
    """Read-only registry for optional engines installed beside the portable app."""

    ENGINE_SPECS = {
        "storyforge": {
            "display_name": "StoryForge",
            "directory": "storyforge",
            "capabilities": ("outline", "chapter_writing", "continuity", "evaluation"),
            "repository": "https://github.com/armchairfuturist-code/novel-writer-harness",
        },
        "storyteller": {
            "display_name": "StoryCraft Agent",
            "directory": "storyteller",
            "capabilities": ("long_form_writing", "worldbuilding", "character_memory", "audiobook_ssml"),
            "repository": "https://github.com/johannhartmann/storyteller",
        },
        "tts_story": {
            "display_name": "TTS-Story",
            "directory": "tts-story",
            "capabilities": ("external_api_service", "multi_voice_tts", "chunk_repair", "mp3_export", "m4b_export"),
            "installation_mode": "external_service",
            "repository": "https://github.com/Xerophayze/TTS-Story",
        },
        "transcription": {
            "display_name": "Local Transcription · Faster-Whisper",
            "directory": "transcription",
            "capabilities": ("audio_transcription", "cpu_int8", "segment_timestamps"),
            "repository": "https://github.com/SYSTRAN/faster-whisper",
        },
    }

    def __init__(self, engines_root: str | Path):
        self.engines_root = Path(engines_root)

    def health(self, engine_id: str) -> EngineHealth:
        if engine_id not in self.ENGINE_SPECS:
            raise KeyError(f"Unknown engine: {engine_id}")
        spec = self.ENGINE_SPECS[engine_id]
        root = self.engines_root / spec["directory"]
        marker = root / ".storyfactory-engine.json"
        if spec.get("installation_mode") == "external_service":
            return EngineHealth(
                engine_id=engine_id,
                display_name=spec["display_name"],
                installed=False,
                healthy=False,
                version=None,
                message="External service. Configure its URL in the Audio Production tab.",
                capabilities=tuple(spec["capabilities"]),
            )
        installed = root.is_dir() and marker.is_file()
        version = None
        message = "Not installed. Install this optional engine from Settings." 
        if installed:
            try:
                import json
                metadata = json.loads(marker.read_text(encoding="utf-8"))
                version = str(metadata.get("version") or "") or None
                message = "Engine metadata found; runtime health check is pending adapter installation."
            except (OSError, ValueError):
                message = "Engine metadata is invalid. Repair or reinstall this engine."
        return EngineHealth(
            engine_id=engine_id,
            display_name=spec["display_name"],
            installed=installed,
            healthy=False,
            version=version,
            message=message,
            capabilities=tuple(spec["capabilities"]),
        )

    def all_health(self) -> list[dict]:
        return [asdict(self.health(engine_id)) for engine_id in self.ENGINE_SPECS]
