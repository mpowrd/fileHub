from pathlib import Path

import yaml
from pydantic import ValidationError

from .models import ManagedFolder
from .settings import AppSettings


class ConfigError(Exception):
    pass


class AppConfig:
    def __init__(self, config_dir: str | Path = "config"):
        self.config_dir = Path(config_dir)
        self.settings = self._load_settings()
        self.folders = self._load_folders()

    def _load_settings(self) -> AppSettings:
        path = self.config_dir / "settings.yaml"
        if not path.exists():
            return AppSettings()

        data = self._read_yaml(path)
        try:
            return AppSettings(**data)
        except ValidationError as e:
            raise ConfigError(f"Error en settings.yaml: {e}") from e

    def _load_folders(self) -> list[ManagedFolder]:
        path = self.config_dir / "folders.yaml"
        if not path.exists():
            return []

        data = self._read_yaml(path)
        folders_data = data.get("folders", [])
        folders = []

        for item in folders_data:
            try:
                folders.append(ManagedFolder(**item))
            except TypeError as e:
                raise ConfigError(
                    f"Error en carpeta '{item.get('path', '?')}': {e}"
                ) from e

        return sorted(folders, key=lambda f: (-f.priority, f.path))

    @staticmethod
    def _read_yaml(path: Path) -> dict:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return data if data is not None else {}

    def get_folder_by_path(self, path: str) -> ManagedFolder | None:
        for folder in self.folders:
            if folder.path == path:
                return folder
        return None
