import json
import re
from pathlib import Path

import ollama

from ..core.models import ManagedFile, ManagedFolder, ClassificationDecision, DecisionStatus
from ..core.settings import LLMSettings


class Classifier:
    def __init__(self, llm_settings: LLMSettings, folders: list[ManagedFolder]):
        self.llm_settings = llm_settings
        self.folders = folders

    def classify(self, managed_file: ManagedFile,
                 chunks: list[dict] | None = None,
                 learner_context: str | None = None) -> ClassificationDecision | None:
        folder_list = self._build_folder_list()
        file_context = self._build_file_context(managed_file, chunks or [])
        system_prompt = self._build_system_prompt(folder_list, learner_context)

        try:
            response = ollama.chat(
                model=self.llm_settings.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": file_context},
                ],
                format="json",
                options={"temperature": 0.1},
            )
            content = response["message"]["content"]
            try:
                data = json.loads(content)
            except json.JSONDecodeError:
                data = self._extract_json_from_text(content)
                if data is None:
                    return None
        except Exception:
            return None

        folder = self._find_folder(data.get("folder_path", ""))
        if folder is None:
            return None

        confidence = float(data.get("confidence", 0.0))
        confidence = max(0.0, min(1.0, confidence))

        return ClassificationDecision(
            file_id=managed_file.id or -1,
            folder=folder,
            confidence=confidence,
            reason=data.get("reason", ""),
        )

    def _build_system_prompt(self, folder_list: str,
                            learner_context: str | None = None) -> str:
        prompt = f"""Eres un clasificador de archivos. Debes decidir a que carpeta pertenece cada archivo.

Carpetas disponibles:
{folder_list}

Responde SIEMPRE en JSON con este formato exacto:
{{
    "folder_path": "ruta/de/la/carpeta",
    "confidence": 0.0 a 1.0,
    "reason": "explicacion breve en espanol de por que esta carpeta"
}}

Reglas:
- confidence debe reflejar tu nivel de seguridad real (0.0 = nada seguro, 1.0 = totalmente seguro)
- Si el archivo no encaja claramente en ninguna carpeta, usa confidence < 0.5
- El campo folder_path debe coincidir EXACTAMENTE con una de las rutas listadas
- La razon debe ser en espanol, clara y concisa"""

        if learner_context:
            prompt += f"\n\n{learner_context}\nUsa esta informacion para mejorar tus decisiones."

        return prompt

    def _build_folder_list(self) -> str:
        lines = []
        for f in self.folders:
            tags = ", ".join(f.tags[:8])
            lines.append(
                f"- {f.path}\n"
                f"  Descripcion: {f.description}\n"
                f"  Tags: {tags}\n"
                f"  Prioridad: {f.priority}"
            )
        return "\n".join(lines)

    def _build_file_context(self, managed_file: ManagedFile,
                            chunks: list[dict]) -> str:
        parts = [f"Archivo: {managed_file.name}"]
        if managed_file.mime:
            parts.append(f"Tipo: {managed_file.mime}")

        if chunks:
            text = "\n---\n".join(
                c["text"][:800] for c in chunks[:3]
            )
            parts.append(f"Contenido:\n{text}")
        else:
            parts.append("Contenido: [no se pudo extraer texto]")

        return "\n".join(parts)

    def _find_folder(self, folder_path: str) -> ManagedFolder | None:
        for f in self.folders:
            if f.path == folder_path:
                return f
        for f in self.folders:
            if f.path.lower() == folder_path.lower():
                return f
        for f in self.folders:
            if folder_path in f.path or f.path in folder_path:
                return f
        return None

    def _extract_json_from_text(self, text: str) -> dict | None:
        match = re.search(r"\{[\s\S]*\}", text)
        if not match:
            return None
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            return None
