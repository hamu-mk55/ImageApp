from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from test_support import SOURCE_ROOT, write_png  # noqa: F401

from inspection_core.model_folder import load_model_folder, save_model_folder
from inspection_core.recipe import Recipe, default_step


class ModelFolderTests(unittest.TestCase):
    def test_save_bundles_images_and_load_resolves_runtime_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_directory = root / "入力素材"
            source_directory.mkdir()
            template_path = source_directory / "テンプレート.png"
            sample_path = source_directory / "サンプル.png"
            write_png(template_path, np.arange(20, dtype=np.uint8).reshape(4, 5))
            write_png(sample_path, np.zeros((8, 9, 3), dtype=np.uint8))
            match = default_step("TemplateMatch")
            match["params"]["template_path"] = str(template_path)
            recipe = Recipe(
                recipe_name="フォルダモデル",
                steps=[match],
                sample_image_path=str(sample_path),
            )
            model_directory = root / "モデルA"

            saved = save_model_folder(recipe, model_directory)

            model_path = model_directory / "model.json"
            raw = json.loads(model_path.read_text(encoding="utf-8"))
            stored_template = raw["steps"][0]["params"]["template_path"]
            self.assertEqual(raw["sample_image_path"], "sample/サンプル.png")
            self.assertEqual(
                stored_template,
                f"templates/{match['step_id']}_テンプレート.png",
            )
            self.assertTrue((model_directory / raw["sample_image_path"]).is_file())
            self.assertTrue((model_directory / stored_template).is_file())
            self.assertTrue(Path(saved.sample_image_path).is_absolute())
            self.assertTrue(
                Path(saved.steps[0]["params"]["template_path"]).is_absolute()
            )
            template_bytes = template_path.read_bytes()
            sample_bytes = sample_path.read_bytes()
            template_path.unlink()
            sample_path.unlink()

            loaded = load_model_folder(model_directory)

            self.assertEqual(loaded.recipe_name, "フォルダモデル")
            self.assertEqual(
                Path(loaded.sample_image_path).read_bytes(), sample_bytes
            )
            self.assertEqual(
                Path(loaded.steps[0]["params"]["template_path"]).read_bytes(),
                template_bytes,
            )

    def test_resave_does_not_grow_bundled_asset_names(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template_path = root / "template.png"
            write_png(template_path, np.arange(9, dtype=np.uint8).reshape(3, 3))
            match = default_step("TemplateMatch")
            match["params"]["template_path"] = str(template_path)
            model_directory = root / "model"

            saved = save_model_folder(Recipe(steps=[match]), model_directory)
            save_model_folder(saved, model_directory)

            raw = json.loads(
                (model_directory / "model.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                raw["steps"][0]["params"]["template_path"],
                f"templates/{match['step_id']}_template.png",
            )

    def test_missing_asset_does_not_create_model_json(self):
        with tempfile.TemporaryDirectory() as directory:
            model_directory = Path(directory) / "broken"
            match = default_step("TemplateMatch")
            match["params"]["template_path"] = str(Path(directory) / "missing.png")

            with self.assertRaisesRegex(ValueError, "見つかりません"):
                save_model_folder(Recipe(steps=[match]), model_directory)

            self.assertFalse((model_directory / "model.json").exists())


if __name__ == "__main__":
    unittest.main()
