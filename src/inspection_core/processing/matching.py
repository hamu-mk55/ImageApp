"""Template-matching processing steps."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from inspection_core.processing.common import ProcessingStep, StepResult, StepValidationError


def _read_template_image(path: str, grayscale: bool) -> np.ndarray:
    target = Path(path).expanduser()
    if not target.is_file():
        raise StepValidationError(f"テンプレート画像が見つかりません: {path}")
    try:
        encoded = np.fromfile(str(target), dtype=np.uint8)
    except OSError as exc:
        raise StepValidationError(f"テンプレート画像を読み込めません: {exc}") from None
    flag = cv2.IMREAD_GRAYSCALE if grayscale else cv2.IMREAD_COLOR
    image = cv2.imdecode(encoded, flag)
    if image is None:
        raise StepValidationError("テンプレート画像を読み込めません")
    if image.dtype != np.uint8:
        raise StepValidationError("テンプレート画像は8bit画像を指定してください")
    return image


def _rotate_with_mask(image: np.ndarray, angle: float) -> tuple[np.ndarray, np.ndarray]:
    if abs(angle) < 1e-12:
        return image, np.full(image.shape[:2], 255, dtype=np.uint8)

    height, width = image.shape[:2]
    center = ((width - 1) / 2.0, (height - 1) / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    cosine, sine = abs(matrix[0, 0]), abs(matrix[0, 1])
    rotated_width = max(1, int(np.ceil(height * sine + width * cosine - 1e-9)))
    rotated_height = max(1, int(np.ceil(height * cosine + width * sine - 1e-9)))
    matrix[0, 2] += (rotated_width - 1) / 2.0 - center[0]
    matrix[1, 2] += (rotated_height - 1) / 2.0 - center[1]

    rotated = cv2.warpAffine(
        image,
        matrix,
        (rotated_width, rotated_height),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )
    source_mask = np.full((height, width), 255, dtype=np.uint8)
    mask = cv2.warpAffine(
        source_mask,
        matrix,
        (rotated_width, rotated_height),
        flags=cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )
    return rotated, mask


def _subpixel_peak(score_map: np.ndarray, location: tuple[int, int]) -> tuple[float, float]:
    """Refine a discrete maximum with independent 1D parabola fits."""
    x, y = location
    height, width = score_map.shape[:2]

    def offset(low: float, center: float, high: float) -> float:
        denominator = 2.0 * (low - 2.0 * center + high)
        if abs(denominator) < 1e-12:
            return 0.0
        return float(np.clip((low - high) / denominator, -1.0, 1.0))

    dx = offset(score_map[y, x - 1], score_map[y, x], score_map[y, x + 1]) if 0 < x < width - 1 else 0.0
    dy = offset(score_map[y - 1, x], score_map[y, x], score_map[y + 1, x]) if 0 < y < height - 1 else 0.0
    return x + dx, y + dy


class TemplateMatchStep(ProcessingStep):
    type_name = "TemplateMatch"
    metric_definitions = {
        "match_score": "マッチスコア",
        "match_x": "左上X座標",
        "match_y": "左上Y座標",
        "match_center_x": "中心X座標",
        "match_center_y": "中心Y座標",
        "match_angle": "回転角度",
        "match_width": "検出幅",
        "match_height": "検出高さ",
        "offset_x": "テンプレート画像からのXズレ量",
        "offset_y": "テンプレート画像からのYズレ量",
        "offset_theta": "テンプレート画像からの角度ズレ量",
    }
    params = {
        "template_path": {
            "type": "file",
            "default": "",
            "label": "テンプレート画像",
            "dialog_title": "テンプレート画像を選択してください",
            "filetypes": [
                ("画像", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"),
                ("すべて", "*.*"),
            ],
            "select_region": True,
            "select_region_label": "領域選択",
        },
        "template_left": {
            "type": "int", "default": 0, "min": 0, "max": 100000,
            "label": "テンプレート領域 left",
        },
        "template_top": {
            "type": "int", "default": 0, "min": 0, "max": 100000,
            "label": "テンプレート領域 top",
        },
        "template_right": {
            "type": "int", "default": 0, "min": 0, "max": 100000,
            "label": "テンプレート領域 right（0: 画像右端）",
        },
        "template_bottom": {
            "type": "int", "default": 0, "min": 0, "max": 100000,
            "label": "テンプレート領域 bottom（0: 画像下端）",
        },
        "grayscale": {
            "type": "bool",
            "default": True,
            "label": "グレースケールで照合",
        },
        "angle_min": {
            "type": "float",
            "default": 0.0,
            "min": -180.0,
            "max": 180.0,
            "label": "探索角度 最小",
        },
        "angle_max": {
            "type": "float",
            "default": 0.0,
            "min": -180.0,
            "max": 180.0,
            "label": "探索角度 最大",
        },
        "angle_step": {
            "type": "float",
            "default": 1.0,
            "min": 0.1,
            "max": 180.0,
            "label": "探索角度 刻み",
        },
        "subpixel": {
            "type": "bool",
            "default": True,
            "label": "サブピクセル位置推定",
        },
    }

    @classmethod
    def validate_params(cls, values, image_shape=None):
        result = super().validate_params(values, image_shape)
        result["template_path"] = result["template_path"].strip()
        if not result["template_path"]:
            raise StepValidationError("テンプレート画像パスを指定してください")
        if result["angle_min"] > result["angle_max"]:
            raise StepValidationError("探索角度は最小値を最大値以下にしてください")
        left, top = result["template_left"], result["template_top"]
        right, bottom = result["template_right"], result["template_bottom"]
        if right and left >= right:
            raise StepValidationError("テンプレート領域は left < right にしてください")
        if bottom and top >= bottom:
            raise StepValidationError("テンプレート領域は top < bottom にしてください")
        count = int(
            np.ceil((result["angle_max"] - result["angle_min"]) / result["angle_step"])
        ) + 1
        if count > 721:
            raise StepValidationError("回転探索数は721以下にしてください")
        return result

    @staticmethod
    def _angles(values) -> list[float]:
        minimum = values["angle_min"]
        maximum = values["angle_max"]
        step = values["angle_step"]
        count = int(np.floor((maximum - minimum) / step + 1e-9)) + 1
        angles = [minimum + index * step for index in range(count)]
        if angles[-1] < maximum - 1e-9:
            angles.append(maximum)
        return angles

    def run_result(self, input_image, params, context):
        if input_image.dtype != np.uint8 or input_image.ndim not in (2, 3):
            raise StepValidationError("TemplateMatch は uint8 のグレー/BGR画像のみ処理できます")
        values = self.validate_params(params, input_image.shape)
        use_gray = values["grayscale"] or input_image.ndim == 2
        source = (
            input_image
            if input_image.ndim == 2
            else cv2.cvtColor(input_image, cv2.COLOR_BGR2GRAY)
        ) if use_gray else input_image
        template = _read_template_image(values["template_path"], use_gray)
        template_image_height, template_image_width = template.shape[:2]
        left, top = values["template_left"], values["template_top"]
        right = values["template_right"] or template_image_width
        bottom = values["template_bottom"] or template_image_height
        if (
            left >= right
            or top >= bottom
            or right > template_image_width
            or bottom > template_image_height
        ):
            raise StepValidationError(
                "テンプレート領域が画像範囲外です"
                f"（画像: {template_image_width} x {template_image_height}）"
            )
        template = template[top:bottom, left:right]
        if not np.any(template):
            raise StepValidationError("テンプレート画像の有効画素がありません")

        source_height, source_width = source.shape[:2]
        best = None
        for angle in self._angles(values):
            rotated, mask = _rotate_with_mask(template, angle)
            height, width = rotated.shape[:2]
            if height > source_height or width > source_width or cv2.countNonZero(mask) == 0:
                continue
            match_mask = mask
            if rotated.ndim == 3:
                match_mask = np.repeat(mask[:, :, None], rotated.shape[2], axis=2)
            score_map = cv2.matchTemplate(
                source, rotated, cv2.TM_CCORR_NORMED, mask=match_mask
            )
            score_map = np.nan_to_num(score_map, nan=-1.0, posinf=-1.0, neginf=-1.0)
            _, score, _, location = cv2.minMaxLoc(score_map)
            score = float(np.clip(score, 0.0, 1.0))
            if best is None or score > best["score"]:
                best = {
                    "score": score,
                    "angle": float(angle),
                    "location": location,
                    "shape": (height, width),
                    "score_map": score_map,
                }

        if best is None:
            raise StepValidationError("入力画像内に収まるテンプレート角度がありません")

        x, y = best["location"]
        if values["subpixel"]:
            match_x, match_y = _subpixel_peak(best["score_map"], (x, y))
        else:
            match_x, match_y = float(x), float(y)
        height, width = best["shape"]
        metrics = {
            "match_score": best["score"],
            "match_x": match_x,
            "match_y": match_y,
            "match_center_x": match_x + width / 2.0,
            "match_center_y": match_y + height / 2.0,
            "match_angle": best["angle"],
            "match_width": width,
            "match_height": height,
            # 回転後も領域中心は不変なので、外接矩形の寸法が変わっても
            # 中心同士の差で安定した平行移動量を得られる。
            "offset_x": match_x + width / 2.0 - (left + right) / 2.0,
            "offset_y": match_y + height / 2.0 - (top + bottom) / 2.0,
            "offset_theta": best["angle"],
        }

        output = input_image.copy()
        preview = (
            cv2.cvtColor(input_image, cv2.COLOR_GRAY2BGR)
            if input_image.ndim == 2
            else input_image.copy()
        )
        top_left = (int(round(match_x)), int(round(match_y)))
        bottom_right = (top_left[0] + width - 1, top_left[1] + height - 1)
        cv2.rectangle(preview, top_left, bottom_right, (0, 255, 255), 2)
        cv2.drawMarker(
            preview,
            (int(round(metrics["match_center_x"])), int(round(metrics["match_center_y"]))),
            (255, 0, 0),
            cv2.MARKER_CROSS,
            12,
            2,
        )
        cv2.putText(
            preview,
            (
                f"score={best['score']:.3f} "
                f"offset=({metrics['offset_x']:.1f}, {metrics['offset_y']:.1f}, "
                f"{metrics['offset_theta']:.1f}deg)"
            ),
            (max(0, top_left[0]), max(16, top_left[1] - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 255, 255),
            1,
            cv2.LINE_AA,
        )
        score_image = np.clip(best["score_map"], 0.0, 1.0)
        score_image = cv2.applyColorMap(np.uint8(score_image * 255), cv2.COLORMAP_JET)
        return StepResult(
            output_image=output,
            images={"preview": preview, "score_map": score_image},
            metrics=metrics,
        )


class PositionCorrectionStep(ProcessingStep):
    """Align an image using the pose difference reported by TemplateMatch."""

    type_name = "PositionCorrection"
    metric_definitions = {
        "correction_x": "適用したX補正量",
        "correction_y": "適用したY補正量",
        "correction_theta": "適用した角度補正量",
    }
    params = {
        "match_step_id": {
            "type": "str",
            "default": "",
            "label": "参照TemplateMatch",
        },
        "interpolation": {
            "type": "enum",
            "default": "linear",
            "choices": ["nearest", "linear", "cubic"],
            "label": "補間方法",
        },
        "border_value": {
            "type": "int",
            "default": 0,
            "min": 0,
            "max": 255,
            "label": "画像外の埋め値",
        },
    }

    @classmethod
    def validate_params(cls, values, image_shape=None):
        result = super().validate_params(values, image_shape)
        result["match_step_id"] = result["match_step_id"].strip()
        if not result["match_step_id"]:
            raise StepValidationError("参照するTemplateMatchを指定してください")
        return result

    def run_result(self, input_image, params, context):
        if input_image.dtype != np.uint8 or input_image.ndim not in (2, 3):
            raise StepValidationError(
                "PositionCorrection は uint8 のグレー/BGR画像のみ処理できます"
            )
        values = self.validate_params(params, input_image.shape)
        step_id = values["match_step_id"]
        source_metrics = context.get("metrics", {}).get(step_id)
        if source_metrics is None:
            raise StepValidationError(
                f"参照TemplateMatchの測定値を取得できません: {step_id}"
            )
        required = (
            "offset_x", "offset_y", "offset_theta",
            "match_center_x", "match_center_y",
        )
        missing = [key for key in required if key not in source_metrics]
        if missing:
            raise StepValidationError(
                "参照ステップに位置補正用の測定値がありません: " + ", ".join(missing)
            )
        try:
            offset_x, offset_y, offset_theta, center_x, center_y = (
                float(source_metrics[key]) for key in required
            )
        except (TypeError, ValueError):
            raise StepValidationError("位置補正用の測定値が数値ではありません") from None
        if not np.all(np.isfinite([offset_x, offset_y, offset_theta, center_x, center_y])):
            raise StepValidationError("位置補正用の測定値が有限値ではありません")

        # match_center_* is the geometric center of the pixel extent. OpenCV's
        # rotation center is expressed in pixel-center coordinates, hence -0.5.
        rotation_center = (center_x - 0.5, center_y - 0.5)
        # Undo the detected pose: first rotate about the detected region center,
        # then move that center back to its location in the template image.
        matrix = cv2.getRotationMatrix2D(rotation_center, -offset_theta, 1.0)
        matrix[0, 2] -= offset_x
        matrix[1, 2] -= offset_y
        interpolation = {
            "nearest": cv2.INTER_NEAREST,
            "linear": cv2.INTER_LINEAR,
            "cubic": cv2.INTER_CUBIC,
        }[values["interpolation"]]
        height, width = input_image.shape[:2]
        border_value = (
            values["border_value"]
            if input_image.ndim == 2
            else (values["border_value"],) * input_image.shape[2]
        )
        output = cv2.warpAffine(
            input_image,
            matrix,
            (width, height),
            flags=interpolation,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=border_value,
        )
        metrics = {
            "correction_x": -offset_x,
            "correction_y": -offset_y,
            "correction_theta": -offset_theta,
        }
        return StepResult(output_image=output, images={"preview": output.copy()}, metrics=metrics)
