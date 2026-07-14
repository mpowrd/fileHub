from datetime import datetime
from pathlib import Path

from ..core.models import ClassificationDecision, DecisionStatus


class ReportGenerator:
    def __init__(self, reports_dir: str | Path):
        self.reports_dir = Path(reports_dir)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    def generate(self, decisions: list[ClassificationDecision]) -> Path:
        quarantined = [d for d in decisions
                       if d.status == DecisionStatus.QUARANTINE]
        needs_review = [d for d in decisions
                        if d.status == DecisionStatus.NEEDS_REVIEW]
        auto_move = [d for d in decisions
                     if d.status == DecisionStatus.AUTO_MOVE]

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_path = self.reports_dir / f"classify_report_{timestamp}.md"

        lines = [
            f"# Informe de clasificacion — {datetime.now().strftime('%d/%m/%Y %H:%M')}",
            "",
            f"**Total procesados:** {len(decisions)}",
            f"**Auto-mover:** {len(auto_move)} (confidence >= 0.9)",
            f"**Necesitan revision:** {len(needs_review)} (confidence 0.5-0.9)",
            f"**En cuarentena:** {len(quarantined)} (confidence < 0.5)",
            "",
        ]

        if quarantined:
            lines.append("## Archivos en cuarentena (requieren tu decision)")
            lines.append("")
            lines.append("| Archivo | Carpeta sugerida | Confianza | Razon |")
            lines.append("|---------|-----------------|-----------|-------|")
            for d in quarantined:
                lines.append(
                    f"| {d.file_id} | {d.folder.path} | {d.confidence:.2f} | {d.reason[:60]} |"
                )
            lines.append("")

        if needs_review:
            lines.append("## Archivos que necesitan revision (confidence media)")
            lines.append("")
            lines.append("| Archivo | Carpeta sugerida | Confianza | Razon |")
            lines.append("|---------|-----------------|-----------|-------|")
            for d in needs_review:
                lines.append(
                    f"| {d.file_id} | {d.folder.path} | {d.confidence:.2f} | {d.reason[:60]} |"
                )
            lines.append("")

        if auto_move:
            lines.append("## Archivos para mover automaticamente")
            lines.append("")
            lines.append("| Archivo | Carpeta destino | Confianza | Razon |")
            lines.append("|---------|----------------|-----------|-------|")
            for d in auto_move:
                lines.append(
                    f"| {d.file_id} | {d.folder.path} | {d.confidence:.2f} | {d.reason[:60]} |"
                )
            lines.append("")

        lines.append("---")
        lines.append("*Informe generado por FileHub*")

        report_path.write_text("\n".join(lines), encoding="utf-8")
        return report_path
