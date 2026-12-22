from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol


@dataclass(frozen=True)
class EngineHealth:
    engine_id: str
    display_name: str
    installed: bool
    healthy: bool
    version: str | None = None
    message: str = ""
    capabilities: tuple[str, ...] = ()


@dataclass
class EngineJobResult:
    status: str
    output: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    engine_version: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class EngineAdapter(Protocol):
    engine_id: str
    display_name: str

    def health(self) -> EngineHealth: ...

    def install_path(self) -> Path: ...
