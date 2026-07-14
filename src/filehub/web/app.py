from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from ..agents.searcher import Searcher
from ..core.config import AppConfig
from ..index.database import Database

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"


def create_app(config_dir: str = "config") -> FastAPI:
    config = AppConfig(config_dir=config_dir)
    db = Database(config.settings.resolved_db_path())
    db.init_schema()
    db.sync_folders(config.folders)

    app = FastAPI(title="FileHub", version="0.1.0")
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request):
        total_files = db.count_files()
        inbox = config.settings.resolved_inbox_path()
        pending = len(list(inbox.iterdir())) if inbox.exists() else 0

        decisions = db.conn.execute("""
            SELECT d.*, f.path as file_path
            FROM decisions d
            JOIN files f ON d.file_id = f.id
            ORDER BY d.created_at DESC
            LIMIT 20
        """).fetchall()

        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "total_files": total_files,
                "pending": pending,
                "folders": config.folders,
                "decisions": [dict(r) for r in decisions],
            },
        )

    @app.get("/search", response_class=HTMLResponse)
    def search_page(request: Request, q: str = ""):
        results = []
        if q:
            searcher = Searcher(config, db)
            results = searcher.search(q, top_k=10)

        return templates.TemplateResponse(
            request=request,
            name="search.html",
            context={"query": q, "results": results},
        )

    @app.get("/reports", response_class=HTMLResponse)
    def reports_page(request: Request):
        reports_dir = Path(config.settings.paths.reports)
        reports = []
        if reports_dir.exists():
            for f in sorted(reports_dir.glob("*.md"), reverse=True):
                content = f.read_text(encoding="utf-8")
                reports.append({
                    "name": f.name,
                    "content": content,
                })

        return templates.TemplateResponse(
            request=request,
            name="reports.html",
            context={"reports": reports},
        )

    @app.get("/api/search")
    def api_search(q: str = Query(...), top: int = Query(10)):
        searcher = Searcher(config, db)
        results = searcher.search(q, top_k=top)
        return [
            {
                "file": r.file.name,
                "path": str(r.file.path),
                "score": r.score,
                "fragment": r.chunk_text[:200],
            }
            for r in results
        ]

    @app.get("/api/stats")
    def api_stats():
        return {
            "total_files": db.count_files(),
            "total_folders": len(config.folders),
            "decisions_today": 0,
        }

    return app
