from pathlib import Path

import docx
import fitz


class ExtractionError(Exception):
    pass


class Extractor:
    MAX_CHUNK_CHARS = 1000
    CHUNK_OVERLAP = 100

    SUPPORTED_EXTENSIONS = {
        ".pdf",
        ".docx",
        ".txt",
        ".md",
        ".csv",
        ".json",
        ".xml",
        ".html",
        ".htm",
        ".py",
        ".js",
        ".ts",
        ".java",
        ".c",
        ".cpp",
        ".h",
        ".rs",
        ".go",
        ".yaml",
        ".yml",
        ".toml",
        ".ini",
        ".cfg",
        ".log",
        ".png",
        ".jpg",
        ".jpeg",
        ".tiff",
        ".bmp",
        ".gif",
    }

    def extract(self, path: Path) -> str | None:
        suffix = path.suffix.lower()
        if suffix not in self.SUPPORTED_EXTENSIONS:
            return None

        if suffix == ".pdf":
            return self._extract_pdf(path)
        elif suffix == ".docx":
            return self._extract_docx(path)
        elif suffix in {".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".gif"}:
            return self._extract_image(path)
        else:
            return self._extract_text(path)

    def chunk_text(self, text: str) -> list[str]:
        paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
        if not paragraphs:
            return []

        chunks = []
        current = ""
        for para in paragraphs:
            if len(current) + len(para) + 1 <= self.MAX_CHUNK_CHARS:
                current = f"{current}\n{para}" if current else para
            else:
                if current:
                    chunks.append(current)
                if len(para) > self.MAX_CHUNK_CHARS:
                    current = para[: self.MAX_CHUNK_CHARS]
                else:
                    current = para

        if current:
            chunks.append(current)

        return chunks

    # ── PDF ────────────────────────────────────────────

    def _extract_pdf(self, path: Path) -> str:
        try:
            doc = fitz.open(str(path))
            pages = []
            for page in doc:
                text = page.get_text()
                if text.strip():
                    pages.append(text.strip())
            doc.close()
            return "\n\n".join(pages)
        except Exception as e:
            raise ExtractionError(f"Error extrayendo PDF '{path.name}': {e}") from e

    # ── DOCX ───────────────────────────────────────────

    def _extract_docx(self, path: Path) -> str:
        try:
            doc = docx.Document(str(path))
            paragraphs = [
                p.text.strip() for p in doc.paragraphs if p.text.strip()
            ]
            return "\n\n".join(paragraphs)
        except Exception as e:
            raise ExtractionError(f"Error extrayendo DOCX '{path.name}': {e}") from e

    # ── Imagen (OCR) ───────────────────────────────────

    def _extract_image(self, path: Path) -> str | None:
        try:
            from PIL import Image

            import pytesseract
        except ImportError:
            return None

        try:
            image = Image.open(str(path))
            text = pytesseract.image_to_string(image)
            return text.strip() or None
        except Exception:
            return None

    # ── Texto plano ────────────────────────────────────

    def _extract_text(self, path: Path) -> str | None:
        encodings = ["utf-8", "latin-1", "cp1252"]
        for enc in encodings:
            try:
                with open(path, encoding=enc) as f:
                    return f.read()
            except (UnicodeDecodeError, UnicodeError):
                continue
        return None
