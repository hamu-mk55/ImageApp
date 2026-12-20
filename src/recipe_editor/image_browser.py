"""GUI-independent image collection discovery and navigation state."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re


IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"})
_DIGIT_PATTERN = re.compile(r"(\d+)")


def natural_sort_key(path: str | Path) -> tuple:
    """Return a deterministic, case-insensitive natural-sort key for a path."""
    name = Path(path).name
    parts = tuple(
        int(part) if part.isdigit() else part.casefold()
        for part in _DIGIT_PATTERN.split(name)
    )
    return parts, name.casefold(), name


def list_image_files(folder: str | Path) -> list[str]:
    """List supported image files immediately below *folder* in natural order."""
    directory = Path(folder)
    paths = [
        path
        for path in directory.iterdir()
        if path.is_file() and path.suffix.casefold() in IMAGE_SUFFIXES
    ]
    return [str(path) for path in sorted(paths, key=natural_sort_key)]


@dataclass
class ImageBrowserState:
    """Transient image navigation state; deliberately not part of a recipe."""

    source_mode: str = "none"
    image_paths: list[str] = field(default_factory=list)
    current_index: int | None = None
    selected_folder: str | None = None

    @property
    def count(self) -> int:
        return len(self.image_paths)

    @property
    def current_path(self) -> str | None:
        if self.current_index is None or not 0 <= self.current_index < self.count:
            return None
        return self.image_paths[self.current_index]

    def clear(self) -> None:
        self.source_mode = "none"
        self.image_paths = []
        self.current_index = None
        self.selected_folder = None

    def set_single(self, path: str | Path, source_mode: str = "single") -> None:
        if source_mode not in {"single", "sample"}:
            raise ValueError(f"単一画像のsource_modeが不正です: {source_mode}")
        self.source_mode = source_mode
        self.image_paths = [str(path)]
        self.current_index = 0
        self.selected_folder = None

    def set_folder(self, folder: str | Path, paths: list[str]) -> None:
        if not paths:
            raise ValueError("画像一覧が空です")
        self.source_mode = "folder"
        self.image_paths = list(paths)
        self.current_index = 0
        self.selected_folder = str(folder)

    def contains_index(self, index: int) -> bool:
        return 0 <= index < self.count

