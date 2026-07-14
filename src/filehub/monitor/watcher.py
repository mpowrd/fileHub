import time
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from ..core.config import AppConfig
from ..index.database import Database
from ..pipeline.classify import ClassificationPipeline
from ..pipeline.ingest import IngestionPipeline


class InboxHandler(FileSystemEventHandler):
    def __init__(self, config: AppConfig, database: Database):
        self.config = config
        self.database = database
        self._last_run = 0.0

    def on_created(self, event):
        if event.is_directory:
            return
        self._process()

    def on_modified(self, event):
        if event.is_directory:
            return
        self._process()

    def _process(self):
        now = time.time()
        if now - self._last_run < 5:
            return
        self._last_run = now

        ingest = IngestionPipeline(self.config, self.database)
        result = ingest.scan_inbox()

        if result.files_new == 0:
            return

        classify = ClassificationPipeline(self.config, self.database)
        decisions = classify.run()

        moved = sum(1 for d in decisions if "[MOVIDO" in d.reason)
        print(
            f"[FileHub] {result.files_new} nuevo(s) indexado(s), "
            f"{moved} movido(s) automaticamente"
        )


def start_watcher(config: AppConfig, database: Database):
    inbox = config.settings.resolved_inbox_path()
    handler = InboxHandler(config, database)
    observer = Observer()
    observer.schedule(handler, str(inbox), recursive=False)
    observer.start()

    print(f"[FileHub] Monitor iniciado en {inbox}")
    print("[FileHub] Pulsa Ctrl+C para detener")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        print("\n[FileHub] Monitor detenido")

    observer.join()
