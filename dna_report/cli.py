from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional, Sequence

from .ollama_summary import summarize_report_with_ollama, warmup_models_from_config
from .paths import REPORTS_DIR, SUMMARIES_DIR, default_dna_file, dna_tag_from_path, ensure_dir, latest_report
from .report import build_report_text
from .textio import write_text
from .timeutil import now_timestamp


def _path(p: str) -> Path:
    return Path(p)


def build_report_cli(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a policy-driven SNP report from an AncestryDNA raw file.")
    parser.add_argument("--dna", type=_path, default=None, help="Path to AncestryDNA raw file (default: auto-detect)")
    parser.add_argument("--rs-dict", type=_path, default=Path("rs_dict.csv"), help="Path to rs_dict.csv")
    parser.add_argument("--report-dict", type=_path, default=Path("report_dict.csv"), help="Path to report_dict.csv")
    parser.add_argument("--reports-dir", type=_path, default=REPORTS_DIR, help="Directory for generated reports")
    parser.add_argument(
        "--allow-complement",
        action="store_true",
        help="Allow A<->T / C<->G complement fallback matching for rs_dict genotypes (debug/legacy dicts)",
    )
    parser.add_argument("--timestamp", type=str, default=None, help="Override timestamp tag for output filename")
    args = parser.parse_args(list(argv) if argv is not None else None)

    dna_path = args.dna or default_dna_file()
    report_ts = args.timestamp or now_timestamp()

    reports_root = ensure_dir(Path(args.reports_dir))
    dna_tag = dna_tag_from_path(Path(dna_path))
    reports_dir = ensure_dir(reports_root / dna_tag)
    out_path = reports_dir / f"dna_report__{report_ts}.txt"

    report_text = build_report_text(
        dna_path=dna_path,
        rs_dict_path=Path(args.rs_dict),
        report_dict_path=Path(args.report_dict),
        allow_complement=bool(args.allow_complement),
    )
    write_text(out_path, report_text)
    print(f"Wrote {out_path}")
    return 0


def summarize_ollama_cli(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Summarize a generated DNA report using a local Ollama model.")
    parser.add_argument("--report", type=_path, default=None, help="Report file to summarize (default: latest in reports/)")
    parser.add_argument("--prompt", type=_path, default=Path("dna_summarize_prompt.txt"), help="Prompt template file")
    parser.add_argument("--config", type=_path, default=Path("ollama_config.json"), help="Ollama config JSON file")
    parser.add_argument("--summaries-dir", type=_path, default=SUMMARIES_DIR, help="Base directory for summaries")
    parser.add_argument("--max-chars", type=int, default=450_000, help="Truncate report text to this many chars (0=off)")
    parser.add_argument("--timestamp", type=str, default=None, help="Override timestamp tag for output filename")
    args = parser.parse_args(list(argv) if argv is not None else None)

    report_path = args.report
    if report_path is None:
        report_path = latest_report(REPORTS_DIR) or Path("dna_report.txt")
    report_path = Path(report_path)

    prompt_file = Path(args.prompt) if args.prompt else None
    if prompt_file and not prompt_file.exists():
        prompt_file = None

    summarize_report_with_ollama(
        report_path=report_path,
        prompt_file=prompt_file,
        config_file=Path(args.config),
        summaries_dir=Path(args.summaries_dir),
        max_chars=int(args.max_chars),
        run_timestamp=args.timestamp,
        log=lambda s: print(s, flush=True),
    )
    return 0


def warmup_ollama_cli(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Warm up / sanity-check Ollama models from ollama_config.json.")
    parser.add_argument("--config", type=_path, default=Path("ollama_config.json"), help="Ollama config JSON file")
    parser.add_argument("--timeout-s", type=float, default=300.0, help="Per-model timeout (seconds)")
    parser.add_argument("--interval-s", type=float, default=5.0, help="Progress heartbeat interval (seconds)")
    parser.add_argument("--max-num-predict", type=int, default=32, help="Max tokens to generate during warmup")
    args = parser.parse_args(list(argv) if argv is not None else None)

    warmup_models_from_config(
        config_file=Path(args.config),
        timeout_s=float(args.timeout_s),
        progress_interval_s=float(args.interval_s),
        max_num_predict=int(args.max_num_predict),
        log=lambda s: print(s, flush=True),
    )
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="dna_report", description="DNA report tooling")
    sub = parser.add_subparsers(dest="cmd")

    p_build = sub.add_parser("build", help="Generate a DNA SNP report")
    p_build.add_argument("--dna", type=_path, default=None)
    p_build.add_argument("--rs-dict", type=_path, default=Path("rs_dict.csv"))
    p_build.add_argument("--report-dict", type=_path, default=Path("report_dict.csv"))
    p_build.add_argument("--reports-dir", type=_path, default=REPORTS_DIR)
    p_build.add_argument("--allow-complement", action="store_true")
    p_build.add_argument("--timestamp", type=str, default=None)

    p_sum = sub.add_parser("summarize", help="Summarize a report with Ollama")
    p_sum.add_argument("--report", type=_path, default=None)
    p_sum.add_argument("--prompt", type=_path, default=Path("dna_summarize_prompt.txt"))
    p_sum.add_argument("--config", type=_path, default=Path("ollama_config.json"))
    p_sum.add_argument("--summaries-dir", type=_path, default=SUMMARIES_DIR)
    p_sum.add_argument("--max-chars", type=int, default=450_000)
    p_sum.add_argument("--timestamp", type=str, default=None)

    p_warm = sub.add_parser("warmup", help="Warm up Ollama models")
    p_warm.add_argument("--config", type=_path, default=Path("ollama_config.json"))
    p_warm.add_argument("--timeout-s", type=float, default=300.0)
    p_warm.add_argument("--interval-s", type=float, default=5.0)
    p_warm.add_argument("--max-num-predict", type=int, default=32)

    args = parser.parse_args(list(argv) if argv is not None else None)
    if not getattr(args, "cmd", None):
        parser.print_help()
        return 2

    if args.cmd == "build":
        argv2 = []
        if args.dna:
            argv2 += ["--dna", str(args.dna)]
        argv2 += [
            "--rs-dict",
            str(args.rs_dict),
            "--report-dict",
            str(args.report_dict),
            "--reports-dir",
            str(args.reports_dir),
        ]
        if args.allow_complement:
            argv2 += ["--allow-complement"]
        if args.timestamp:
            argv2 += ["--timestamp", str(args.timestamp)]
        return build_report_cli(argv2)

    if args.cmd == "summarize":
        argv2 = []
        if args.report:
            argv2 += ["--report", str(args.report)]
        argv2 += [
            "--prompt",
            str(args.prompt),
            "--config",
            str(args.config),
            "--summaries-dir",
            str(args.summaries_dir),
            "--max-chars",
            str(args.max_chars),
        ]
        if args.timestamp:
            argv2 += ["--timestamp", str(args.timestamp)]
        return summarize_ollama_cli(argv2)

    if args.cmd == "warmup":
        return warmup_ollama_cli(
            [
                "--config",
                str(args.config),
                "--timeout-s",
                str(args.timeout_s),
                "--interval-s",
                str(args.interval_s),
                "--max-num-predict",
                str(args.max_num_predict),
            ]
        )

    return 2
