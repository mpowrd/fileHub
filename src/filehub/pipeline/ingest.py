import hashlib
import mimetypes
from pathlib import Path

from ..agents.extractor import Extractor, ExtractionError
from ..core.config import AppConfig
from ..core.models import ManagedFile, ScanResult
from ..index.database import Database
from ..index.embeddings import EmbeddingGenerator
from ..index.vector_store import VectorStore


class IngestionPipeline:
    HASH_CHUNK_SIZE = 64 * 1024

    def __init__(self, config: AppConfig, database: Database):
        self.config = config
        self.database = database
        self.extractor = Extractor()
        self.embeddings = EmbeddingGenerator(config.settings.embeddings)
        self.vector_store = VectorStore(config.settings.index)

    def scan_inbox(self) -> ScanResult:
        inbox = self.config.settings.resolved_inbox_path()
        if not inbox.exists():
            inbox.mkdir(parents=True, exist_ok=True)

        files = [f for f in inbox.iterdir() if f.is_file()]
        result = ScanResult(
            files_found=len(files),
            files_new=0,
            files_skipped=0,
            files_failed=0,
        )

        for file_path in files:
            try:
                file_hash = self._compute_hash(file_path)
                if self.database.file_exists(file_hash):
                    result.files_skipped += 1
                    result.details.append(f"  [SKIP] {file_path.name} - ya indexado")
                    continue

                mime, _ = mimetypes.guess_type(str(file_path))
                managed = ManagedFile(
                    path=file_path,
                    hash=file_hash,
                    mime=mime,
                    size_bytes=file_path.stat().st_size,
                )
                file_id = self.database.insert_file(managed)
                managed.id = file_id

                detail = (
                    f"  [NEW]  {file_path.name} -> id={file_id} "
                    f"({self._format_size(managed.size_bytes)})"
                )

                extracted, chunks = self._extract_and_chunk(file_id, file_path)
                if extracted > 0:
                    embeddings_gen = self._embed_chunks(file_id, file_path.name, mime)
                    detail += (
                        f" | texto extraido, {chunks} chunks, "
                        f"{embeddings_gen} embeddings"
                    )
                    result.texts_extracted += 1
                    result.chunks_created += chunks
                else:
                    detail += " | sin texto"

                result.files_new += 1
                result.details.append(detail)

            except Exception as e:
                result.files_failed += 1
                result.details.append(f"  [FAIL] {file_path.name} - {e}")

        return result

    def _extract_and_chunk(self, file_id: int, path: Path) -> tuple[int, int]:
        try:
            text = self.extractor.extract(path)
        except ExtractionError:
            return 0, 0

        if not text:
            return 0, 0

        chunks = self.extractor.chunk_text(text)
        for i, chunk_text in enumerate(chunks):
            self.database.insert_chunk(
                file_id=file_id,
                chunk_index=i,
                text=chunk_text,
                embedding_id="",
            )

        return len(text), len(chunks)

    def _embed_chunks(self, file_id: int, file_name: str,
                      mime: str | None) -> int:
        db_chunks = self.database.get_chunks_for_file(file_id)
        if not db_chunks:
            return 0

        texts = [c["text"] for c in db_chunks]
        vectors = self.embeddings.generate(texts)

        ids = []
        metadatas = []
        for chunk, vector in zip(db_chunks, vectors):
            chunk_id = f"chunk_{chunk['id']}"
            ids.append(chunk_id)
            metadatas.append({
                "file_id": file_id,
                "chunk_id": chunk["id"],
                "chunk_index": chunk["chunk_index"],
                "file_name": file_name,
                "mime": mime or "",
            })

            self.database.conn.execute(
                "UPDATE chunks SET embedding_id = ? WHERE id = ?",
                (chunk_id, chunk["id"]),
            )

        self.database.conn.commit()
        self.vector_store.add_embeddings(
            collection_name="file_content",
            ids=ids,
            embeddings=vectors,
            metadatas=metadatas,
            documents=texts,
        )

        return len(vectors)

    def _compute_hash(self, path: Path) -> str:
        sha256 = hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                chunk = f.read(self.HASH_CHUNK_SIZE)
                if not chunk:
                    break
                sha256.update(chunk)
        return sha256.hexdigest()

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        for unit in ("B", "KB", "MB", "GB"):
            if size_bytes < 1024:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.1f} TB"
