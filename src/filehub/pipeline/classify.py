from pathlib import Path

from ..agents.classifier import Classifier
from ..agents.learner import Learner
from ..agents.mover import Mover
from ..agents.validator import Validator
from ..core.config import AppConfig
from ..core.models import ClassificationDecision, DecisionStatus, ManagedFile
from ..index.database import Database


class ClassificationPipeline:
    def __init__(self, config: AppConfig, database: Database):
        self.config = config
        self.database = database
        self.learner = Learner(database)
        self.classifier = Classifier(config.settings.llm, config.folders)
        self.validator = Validator(config.settings.pipeline.confidence_threshold)
        self.mover = Mover()
        self.dry_run = config.settings.pipeline.dry_run

    def run(self) -> list[ClassificationDecision]:
        unclassified = self._get_unclassified_files()
        decisions: list[ClassificationDecision] = []
        learner_context = self.learner.get_correction_context()

        for managed_file in unclassified:
            decision = self._classify_one(managed_file, learner_context)
            if decision is None:
                continue

            self.validator.validate(decision)
            folder_id = self.database.get_folder_id(decision.folder.path)

            self.database.insert_decision(
                file_id=decision.file_id,
                folder_id=folder_id or 0,
                confidence=decision.confidence,
                reason=decision.reason,
                status=decision.status.value,
            )

            if not self.dry_run and decision.status == DecisionStatus.AUTO_MOVE:
                try:
                    target = self.mover.move(
                        managed_file.path,
                        decision.folder.full_path,
                    )
                    decision.reason += f" [MOVIDO a {target}]"
                except Exception as e:
                    decision.status = DecisionStatus.QUARANTINE
                    decision.reason += f" [ERROR al mover: {e}]"

            decisions.append(decision)

        return decisions

    def _classify_one(self, managed_file: ManagedFile,
                      learner_context: str | None = None) -> ClassificationDecision | None:
        if managed_file.id is None:
            return None

        chunks = self.database.get_chunks_for_file(managed_file.id)
        return self.classifier.classify(managed_file, chunks, learner_context)

    def _get_unclassified_files(self) -> list[ManagedFile]:
        rows = self.database.conn.execute("""
            SELECT f.* FROM files f
            WHERE f.id NOT IN (
                SELECT DISTINCT file_id FROM decisions
            )
        """).fetchall()

        return [
            ManagedFile(
                id=row["id"],
                path=Path(row["path"]),
                hash=row["hash"],
                mime=row["mime"],
                size_bytes=row["size_bytes"],
            )
            for row in rows
        ]
