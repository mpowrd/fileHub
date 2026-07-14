from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings

from ..core.settings import IndexSettings


class VectorStore:
    def __init__(self, settings: IndexSettings):
        self.settings = settings
        persist_dir = str(Path(settings.vector_store_path).resolve())
        self._client = chromadb.PersistentClient(
            path=persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )

    def get_or_create_collection(self, name: str):
        return self._client.get_or_create_collection(name=name)

    def list_collections(self) -> list[str]:
        return [c.name for c in self._client.list_collections()]

    def delete_collection(self, name: str) -> None:
        try:
            self._client.delete_collection(name)
        except ValueError:
            pass

    @property
    def content_collection(self):
        return self.get_or_create_collection("file_content")

    @property
    def name_collection(self):
        return self.get_or_create_collection("file_name")

    @property
    def folder_collection(self):
        return self.get_or_create_collection("folder_descriptions")

    def add_embeddings(
        self,
        collection_name: str,
        ids: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict] | None = None,
        documents: list[str] | None = None,
    ) -> None:
        collection = self.get_or_create_collection(collection_name)
        collection.add(
            ids=ids,
            embeddings=embeddings,
            metadatas=metadatas,
            documents=documents,
        )

    def search(
        self,
        collection_name: str,
        query_embedding: list[float],
        n_results: int = 10,
    ) -> dict:
        collection = self.get_or_create_collection(collection_name)
        return collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
        )
