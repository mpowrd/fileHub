import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from ..core.models import CorrectionRecord, ManagedFile, ManagedFolder


class Database:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(
                str(self.db_path), check_same_thread=False
            )
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
        return self._conn

    def init_schema(self) -> None:
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS files (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                path        TEXT NOT NULL,
                hash        TEXT NOT NULL UNIQUE,
                mime        TEXT,
                size_bytes  INTEGER DEFAULT 0,
                created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                indexed_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS folders (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                path        TEXT NOT NULL UNIQUE,
                root        TEXT NOT NULL,
                description TEXT DEFAULT '',
                tags        TEXT DEFAULT '[]',
                priority    INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS chunks (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                file_id      INTEGER NOT NULL REFERENCES files(id),
                chunk_index  INTEGER DEFAULT 0,
                text         TEXT NOT NULL,
                embedding_id TEXT,
                created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS decisions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                file_id     INTEGER NOT NULL REFERENCES files(id),
                folder_id   INTEGER REFERENCES folders(id),
                confidence  REAL DEFAULT 0.0,
                reason      TEXT DEFAULT '',
                status      TEXT DEFAULT 'NEEDS_REVIEW',
                created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS corrections (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                file_id        INTEGER NOT NULL REFERENCES files(id),
                from_folder_id INTEGER REFERENCES folders(id),
                to_folder_id   INTEGER NOT NULL REFERENCES folders(id),
                corrected_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_files_hash ON files(hash);
            CREATE INDEX IF NOT EXISTS idx_files_path ON files(path);
            CREATE INDEX IF NOT EXISTS idx_chunks_file ON chunks(file_id);
            CREATE INDEX IF NOT EXISTS idx_decisions_file ON decisions(file_id);
        """)
        self.conn.commit()

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # ── files ──────────────────────────────────────────────

    def file_exists(self, file_hash: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM files WHERE hash = ?", (file_hash,)
        ).fetchone()
        return row is not None

    def insert_file(self, managed_file: ManagedFile) -> int:
        cursor = self.conn.execute(
            """INSERT INTO files (path, hash, mime, size_bytes)
               VALUES (?, ?, ?, ?)""",
            (
                str(managed_file.path),
                managed_file.hash,
                managed_file.mime,
                managed_file.size_bytes,
            ),
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_file_by_hash(self, file_hash: str) -> ManagedFile | None:
        row = self.conn.execute(
            "SELECT * FROM files WHERE hash = ?", (file_hash,)
        ).fetchone()
        if row is None:
            return None
        return self._row_to_managed_file(row)

    def get_file_by_id(self, file_id: int) -> ManagedFile | None:
        row = self.conn.execute(
            "SELECT * FROM files WHERE id = ?", (file_id,)
        ).fetchone()
        if row is None:
            return None
        return self._row_to_managed_file(row)

    def count_files(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) FROM files").fetchone()
        return row[0] if row else 0

    @staticmethod
    def _row_to_managed_file(row: sqlite3.Row) -> ManagedFile:
        return ManagedFile(
            id=row["id"],
            path=Path(row["path"]),
            hash=row["hash"],
            mime=row["mime"],
            size_bytes=row["size_bytes"],
            indexed_at=datetime.fromisoformat(row["indexed_at"])
            if row["indexed_at"]
            else None,
        )

    # ── folders ────────────────────────────────────────────

    def sync_folders(self, folders: list[ManagedFolder]) -> int:
        count = 0
        for folder in folders:
            existing = self.conn.execute(
                "SELECT id FROM folders WHERE path = ?", (folder.path,)
            ).fetchone()
            if existing is None:
                self.conn.execute(
                    """INSERT INTO folders (path, root, description, tags, priority)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        folder.path,
                        folder.root,
                        folder.description,
                        str(folder.tags),
                        folder.priority,
                    ),
                )
                count += 1
        self.conn.commit()
        return count

    def get_all_folders(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM folders ORDER BY priority DESC"
        ).fetchall()
        return [dict(row) for row in rows]

    def get_folder_id(self, path: str) -> int | None:
        row = self.conn.execute(
            "SELECT id FROM folders WHERE path = ?", (path,)
        ).fetchone()
        return row["id"] if row else None

    # ── chunks ─────────────────────────────────────────────

    def insert_chunk(
        self, file_id: int, chunk_index: int, text: str, embedding_id: str
    ) -> int:
        cursor = self.conn.execute(
            """INSERT INTO chunks (file_id, chunk_index, text, embedding_id)
               VALUES (?, ?, ?, ?)""",
            (file_id, chunk_index, text, embedding_id),
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_chunks_for_file(self, file_id: int) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM chunks WHERE file_id = ? ORDER BY chunk_index",
            (file_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    # ── decisions ──────────────────────────────────────────

    def insert_decision(
        self, file_id: int, folder_id: int, confidence: float,
        reason: str, status: str
    ) -> int:
        cursor = self.conn.execute(
            """INSERT INTO decisions (file_id, folder_id, confidence, reason, status)
               VALUES (?, ?, ?, ?, ?)""",
            (file_id, folder_id, confidence, reason, status),
        )
        self.conn.commit()
        return cursor.lastrowid

    # ── corrections ────────────────────────────────────────

    def insert_correction(self, correction: CorrectionRecord) -> int:
        cursor = self.conn.execute(
            """INSERT INTO corrections (file_id, from_folder_id, to_folder_id)
               VALUES (?, ?, ?)""",
            (correction.file_id, correction.from_folder_id,
             correction.to_folder_id),
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_corrections_for_file(self, file_id: int) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM corrections WHERE file_id = ? ORDER BY corrected_at DESC",
            (file_id,),
        ).fetchall()
        return [dict(row) for row in rows]
