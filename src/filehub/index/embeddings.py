from pathlib import Path

from sentence_transformers import SentenceTransformer

from ..core.settings import EmbeddingSettings


class EmbeddingGenerator:
    def __init__(self, settings: EmbeddingSettings):
        self.settings = settings
        self._model: SentenceTransformer | None = None

    @property
    def model(self) -> SentenceTransformer:
        if self._model is None:
            self._model = SentenceTransformer(
                self.settings.model,
                device=self.settings.device,
            )
        return self._model

    def generate(self, texts: list[str]) -> list[list[float]]:
        embeddings = self.model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return embeddings.tolist()

    def generate_single(self, text: str) -> list[float]:
        return self.generate([text])[0]

    @property
    def dimension(self) -> int:
        return self.settings.dimension
