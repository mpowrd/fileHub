from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class LLMSettings(BaseModel):
    model: str = "qwen2.5:7b"
    provider: Literal["ollama"] = "ollama"
    host: str = "http://localhost:11434"


class EmbeddingSettings(BaseModel):
    model: str = "intfloat/multilingual-e5-small"
    dimension: int = 384
    device: Literal["cpu", "cuda"] = "cpu"


class IndexSettings(BaseModel):
    db_path: str = "./ia/index/filehub.db"
    vector_store_path: str = "./ia/index/chroma"


class PipelineSettings(BaseModel):
    confidence_threshold: float = Field(default=0.9, ge=0.0, le=1.0)
    dry_run: bool = True
    scan_interval_seconds: int = 30


class PathsSettings(BaseModel):
    inbox: str = "./ia/inbox"
    quarantine: str = "./ia/quarantine"
    logs: str = "./ia/logs"
    reports: str = "./ia/reports"


class AppSettings(BaseModel):
    llm: LLMSettings = Field(default_factory=LLMSettings)
    embeddings: EmbeddingSettings = Field(default_factory=EmbeddingSettings)
    index: IndexSettings = Field(default_factory=IndexSettings)
    pipeline: PipelineSettings = Field(default_factory=PipelineSettings)
    paths: PathsSettings = Field(default_factory=PathsSettings)

    def resolved_inbox_path(self) -> Path:
        return Path(self.paths.inbox).resolve()

    def resolved_quarantine_path(self) -> Path:
        return Path(self.paths.quarantine).resolve()

    def resolved_db_path(self) -> Path:
        return Path(self.index.db_path).resolve()

    def resolved_vector_store_path(self) -> Path:
        return Path(self.index.vector_store_path).resolve()
