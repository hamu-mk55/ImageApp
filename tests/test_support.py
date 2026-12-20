"""Shared helpers for the unittest suite."""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))


def write_png(path: Path, image: np.ndarray) -> None:
    """Write an OpenCV image without depending on ASCII-only Windows paths."""
    success, encoded = cv2.imencode(".png", image)
    if not success:
        raise AssertionError("テスト画像をエンコードできません")
    encoded.tofile(str(path))
