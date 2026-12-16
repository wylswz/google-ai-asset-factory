from __future__ import annotations

import ast
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "prompts" / "catalog.json"
PROMPTS_PY = ROOT / "prompts" / "prompts.py"


def run_cli(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    full_env = os.environ.copy()
    if env:
        full_env.update(env)
    executable = args[0]
    if executable.endswith(".py"):
        command = [sys.executable, *args]
    elif executable.endswith(".sh"):
        command = list(args)
    else:
        command = [sys.executable, *args]
    return subprocess.run(
        command,
        cwd=ROOT,
        env=full_env,
        capture_output=True,
        text=True,
        check=True,
    )


class RepoChecks(unittest.TestCase):
    def test_required_files_exist(self) -> None:
        required = [
            "README.md",
            "LICENSE",
            "THIRD_PARTY_NOTICES.md",
            "prompts/prompts.py",
            "prompts/catalog.json",
            "colab/colab_batch.py",
            "colab/google_ai_asset_factory_batch.ipynb",
            "colab/export_notebook.py",
            "colab/preprocess_cutout.py",
            "colab/setup_cuda124.sh",
            "colab/setup_trellis2_env.sh",
            "colab/setup_models_env.sh",
            "colab/run_trellis2.py",
            "colab/run_trellis1.py",
            "colab/run_triposg.py",
            "colab/run_hy21.py",
            "scripts/asset-pipeline.sh",
            "scripts/import-colab-raw.sh",
            "scripts/finalize_glb.py",
            "scripts/register_asset.py",
            "character/build_character.py",
            "character/rig_ai_character.py",
            "character/pose_test.py",
            "character/render_final.py",
            "character/render_raw_glb.py",
            "character/strip_ground.py",
            "character/in_place.py",
            "character/sample-pose.json",
            "character/rigs/kinemiq/KinemIQ_Mannequin.glb",
            "character/rigs/kinemiq/README.txt",
            "docs/WORKFLOW.md",
            "docs/COLAB.md",
            "docs/STYLE_GUIDE.md",
            "docs/BENCHMARKS.md",
        ]
        for rel in required:
            self.assertTrue((ROOT / rel).is_file(), rel)
        self.assertIn("MIT License", (ROOT / "LICENSE").read_text(encoding="utf-8"))

    def test_catalog_schema_and_budgets(self) -> None:
        catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        self.assertEqual(catalog["schemaVersion"], 1)
        self.assertTrue((ROOT / catalog["styleDoc"]).is_file())
        self.assertIn("1024x1024", catalog["presentationSuffix"])
        self.assertIn("watermark", catalog["negativePrompt"].lower())
        self.assertIn("existing copyrighted characters", catalog["negativePrompt"].lower())

        ids: set[str] = set()
        outputs: set[str] = set()
        for asset in catalog["assets"]:
            self.assertRegex(asset["id"], r"^[a-z0-9_]+$")
            self.assertEqual(asset["outputName"], f"{asset['id']}.glb")
            self.assertNotIn(asset["id"], ids)
            self.assertNotIn(asset["outputName"], outputs)
            ids.add(asset["id"])
            outputs.add(asset["outputName"])
            defaults = catalog["categoryDefaults"][asset["category"]]
            self.assertGreater(asset["heightM"], 0.1)
            self.assertLessEqual(asset["heightM"], defaults["heightM"] * 1.5)
            self.assertGreater(asset["maxTris"], 1000)
            self.assertLessEqual(asset["maxTris"], defaults["maxTris"] * 1.5)
            self.assertIn(asset["textureSize"], (512, 1024, 2048))
            self.assertGreater(len(asset["prompt"]), 120)
        self.assertGreaterEqual(len(catalog["assets"]), 4)
        self.assertTrue(any(a["category"] == "character" for a in catalog["assets"]))

    def test_prompt_cli(self) -> None:
        catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        listed = run_cli(str(PROMPTS_PY), "list").stdout
        for asset in catalog["assets"]:
            self.assertIn(f"{asset['id']}\t", listed)

        prompt = run_cli(str(PROMPTS_PY), "prompt", "sample_stone_lantern").stdout
        self.assertIn("--- NEGATIVE ---", prompt)
        self.assertIn("1024x1024", prompt)
        self.assertIn("watermark", prompt)

        card = json.loads(run_cli(str(PROMPTS_PY), "catalog", "sample_wayfarer").stdout)
        self.assertEqual(card["styleId"], catalog["styleId"])
        self.assertEqual(card["category"], "character")

        fallback = json.loads(
            run_cli(str(PROMPTS_PY), "catalog", "ad_hoc_prop", "--allow-missing").stdout
        )
        self.assertEqual(fallback["suite"], "custom")
        self.assertEqual(fallback["outputName"], "ad_hoc_prop.glb")
        self.assertEqual(fallback["heightM"], catalog["categoryDefaults"]["prop"]["heightM"])

        style = json.loads(run_cli(str(PROMPTS_PY), "style").stdout)
        self.assertEqual(style["styleId"], catalog["styleId"])
        self.assertIn("negativePrompt", style)

        with tempfile.TemporaryDirectory() as tmp:
            custom = Path(tmp) / "catalog.json"
            data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
            data["styleId"] = "custom-test-style"
            custom.write_text(json.dumps(data), encoding="utf-8")
            out = json.loads(
                run_cli(
                    str(PROMPTS_PY),
                    "catalog",
                    "sample_stone_lantern",
                    env={"ASSET_FACTORY_CATALOG": str(custom)},
                ).stdout
            )
            self.assertEqual(out["styleId"], "custom-test-style")

    def test_shell_scripts_have_valid_syntax(self) -> None:
        scripts = sorted((ROOT / "scripts").glob("*.sh")) + sorted((ROOT / "colab").glob("*.sh"))
        self.assertGreaterEqual(len(scripts), 5)
        for script in scripts:
            result = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, f"{script}: {result.stderr}")

    def test_python_files_have_valid_syntax(self) -> None:
        files = [
            *sorted((ROOT / "prompts").glob("*.py")),
            *sorted((ROOT / "scripts").glob("*.py")),
            *sorted((ROOT / "colab").glob("*.py")),
            *sorted((ROOT / "character").glob("*.py")),
            *sorted((ROOT / "tests").glob("*.py")),
        ]
        self.assertGreaterEqual(len(files), 10)
        for path in files:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_notebook_matches_source(self) -> None:
        spec = importlib.util.spec_from_file_location("export_notebook", ROOT / "colab" / "export_notebook.py")
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        source = (ROOT / "colab" / "colab_batch.py").read_text(encoding="utf-8")
        expected = module.build_notebook(source)
        notebook_path = ROOT / "colab" / "google_ai_asset_factory_batch.ipynb"
        actual = json.loads(notebook_path.read_text(encoding="utf-8"))
        self.assertEqual(actual, expected)
        self.assertEqual(actual["nbformat"], 4)
        self.assertGreaterEqual(len(actual["cells"]), 8)
        self.assertTrue(all(cell["cell_type"] in ("code", "markdown") for cell in actual["cells"]))
        self.assertTrue(all("source" in cell for cell in actual["cells"]))

    def test_core_scripts_help(self) -> None:
        help_script = run_cli(str(ROOT / "scripts" / "asset-pipeline.sh"), "--help")
        self.assertIn("--from-raw", help_script.stdout)
        self.assertIn("--register", help_script.stdout)
        import_help = run_cli(str(ROOT / "scripts" / "import-colab-raw.sh"), "--help")
        self.assertIn("--all-seeds", import_help.stdout)
        cutout_help = run_cli(str(ROOT / "colab" / "preprocess_cutout.py"), "--help")
        self.assertIn("--input", cutout_help.stdout)
        rig_help = run_cli(str(ROOT / "character" / "in_place.py"), "--help")
        self.assertIn("--joint", rig_help.stdout)

    def test_no_personal_machine_paths(self) -> None:
        text_suffixes = {".py", ".sh", ".md", ".json", ".yml", ".yaml", ".svg", ".txt", ".ipynb"}
        skipped_dirs = {".git", "work", "library", "review", "__pycache__"}
        private_roots = ["/" + "Users/", "/" + "home/"]
        for path in ROOT.rglob("*"):
            if not path.is_file() or path.suffix not in text_suffixes:
                continue
            if any(part in skipped_dirs for part in path.parts):
                continue
            text = path.read_text(encoding="utf-8")
            for prefix in private_roots:
                self.assertNotIn(prefix, text, str(path))


if __name__ == "__main__":
    unittest.main()
