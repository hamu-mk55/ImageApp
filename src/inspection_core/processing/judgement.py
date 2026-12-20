"""Inspection result judgement steps."""

from __future__ import annotations

import ast
import math
from typing import Any, Mapping

import cv2
import numpy as np

from inspection_core.processing.common import ProcessingStep, StepResult, StepValidationError


class _SafeExpression:
    ALLOWED_BINARY = {
        ast.Add: lambda a, b: a + b,
        ast.Sub: lambda a, b: a - b,
        ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b,
    }
    ALLOWED_COMPARE = {
        ast.Lt: lambda a, b: a < b,
        ast.LtE: lambda a, b: a <= b,
        ast.Gt: lambda a, b: a > b,
        ast.GtE: lambda a, b: a >= b,
        ast.Eq: lambda a, b: a == b,
        ast.NotEq: lambda a, b: a != b,
    }
    ALLOWED_FUNCTIONS = {"abs": abs, "min": min, "max": max}

    @classmethod
    def evaluate(cls, expression: str, metrics: Mapping[str, Mapping[str, Any]]) -> bool:
        try:
            tree = ast.parse(expression, mode="eval")
            value = cls._node(tree.body, metrics)
        except (SyntaxError, TypeError, ValueError, ZeroDivisionError, KeyError) as exc:
            raise StepValidationError(f"判定式を評価できません: {exc}") from None
        if not isinstance(value, (bool, np.bool_)):
            raise StepValidationError("判定式の結果が真偽値ではありません")
        return bool(value)

    @classmethod
    def _node(cls, node, metrics):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, bool)):
            return node.value
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            value = metrics[node.value.id][node.attr]
            if value is None or not isinstance(value, (int, float, bool, np.number)):
                raise ValueError(f"{node.value.id}.{node.attr} に有効な数値がありません")
            value = value.item() if isinstance(value, np.generic) else value
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError("非有限値は判定できません")
            return value
        if isinstance(node, ast.BinOp) and type(node.op) in cls.ALLOWED_BINARY:
            return cls.ALLOWED_BINARY[type(node.op)](
                cls._node(node.left, metrics), cls._node(node.right, metrics)
            )
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = cls._node(node.operand, metrics)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
            values = [bool(cls._node(item, metrics)) for item in node.values]
            return all(values) if isinstance(node.op, ast.And) else any(values)
        if isinstance(node, ast.Compare):
            left = cls._node(node.left, metrics)
            for operator, comparator in zip(node.ops, node.comparators):
                right = cls._node(comparator, metrics)
                if (
                    type(operator) not in cls.ALLOWED_COMPARE
                    or not cls.ALLOWED_COMPARE[type(operator)](left, right)
                ):
                    return False
                left = right
            return True
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in cls.ALLOWED_FUNCTIONS
        ):
            if node.keywords:
                raise ValueError("キーワード引数は使用できません")
            return cls.ALLOWED_FUNCTIONS[node.func.id](
                *[cls._node(arg, metrics) for arg in node.args]
            )
        raise ValueError(f"許可されていない構文: {type(node).__name__}")


class OkNgJudgeStep(ProcessingStep):
    type_name = "OkNgJudge"
    metric_definitions = {"judge_value": "判定値"}
    params = {
        "expression": {"type": "str", "default": "", "label": "判定式", "required": False},
        "data_step_id": {"type": "str", "default": "", "label": "参照ステップID", "required": False},
        "data_key": {"type": "str", "default": "edge_x", "label": "判定データ名"},
        "min_value": {"type": "float", "default": 0, "min": -1e100, "max": 1e100, "label": "最小値"},
        "max_value": {"type": "float", "default": 100000, "min": -1e100, "max": 1e100, "label": "最大値"},
    }

    @classmethod
    def validate_params(cls, values, image_shape=None):
        result = super().validate_params(values, image_shape)
        if not result["expression"].strip() and not result["data_step_id"].strip():
            raise StepValidationError("判定式または参照ステップを指定してください")
        if result["min_value"] > result["max_value"]:
            raise StepValidationError("最小値は最大値以下にしてください")
        return result

    def run_result(self, input_image, params, context):
        values = self.validate_params(params, input_image.shape)
        metrics_by_step = context.get("metrics", {})
        expression = values["expression"].strip()
        try:
            if expression:
                ok = _SafeExpression.evaluate(expression, metrics_by_step)
                judge_value: Any = expression
            else:
                step_id = values["data_step_id"]
                key = values["data_key"]
                value = metrics_by_step.get(step_id, {}).get(key)
                if value is None:
                    raise StepValidationError(
                        f"測定値 {step_id + '.' if step_id else ''}{key} がありません"
                    )
                ok = values["min_value"] <= value <= values["max_value"]
                judge_value = value
        except (StepValidationError, TypeError) as exc:
            return StepResult(
                input_image.copy(),
                metrics={"judge_key": values["data_key"], "judge_value": None},
                judgement="ERROR",
                status="ERROR",
                error=str(exc),
            )
        preview = input_image.copy()
        if preview.ndim == 2:
            preview = cv2.cvtColor(preview, cv2.COLOR_GRAY2BGR)
        label = "OK" if ok else "NG"
        color = (40, 190, 40) if ok else (30, 30, 230)
        cv2.putText(preview, label, (12, 38), cv2.FONT_HERSHEY_SIMPLEX, 1.1, color, 3, cv2.LINE_AA)
        return StepResult(
            input_image.copy(),
            images={"preview": preview},
            metrics={"judge_key": values["data_key"], "judge_value": judge_value},
            judgement=label,
            status="OK",
        )
