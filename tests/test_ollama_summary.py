import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dna_report.ollama_summary import resolve_summary_model_spec, summarize_report_with_ollama


class TestOllamaSummaryConfig(unittest.TestCase):
    def test_resolve_summary_model_spec_new_schema(self) -> None:
        cfg = {"model": "qwen3:8b", "params": {"temperature": 0.1}}
        spec = resolve_summary_model_spec(cfg)
        self.assertEqual(spec["name"], "qwen3:8b")
        self.assertEqual(spec["params"]["temperature"], 0.1)

    def test_resolve_summary_model_spec_looks_up_params_in_models_list(self) -> None:
        cfg = {
            "model": "qwen3:8b",
            "models": [
                {"name": "qwen3:8b", "params": {"temperature": 0.15}},
                {"name": "deepseek-r1:8b", "params": {"temperature": 0.2}},
            ],
        }
        spec = resolve_summary_model_spec(cfg)
        self.assertEqual(spec["name"], "qwen3:8b")
        self.assertEqual(spec["params"]["temperature"], 0.15)

    def test_resolve_summary_model_spec_requires_selection_with_multiple_models(self) -> None:
        cfg = {"models": [{"name": "a"}, {"name": "b"}]}
        with self.assertRaises(RuntimeError):
            resolve_summary_model_spec(cfg)


class TestSummarizeReportWithOllama(unittest.TestCase):
    def test_writes_prompt_and_summary_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            old_cwd = Path.cwd()
            os.chdir(td_path)
            try:
                report_dir = td_path / "reports" / "TestDNA"
                report_dir.mkdir(parents=True, exist_ok=True)
                report_path = report_dir / "dna_report__20260101_000000.txt"
                report_text = "SOME REPORT LINE\n"
                report_path.write_text(report_text, encoding="utf-8")

                cfg_path = td_path / "ollama_config.json"
                cfg_path.write_text(
                    json.dumps({"model": "qwen3:8b", "params": {"temperature": 0.1}}),
                    encoding="utf-8",
                )

                summaries_dir = td_path / "summaries"

                with patch("dna_report.ollama_summary.run_ollama", return_value="SUMMARY\n"), patch(
                    "dna_report.ollama_summary.list_ollama_models", return_value=["qwen3:8b"]
                ):
                    result = summarize_report_with_ollama(
                        report_path=report_path,
                        prompt_file=None,
                        config_file=cfg_path,
                        summaries_dir=summaries_dir,
                        max_chars=0,
                        run_timestamp="RUNTS",
                        log=None,
                    )

                prompt_used = Path(result["prompt_used"])
                summary_path = Path(result["summary"])
                self.assertTrue(prompt_used.exists())
                self.assertTrue(summary_path.exists())
                self.assertIn("TestDNA", str(prompt_used))
                self.assertIn("TestDNA", str(summary_path))
                self.assertIn("qwen3_8b", str(summary_path))
                self.assertIn("RUNTS", str(summary_path))
                self.assertEqual(summary_path.read_text(encoding="utf-8"), "SUMMARY\n")
                self.assertIn(report_text.strip(), prompt_used.read_text(encoding="utf-8"))
            finally:
                os.chdir(old_cwd)


if __name__ == "__main__":
    unittest.main()

