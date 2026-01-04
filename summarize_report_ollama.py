#!/usr/bin/env python3
"""
Summarize a generated DNA report using a local Ollama model.

Defaults:
- Report:        newest reports/**/dna_report__*.txt (falls back to ./dna_report.txt if present)
- Prompt file:   dna_summarize_prompt.txt (optional; otherwise uses an internal default)
- Ollama config: ollama_config.json

Outputs:
- summaries/<dna-tag>/<model>/dna_report_summary__<model>__<report-tag>__<timestamp>.txt
- summaries/<dna-tag>/prompts/dna_report_summary_prompt_used__<report-tag>__<timestamp>.txt
"""

from __future__ import annotations

from dna_report.cli import summarize_ollama_cli


if __name__ == "__main__":
    raise SystemExit(summarize_ollama_cli())
