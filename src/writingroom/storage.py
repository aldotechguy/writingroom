from pathlib import Path
from typing import Protocol


class StorageBackend(Protocol):
    def put_object(self, key: str, data: bytes) -> str: ...
    def get_object(self, key: str) -> bytes: ...


class LocalStorageBackend:
    """Local filesystem storage used in dev/test before Cloudflare R2 credentials are wired."""

    def __init__(self, base_dir: str = ".local_storage") -> None:
        self.base_path = Path(base_dir)
        self.base_path.mkdir(parents=True, exist_ok=True)

    def put_object(self, key: str, data: bytes) -> str:
        target = self.base_path / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def get_object(self, key: str) -> bytes:
        return (self.base_path / key).read_bytes()


storage_backend = LocalStorageBackend()
