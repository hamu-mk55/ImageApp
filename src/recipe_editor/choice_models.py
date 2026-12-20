"""Build GUI choices while keeping stable recipe IDs as stored values."""

from __future__ import annotations

from inspection_core.processing import STEP_CLASSES


def build_step_reference_choices(steps):
    enabled = [
        (flow_number, step)
        for flow_number, step in enumerate(steps, start=1)
        if step.get("enabled", True)
    ]
    names = [step.get("name", step["type"]) for _, step in enabled]
    choices = [{"value": "", "label": "（判定式を使用）"}]
    for (flow_number, step), name in zip(enabled, names):
        label = name if names.count(name) == 1 else f"{name} ({flow_number:02d})"
        choices.append({"value": step["step_id"], "label": label})
    return choices


def build_input_source_choices(steps):
    choices = [
        {"value": "previous", "label": "直前の出力"},
        {"value": "original", "label": "原画像"},
    ]
    choices.extend(
        {
            "value": step["step_id"],
            "label": f"{step.get('name', step['type'])} ({flow_number:02d})",
        }
        for flow_number, step in enumerate(steps, start=1)
        if step.get("enabled", True)
    )
    return choices


def build_metric_choices(step):
    definitions = STEP_CLASSES[step["type"]].metric_definitions
    return [
        {"value": key, "label": f"{label} ({key})"}
        for key, label in definitions.items()
    ]


def build_template_match_choices(steps):
    """Return enabled TemplateMatch choices with duplicate names disambiguated."""
    matches = [
        (flow_number, step)
        for flow_number, step in enumerate(steps, start=1)
        if step.get("enabled", True) and step.get("type") == "TemplateMatch"
    ]
    names = [step.get("name", "TemplateMatch") for _, step in matches]
    return [
        {
            "value": step["step_id"],
            "label": name if names.count(name) == 1 else f"{name} ({flow_number:02d})",
        }
        for (flow_number, step), name in zip(matches, names)
    ]
