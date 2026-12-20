"""Portable model-folder persistence for recipes and referenced image assets."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path

from inspection_core.recipe import Recipe, load_recipe, save_recipe


MODEL_FILENAME = "model.json"
TEMPLATE_DIRECTORY = "templates"
SAMPLE_DIRECTORY = "sample"


def _safe_filename(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    return cleaned or "asset"


def _source_file(path: str, label: str) -> Path:
    source = Path(path).expanduser()
    if not source.is_absolute():
        source = Path.cwd() / source
    source = source.resolve()
    if not source.is_file():
        raise ValueError(f"{label}が見つかりません: {path}")
    return source


def _copy_file_atomically(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and source.samefile(destination):
        return
    handle, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    os.close(handle)
    temporary = Path(temporary_name)
    try:
        shutil.copy2(source, temporary)
        os.replace(temporary, destination)
    except Exception:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise


def _resolve_asset(model_directory: Path, stored_path: str, label: str) -> str:
    asset = Path(stored_path).expanduser()
    if not asset.is_absolute():
        asset = model_directory / asset
    asset = asset.resolve()
    if not asset.is_file():
        raise ValueError(f"{label}がモデルフォルダ内に見つかりません: {stored_path}")
    return str(asset)


def _resolve_assets(recipe: Recipe, model_directory: Path) -> Recipe:
    if recipe.sample_image_path:
        recipe.sample_image_path = _resolve_asset(
            model_directory, recipe.sample_image_path, "サンプル画像"
        )
    for step in recipe.steps:
        if step.get("type") != "TemplateMatch":
            continue
        stored_path = str(step.get("params", {}).get("template_path", ""))
        step["params"]["template_path"] = _resolve_asset(
            model_directory,
            stored_path,
            f"{step.get('name', step['step_id'])}のテンプレート画像",
        )
    return recipe


def save_model_folder(recipe: Recipe, directory: str | os.PathLike[str]) -> Recipe:
    """Save a portable model folder and return a recipe resolved to bundled assets."""
    model_directory = Path(directory).expanduser().resolve()
    if model_directory.exists() and not model_directory.is_dir():
        raise ValueError(f"モデル保存先がフォルダではありません: {model_directory}")
    model_directory.mkdir(parents=True, exist_ok=True)

    portable = recipe.clone()
    if portable.sample_image_path:
        source = _source_file(portable.sample_image_path, "サンプル画像")
        source_name = _safe_filename(source.name)
        filename = source_name
        destination = model_directory / SAMPLE_DIRECTORY / filename
        _copy_file_atomically(source, destination)
        portable.sample_image_path = (Path(SAMPLE_DIRECTORY) / filename).as_posix()

    for step in portable.steps:
        if step.get("type") != "TemplateMatch":
            continue
        source_path = str(step.get("params", {}).get("template_path", ""))
        source = _source_file(
            source_path, f"{step.get('name', step['step_id'])}のテンプレート画像"
        )
        prefix = f"{_safe_filename(step['step_id'])}_"
        source_name = _safe_filename(source.name)
        filename = source_name if source_name.startswith(prefix) else f"{prefix}{source_name}"
        destination = model_directory / TEMPLATE_DIRECTORY / filename
        _copy_file_atomically(source, destination)
        step["params"]["template_path"] = (
            Path(TEMPLATE_DIRECTORY) / filename
        ).as_posix()

    # Write the model last, so it never points at an asset that failed to copy.
    save_recipe(portable, model_directory / MODEL_FILENAME)
    return _resolve_assets(portable, model_directory)


def load_model_folder(directory: str | os.PathLike[str]) -> Recipe:
    """Load model.json and resolve its bundled asset paths for runtime use."""
    model_directory = Path(directory).expanduser().resolve()
    model_path = model_directory / MODEL_FILENAME
    if not model_path.is_file():
        raise ValueError(f"モデルフォルダに {MODEL_FILENAME} がありません: {model_directory}")
    return _resolve_assets(load_recipe(model_path), model_directory)
