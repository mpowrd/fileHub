from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path


class DecisionStatus(str, Enum):
    AUTO_MOVE = "AUTO_MOVE"
    QUARANTINE = "QUARANTINE"
    NEEDS_REVIEW = "NEEDS_REVIEW"


@dataclass
class ManagedFolder:
    path: str
    root: str
    description: str
    tags: list[str] = field(default_factory=list)
    priority: int = 0

    @property
    def full_path(self) -> Path:
        return Path(self.root) / self.path

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "root": self.root,
            "description": self.description,
            "tags": self.tags,
            "priority": self.priority,
        }


@dataclass
class ManagedFile:
    path: Path
    hash: str
    mime: str | None = None
    size_bytes: int = 0
    indexed_at: datetime | None = None
    id: int | None = None

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def suffix(self) -> str:
        return self.path.suffix.lower()


@dataclass
class TextChunk:
    file_id: int
    chunk_index: int
    text: str
    embedding_id: str | None = None
    id: int | None = None


@dataclass
class ClassificationDecision:
    file_id: int
    folder: ManagedFolder
    confidence: float
    reason: str
    status: DecisionStatus = DecisionStatus.NEEDS_REVIEW

    @property
    def can_auto_move(self) -> bool:
        return self.status == DecisionStatus.AUTO_MOVE


@dataclass
class SearchResult:
    file: ManagedFile
    chunk_text: str
    score: float
    folder: ManagedFolder | None = None


@dataclass
class CorrectionRecord:
    file_id: int
    from_folder_id: int | None
    to_folder_id: int
    corrected_at: datetime = field(default_factory=datetime.now)


@dataclass
class ScanResult:
    files_found: int
    files_new: int
    files_skipped: int
    files_failed: int
    texts_extracted: int = 0
    chunks_created: int = 0
    details: list[str] = field(default_factory=list)
