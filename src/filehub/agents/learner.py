from ..core.models import CorrectionRecord
from ..index.database import Database


class Learner:
    def __init__(self, database: Database):
        self.database = database

    def record_correction(self, file_id: int, from_folder_id: int | None,
                          to_folder_id: int) -> CorrectionRecord:
        record = CorrectionRecord(
            file_id=file_id,
            from_folder_id=from_folder_id,
            to_folder_id=to_folder_id,
        )
        self.database.insert_correction(record)
        return record

    def get_correction_context(self) -> str | None:
        rows = self.database.conn.execute("""
            SELECT c.file_id, c.to_folder_id, f.path as folder_path,
                   fl.path as file_path
            FROM corrections c
            JOIN folders f ON c.to_folder_id = f.id
            JOIN files fl ON c.file_id = fl.id
            ORDER BY c.corrected_at DESC
            LIMIT 20
        """).fetchall()

        if not rows:
            return None

        lines = ["Correcciones anteriores del usuario:"]
        for r in rows:
            lines.append(f"  - '{r['file_path']}' -> {r['folder_path']}")
        return "\n".join(lines)

    def get_folder_preferences(self) -> dict[str, list[str]]:
        rows = self.database.conn.execute("""
            SELECT f.path as folder_path, GROUP_CONCAT(fl.path, '|') as files
            FROM corrections c
            JOIN folders f ON c.to_folder_id = f.id
            JOIN files fl ON c.file_id = fl.id
            GROUP BY f.path
        """).fetchall()

        prefs = {}
        for r in rows:
            prefs[r["folder_path"]] = r["files"].split("|") if r["files"] else []
        return prefs
