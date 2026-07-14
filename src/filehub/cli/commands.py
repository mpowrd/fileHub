from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from ..agents.searcher import Searcher
from ..core.config import AppConfig
from ..core.models import CorrectionRecord, DecisionStatus
from ..index.database import Database
from ..monitor.watcher import start_watcher
from ..pipeline.classify import ClassificationPipeline
from ..pipeline.ingest import IngestionPipeline
from ..pipeline.report import ReportGenerator

console = Console()


def _get_config(config_dir: str) -> AppConfig:
    return AppConfig(config_dir=config_dir)


def _get_db(config: AppConfig) -> Database:
    db = Database(config.settings.resolved_db_path())
    db.init_schema()
    db.sync_folders(config.folders)
    return db


@click.group()
@click.option("--config-dir", default="config", help="Directorio de configuración")
@click.pass_context
def cli(ctx, config_dir):
    """FileHub — Gestor de archivos local con IA."""
    ctx.ensure_object(dict)
    ctx.obj["config_dir"] = config_dir


@cli.command()
@click.pass_context
def scan(ctx):
    """Escanea /ia/inbox e indexa archivos nuevos."""
    config = _get_config(ctx.obj["config_dir"])
    db = _get_db(config)
    pipeline = IngestionPipeline(config, db)

    inbox_path = config.settings.resolved_inbox_path()
    console.print(f"\n[bold]Escaneando[/bold] {inbox_path}\n")

    result = pipeline.scan_inbox()

    for detail in result.details:
        console.print(detail)

    console.print(f"\n[bold]Resumen:[/bold] {result.files_found} encontrados | "
                  f"[green]{result.files_new} nuevos[/green] | "
                  f"[yellow]{result.files_skipped} omitidos[/yellow] | "
                  f"[red]{result.files_failed} fallos[/red]")

    total = db.count_files()
    console.print(f"[dim]Total en índice: {total} archivos[/dim]\n")


@cli.command()
@click.pass_context
def status(ctx):
    """Muestra el estado del sistema."""
    config = _get_config(ctx.obj["config_dir"])
    db = _get_db(config)

    console.print("\n[bold]Estado de FileHub[/bold]\n")

    table = Table(title="Resumen")
    table.add_column("Métrica", style="cyan")
    table.add_column("Valor", style="green")

    table.add_row("Archivos indexados", str(db.count_files()))
    table.add_row("Carpetas gestionadas", str(len(config.folders)))

    inbox = config.settings.resolved_inbox_path()
    pending = len(list(inbox.iterdir())) if inbox.exists() else 0
    table.add_row("Archivos en inbox", str(pending))

    quarantine = config.settings.resolved_quarantine_path()
    quarantined = len(list(quarantine.iterdir())) if quarantine.exists() else 0
    table.add_row("Archivos en cuarentena", str(quarantined))

    console.print(table)


@cli.command()
@click.pass_context
def folders(ctx):
    """Lista las carpetas gestionadas."""
    config = _get_config(ctx.obj["config_dir"])

    console.print("\n[bold]Carpetas gestionadas[/bold]\n")

    table = Table(title="Carpetas")
    table.add_column("Prioridad", style="cyan", justify="right")
    table.add_column("Ruta", style="green")
    table.add_column("Descripción", style="white")
    table.add_column("Tags", style="yellow")

    for folder in config.folders:
        table.add_row(
            str(folder.priority),
            folder.path,
            folder.description[:50] + ("..." if len(folder.description) > 50 else ""),
            ", ".join(folder.tags[:5]),
        )

    console.print(table)
    console.print(f"\n[dim]Total: {len(config.folders)} carpetas[/dim]\n")


@cli.command()
@click.option("--auto", is_flag=True, help="Mover automaticamente si confidence >= 0.9")
@click.pass_context
def classify(ctx, auto):
    """Clasifica los archivos del inbox usando IA."""
    config = _get_config(ctx.obj["config_dir"])
    db = _get_db(config)

    if auto:
        config.settings.pipeline.dry_run = False

    pipeline = ClassificationPipeline(config, db)

    console.print("\n[bold]Clasificando archivos...[/bold]\n")
    if config.settings.pipeline.dry_run:
        console.print("[yellow]Modo dry-run: no se moveran archivos[/yellow]\n")

    try:
        decisions = pipeline.run()
    except Exception as e:
        console.print(f"[red]Error al clasificar: {e}[/red]")
        console.print("[yellow]Asegurate de que Ollama esta corriendo con:[/yellow]")
        console.print("[dim]  ollama pull qwen2.5:7b[/dim]")
        console.print("[dim]  ollama serve[/dim]\n")
        return

    if not decisions:
        console.print("[dim]No hay archivos nuevos para clasificar.[/dim]\n")
        return

    auto_count = sum(1 for d in decisions if d.status == DecisionStatus.AUTO_MOVE)
    review_count = sum(1 for d in decisions if d.status == DecisionStatus.NEEDS_REVIEW)
    quar_count = sum(1 for d in decisions if d.status == DecisionStatus.QUARANTINE)

    table = Table(title="Decisiones de clasificacion")
    table.add_column("Archivo", style="cyan")
    table.add_column("Carpeta sugerida", style="green")
    table.add_column("Confianza", style="yellow", justify="right")
    table.add_column("Estado", style="magenta")

    for d in decisions:
        status_style = {
            DecisionStatus.AUTO_MOVE: "[green]AUTO[/green]",
            DecisionStatus.NEEDS_REVIEW: "[yellow]REVISAR[/yellow]",
            DecisionStatus.QUARANTINE: "[red]CUARENTENA[/red]",
        }
        table.add_row(
            str(d.file_id),
            d.folder.path,
            f"{d.confidence:.2f}",
            status_style.get(d.status, d.status.value),
        )

    console.print(table)
    console.print(
        f"\n[bold]Resumen:[/bold] "
        f"[green]{auto_count} auto[/green] | "
        f"[yellow]{review_count} a revisar[/yellow] | "
        f"[red]{quar_count} cuarentena[/red]"
    )

    report_gen = ReportGenerator(config.settings.paths.reports)
    report_path = report_gen.generate(decisions)
    console.print(f"\n[dim]Informe guardado: {report_path}[/dim]\n")


@cli.command()
@click.pass_context
def report(ctx):
    """Genera un informe de archivos en cuarentena."""
    config = _get_config(ctx.obj["config_dir"])
    db = _get_db(config)

    rows = db.conn.execute("""
        SELECT d.*, f.path as file_path
        FROM decisions d
        JOIN files f ON d.file_id = f.id
        WHERE d.status = 'QUARANTINE'
        ORDER BY d.confidence DESC
    """).fetchall()

    if not rows:
        console.print("\n[green]No hay archivos en cuarentena.[/green]\n")
        return

    console.print(f"\n[bold]Archivos en cuarentena[/bold] ({len(rows)})\n")

    table = Table(title="Cuarentena")
    table.add_column("Archivo", style="cyan")
    table.add_column("Sugerido", style="green")
    table.add_column("Confianza", style="yellow", justify="right")
    table.add_column("Razon", style="white")

    for r in rows:
        table.add_row(
            r["file_path"],
            str(r["folder_id"]),
            f"{r['confidence']:.2f}",
            r["reason"][:60],
        )

    console.print(table)
    console.print("\n[dim]Para mover manualmente:[/dim]")
    console.print("[dim]  filehub move <archivo> <carpeta>[/dim]\n")


@cli.command()
@click.argument("file_name")
@click.argument("folder_path")
@click.pass_context
def move(ctx, file_name, folder_path):
    """Registra un movimiento manual de archivo (aprendizaje)."""
    config = _get_config(ctx.obj["config_dir"])
    db = _get_db(config)

    folder = config.get_folder_by_path(folder_path)
    if folder is None:
        console.print(f"[red]Carpeta no encontrada: {folder_path}[/red]")
        console.print("[dim]Usa 'filehub folders' para ver las disponibles[/dim]\n")
        return

    rows = db.conn.execute(
        "SELECT * FROM files WHERE path LIKE ?",
        (f"%{file_name}%",),
    ).fetchall()

    if not rows:
        console.print(f"[red]Archivo no encontrado: {file_name}[/red]\n")
        return

    if len(rows) > 1:
        console.print("[yellow]Varios archivos coinciden:[/yellow]")
        for r in rows:
            console.print(f"  id={r['id']} | {r['path']}")
        console.print("\n[dim]Usa 'filehub move' con un nombre mas especifico[/dim]\n")
        return

    row = rows[0]
    to_folder_id = db.get_folder_id(folder_path)

    from_decision = db.conn.execute(
        "SELECT folder_id FROM decisions WHERE file_id = ? ORDER BY created_at DESC LIMIT 1",
        (row["id"],),
    ).fetchone()
    from_folder_id = from_decision["folder_id"] if from_decision else None

    db.insert_correction(
        CorrectionRecord(
            file_id=row["id"],
            from_folder_id=from_folder_id,
            to_folder_id=to_folder_id or 0,
        )
    )

    console.print(
        f"\n[green]Correccion registrada:[/green] "
        f"{row['path']} -> {folder_path}\n"
    )


@cli.command()
@click.argument("query")
@click.option("--top", "-n", default=5, help="Numero de resultados")
@click.pass_context
def search(ctx, query, top):
    """Busca archivos por contenido semantico."""
    config = _get_config(ctx.obj["config_dir"])
    db = _get_db(config)
    searcher = Searcher(config, db)

    console.print(f"\n[bold]Buscando:[/bold] \"{query}\"\n")

    results = searcher.search(query, top_k=top)

    if not results:
        console.print("[yellow]No se encontraron resultados.[/yellow]\n")
        return

    table = Table(title="Resultados")
    table.add_column("#", style="dim", justify="right")
    table.add_column("Score", style="green", justify="right")
    table.add_column("Archivo", style="cyan")
    table.add_column("Fragmento", style="white")

    for i, r in enumerate(results, 1):
        safe_text = r.chunk_text.encode("ascii", errors="replace").decode("ascii")
        table.add_row(
            str(i),
            f"{r.score:.4f}",
            r.file.name,
            safe_text[:100] + ("..." if len(safe_text) > 100 else ""),
        )

    console.print(table)
    console.print(f"\n[dim]{len(results)} resultado(s)[/dim]\n")


@cli.command()
@click.pass_context
def watch(ctx):
    """Inicia el monitor automatico sobre /ia/inbox."""
    config = _get_config(ctx.obj["config_dir"])
    db = _get_db(config)

    console.print("[bold]Iniciando monitor de archivos...[/bold]")
    console.print(f"[dim]Observando: {config.settings.resolved_inbox_path()}[/dim]")
    console.print("[dim]Los archivos nuevos seran escaneados y clasificados automaticamente[/dim]\n")

    start_watcher(config, db)


@cli.command()
@click.option("--port", default=8000, help="Puerto del servidor web")
@click.pass_context
def web(ctx, port):
    """Inicia el panel web en localhost."""
    import uvicorn

    from ..web.app import create_app

    config_dir = str(Path(ctx.obj["config_dir"]).resolve())
    app = create_app(config_dir=config_dir)

    console.print(f"\n[bold]FileHub Web[/bold] iniciando en [cyan]http://localhost:{port}[/cyan]")
    console.print("[dim]Pulsa Ctrl+C para detener[/dim]\n")

    try:
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")
    except KeyboardInterrupt:
        console.print("\n[yellow]Servidor detenido[/yellow]")
    except Exception as e:
        console.print(f"[red]Error al iniciar servidor: {e}[/red]")
