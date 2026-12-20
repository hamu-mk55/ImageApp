"""Recipe schema, validation and atomic persistence."""

from __future__ import annotations

import copy
import ast
import json
import os
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from inspection_core.processing import STEP_CLASSES, StepValidationError

SCHEMA_VERSION = "2.0"


def new_id(prefix: str = "s") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


@dataclass
class Recipe:
    recipe_name: str = "新しい検査レシピ"
    steps: list[dict[str, Any]] = field(default_factory=list)
    csv_output_enabled: list[dict[str, str]] = field(default_factory=list)
    calibration: dict[str, Any] | None = None
    sample_image_path: str | None = None
    schema_version: str = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "recipe_name": self.recipe_name,
            "steps": copy.deepcopy(self.steps),
            "csv_output_enabled": copy.deepcopy(self.csv_output_enabled),
            "calibration": copy.deepcopy(self.calibration),
            "sample_image_path": self.sample_image_path,
        }

    def clone(self) -> "Recipe":
        return recipe_from_data(self.to_dict())


def default_step(step_type: str, name: str | None = None) -> dict[str, Any]:
    if step_type not in STEP_CLASSES:
        raise ValueError(f"未登録のステップ種別: {step_type}")
    return {
        "step_id": new_id(),
        "type": step_type,
        "name": name or step_type,
        "enabled": True,
        "input_image": {"source": "previous"},
        "params": STEP_CLASSES[step_type].defaults(),
    }


def step_reference_ids(step: dict[str, Any]) -> set[str]:
    """Return every step ID referenced by a step's supported fields."""
    references: set[str] = set()
    input_image = step.get("input_image", {})
    if input_image.get("source") == "step" and input_image.get("step_id"):
        references.add(input_image["step_id"])
    if step.get("type") == "OkNgJudge":
        params = step.get("params", {})
        expression = str(params.get("expression", "")).strip()
        if expression:
            try:
                tree = ast.parse(expression, mode="eval")
            except SyntaxError:
                return references
            references.update(
                node.id
                for node in ast.walk(tree)
                if isinstance(node, ast.Name) and node.id not in {"abs", "min", "max"}
            )
        elif params.get("data_step_id"):
            references.add(params["data_step_id"])
    elif step.get("type") == "PositionCorrection":
        match_step_id = step.get("params", {}).get("match_step_id")
        if match_step_id:
            references.add(match_step_id)
    return references


def recipe_from_data(data: Any) -> Recipe:
    if not isinstance(data, dict):
        raise ValueError("レシピのルートはJSONオブジェクトである必要があります")
    version = data.get("schema_version")
    if version != SCHEMA_VERSION:
        raise ValueError(
            f"未対応のレシピバージョンです: {version!r}（対応: {SCHEMA_VERSION}）"
        )
    allowed_root_fields = {
        "schema_version", "recipe_name", "steps", "csv_output_enabled",
        "calibration", "sample_image_path",
    }
    unknown_root_fields = set(data) - allowed_root_fields
    if unknown_root_fields:
        raise ValueError(
            "未定義のレシピ項目: " + ", ".join(sorted(unknown_root_fields))
        )
    if "steps" not in data or not isinstance(data["steps"], list):
        raise ValueError("steps 配列がありません")
    if any(not isinstance(item, dict) for item in data["steps"]):
        raise ValueError("ステップがオブジェクトではありません")
    steps = copy.deepcopy(data["steps"])
    csv_output_enabled = copy.deepcopy(data.get("csv_output_enabled", []))
    recipe = Recipe(
        recipe_name=str(data.get("recipe_name", "新しい検査レシピ")),
        steps=steps,
        csv_output_enabled=csv_output_enabled,
        calibration=copy.deepcopy(data.get("calibration")),
        sample_image_path=data.get("sample_image_path"),
    )
    validate_recipe(recipe)
    return recipe


def validate_recipe(recipe: Recipe, image_shape=None) -> None:
    if recipe.schema_version != SCHEMA_VERSION:
        raise ValueError(
            f"未対応のレシピバージョンです: {recipe.schema_version!r}（対応: {SCHEMA_VERSION}）"
        )
    ids = [step.get("step_id") for step in recipe.steps]
    if any(not isinstance(step_id, str) or not step_id for step_id in ids) or len(set(ids)) != len(ids):
        raise ValueError("step_id は空でない一意な文字列である必要があります")
    if not isinstance(recipe.csv_output_enabled, list):
        raise ValueError("csv_output_enabled は配列である必要があります")
    enabled_identities = []
    step_lookup = {step["step_id"]: step for step in recipe.steps}
    for item in recipe.csv_output_enabled:
        if not isinstance(item, dict) or not isinstance(item.get("step_id"), str) or not isinstance(item.get("key"), str):
            raise ValueError("csv_output_enabled の項目が不正です")
        identity = (item["step_id"], item["key"])
        step = step_lookup.get(item["step_id"])
        valid_keys = {"status", "judgement", "elapsed_ms", "error"}
        if step is not None and step.get("type") in STEP_CLASSES:
            valid_keys.update(STEP_CLASSES[step["type"]].metric_definitions)
        if step is None or item["key"] not in valid_keys:
            raise ValueError("csv_output_enabled が存在しない出力項目を参照しています")
        enabled_identities.append(identity)
    if len(set(enabled_identities)) != len(enabled_identities):
        raise ValueError("csv_output_enabled に重複があります")
    seen_enabled: set[str] = set()
    for index, step in enumerate(recipe.steps):
        allowed_step_fields = {"step_id", "type", "name", "enabled", "input_image", "params"}
        unknown_step_fields = set(step) - allowed_step_fields
        if unknown_step_fields:
            raise ValueError(
                f"{step.get('name', index + 1)}: 未定義のステップ項目: "
                + ", ".join(sorted(unknown_step_fields))
            )
        step_type = step.get("type")
        if step_type not in STEP_CLASSES:
            raise ValueError(f"{index + 1}番目: 未登録のステップ種別 {step_type}")
        if not isinstance(step.get("params"), dict):
            raise ValueError(f"{step['step_id']}: params はオブジェクトである必要があります")
        try:
            step["params"] = STEP_CLASSES[step_type].validate_params(step["params"], image_shape)
        except StepValidationError as exc:
            raise ValueError(f"{step['name']}: {exc}") from None
        reference = step.get("input_image", {"source": "previous"})
        source = reference.get("source")
        if source not in {"original", "previous", "step"}:
            raise ValueError(f"{step['name']}: 入力画像の参照方法が不正です")
        if source == "step" and (
            not isinstance(reference.get("step_id"), str) or not reference["step_id"]
        ):
            raise ValueError(f"{step['name']}: 入力画像の参照先が指定されていません")
        if step_type == "OkNgJudge":
            judge_params = step["params"]
            direct_ref = judge_params.get("data_step_id")
            expression = str(judge_params.get("expression", "")).strip()
            if expression:
                try:
                    ast.parse(expression, mode="eval")
                except SyntaxError as exc:
                    raise ValueError(f"{step['name']}: 判定式の構文が不正です: {exc.msg}") from None
            elif not direct_ref:
                raise ValueError(f"{step['name']}: 判定式または参照ステップIDが必要です")
        elif step_type == "PositionCorrection":
            match_step_id = step["params"]["match_step_id"]
            referenced_step = next(
                (candidate for candidate in recipe.steps[:index]
                 if candidate.get("step_id") == match_step_id),
                None,
            )
            if referenced_step is not None and referenced_step.get("type") != "TemplateMatch":
                raise ValueError(f"{step['name']}: 参照先はTemplateMatchではありません")
        missing_references = step_reference_ids(step) - seen_enabled
        if missing_references:
            raise ValueError(
                f"{step['name']}: ステップ参照先は前方の有効ステップではありません: "
                + ", ".join(sorted(missing_references))
            )
        if step.get("enabled", True):
            seen_enabled.add(step["step_id"])


def load_recipe(path: str | os.PathLike[str]) -> Recipe:
    with open(path, "r", encoding="utf-8") as stream:
        return recipe_from_data(json.load(stream))


def save_recipe(recipe: Recipe, path: str | os.PathLike[str]) -> None:
    validate_recipe(recipe)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(recipe.to_dict(), stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
