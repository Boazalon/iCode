
from contextlib import contextmanager
import os
from pathlib import Path


class Workspace:
    def __init__(self, directory: str):
        self.root = Path(directory).resolve()

        if not self.root.is_dir():
            raise ValueError(
                f"Workspace directory does not exist: {self.root}"
            )

    @contextmanager
    def open_directory(self, parts=()):
        """Anchor trusted, validated relative components without following links."""
        descriptor = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for part in parts:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=descriptor)
                os.close(descriptor)
                descriptor = child
            yield descriptor
        finally:
            os.close(descriptor)

    def write_file(self, filename: str, content: str) -> Path:
        target = (self.root / filename).resolve()

        if not target.is_relative_to(self.root):
            raise ValueError("File is outside the workspace")

        if target.suffix != ".py":
            raise ValueError("Only Python files are allowed")

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

        return target

    def read_file(self, filename: str) -> str:
        target = (self.root / filename).resolve()

        if not target.is_relative_to(self.root):
            raise ValueError("File is outside the workspace")

        return target.read_text(encoding="utf-8")
