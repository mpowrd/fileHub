from ..core.config import AppConfig
from ..core.models import SearchResult, ManagedFile
from ..index.database import Database
from ..index.embeddings import EmbeddingGenerator
from ..index.vector_store import VectorStore


class Searcher:
    def __init__(self, config: AppConfig, database: Database):
        self.config = config
        self.database = database
        self.embeddings = EmbeddingGenerator(config.settings.embeddings)
        self.vector_store = VectorStore(config.settings.index)

    def search(self, query: str, top_k: int = 10) -> list[SearchResult]:
        query_embedding = self.embeddings.generate_single(query)
        response = self.vector_store.search(
            collection_name="file_content",
            query_embedding=query_embedding,
            n_results=top_k,
        )

        results: list[SearchResult] = []

        if not response["ids"] or not response["ids"][0]:
            return results

        ids = response["ids"][0]
        distances = response["distances"][0]
        metadatas = response["metadatas"][0]
        documents = response["documents"][0]

        seen_files: set[int] = set()

        for chunk_id, distance, meta, doc in zip(ids, distances, metadatas, documents):
            file_id = meta.get("file_id") if meta else None
            if file_id is None:
                continue

            if file_id in seen_files:
                continue
            seen_files.add(file_id)

            managed_file = self.database.get_file_by_id(file_id)
            if managed_file is None:
                continue

            score = round(1.0 - distance, 4) if distance else 0.0
            results.append(SearchResult(
                file=managed_file,
                chunk_text=doc[:200] if doc else "",
                score=score,
            ))

        results.sort(key=lambda r: r.score, reverse=True)
        return results

    def search_files_only(self, query: str, top_k: int = 10) -> list[ManagedFile]:
        search_results = self.search(query, top_k=top_k)
        return [r.file for r in search_results]
