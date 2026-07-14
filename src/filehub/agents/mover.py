import hashlib
import shutil
from pathlib import Path


class MoverError(Exception):
    pass


class Mover:
    def move(self, source: Path, target_folder: Path,
             verify: bool = True) -> Path:
        target_folder = Path(target_folder)
        target_folder.mkdir(parents=True, exist_ok=True)

        target = target_folder / source.name
        if target.exists():
            base = target_folder / source.stem
            counter = 1
            while target.exists():
                target = target_folder / f"{source.stem}_{counter}{source.suffix}"
                counter += 1

        shutil.copy2(str(source), str(target))

        if verify:
            source_hash = self._hash_file(source)
            target_hash = self._hash_file(target)
            if source_hash != target_hash:
                target.unlink(missing_ok=True)
                raise MoverError(
                    f"Hash mismatch al mover '{source.name}': "
                    f"{source_hash[:12]}... vs {target_hash[:12]}..."
                )

        source.unlink()
        return target

    def _hash_file(self, path: Path) -> str:
        sha256 = hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                chunk = f.read(64 * 1024)
                if not chunk:
                    break
                sha256.update(chunk)
        return sha256.hexdigest()
