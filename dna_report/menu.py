from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from .ollama_summary import load_ollama_config, resolve_summary_model_spec, summarize_report_with_ollama, warmup_models_from_config
from .paths import REPORTS_DIR, SUMMARIES_DIR, default_dna_file, dna_tag_from_path, ensure_dir, latest_report
from .report import build_report_text
from .textio import write_text
from .timeutil import now_timestamp


@dataclass
class StepProgress:
    total: int
    current: int = 0

    def step(self, message: str) -> None:
        self.current += 1
        print(f"[{self.current}/{self.total}] {message}", flush=True)


def _ask(prompt: str, default: str) -> str:
    s = input(f"{prompt} [{default}]: ").strip()
    return s or default


def _print_header() -> None:
    print("")
    print("============================================================")
    print("DNA Report Tool")
    print("============================================================")


def _format_size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    if n < 1024 * 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    return f"{n / (1024 * 1024 * 1024):.2f} GB"


def choose_dna_file_interactive() -> Path:
    dna_dir = Path("dna")
    candidates: list[Path] = []
    if dna_dir.exists():
        candidates.extend([p for p in dna_dir.rglob("*.txt") if p.is_file()])
    root = Path("AncestryDNA.txt")
    if root.exists():
        candidates.append(root)

    try:
        default = default_dna_file()
    except FileNotFoundError:
        default = None

    # Add default if it exists but isn't already in the candidates list.
    seen: set[str] = set()
    deduped: list[Path] = []
    for p in ([default] if default else []) + candidates:
        if not p:
            continue
        try:
            key = str(p.resolve())
        except Exception:
            key = str(p)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(p)

    candidates = deduped
    if candidates:
        candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)

    if not candidates:
        # Will raise a helpful error message.
        return default_dna_file()

    def _default_index() -> int:
        if not default:
            return 1
        try:
            d = str(default.resolve())
        except Exception:
            d = str(default)
        for i, p in enumerate(candidates, start=1):
            try:
                r = str(p.resolve())
            except Exception:
                r = str(p)
            if r == d:
                return i
        return 1

    default_idx = _default_index()
    while True:
        print("")
        print("Available DNA files:")
        for i, p in enumerate(candidates, start=1):
            try:
                st = p.stat()
                modified = datetime.fromtimestamp(st.st_mtime).astimezone().strftime("%Y-%m-%d %H:%M:%S")
                meta = f"{_format_size(st.st_size)}, modified {modified}"
            except Exception:
                meta = "metadata unavailable"
            suffix = " (default)" if i == default_idx else ""
            print(f"{i}) {p} ({meta}){suffix}")
        print("")

        raw = _ask("Select DNA file number or enter a path", str(default_idx)).strip()
        if raw.isdigit():
            idx = int(raw)
            if 1 <= idx <= len(candidates):
                chosen = candidates[idx - 1]
                print(f"Selected: {chosen}")
                return chosen
            print(f"Invalid number. Choose 1-{len(candidates)}.")
            continue

        chosen = Path(raw)
        if chosen.exists() and chosen.is_file():
            print(f"Selected: {chosen}")
            return chosen
        print("That path does not exist (or is not a file). Try again.")


def build_report_workflow(*, dna_path: Optional[Path] = None, timestamp: Optional[str] = None) -> Path:
    progress = StepProgress(total=3)

    progress.step("Resolving inputs and output paths")
    dna_path = Path(dna_path) if dna_path else default_dna_file()
    dna_tag = dna_tag_from_path(dna_path)
    rs_dict_path = Path("rs_dict.csv")
    report_dict_path = Path("report_dict.csv")
    reports_root = ensure_dir(REPORTS_DIR)
    reports_dir = ensure_dir(reports_root / dna_tag)
    ts = timestamp or now_timestamp()
    out_path = reports_dir / f"dna_report__{ts}.txt"
    print(f"  DNA:         {dna_path}", flush=True)
    print(f"  DNA tag:     {dna_tag}", flush=True)
    print(f"  rs_dict:     {rs_dict_path}", flush=True)
    print(f"  report_dict: {report_dict_path}", flush=True)
    print(f"  out:         {out_path}", flush=True)

    progress.step("Building report text")
    report_text = build_report_text(
        dna_path=dna_path,
        rs_dict_path=rs_dict_path,
        report_dict_path=report_dict_path,
    )

    progress.step("Writing report file")
    write_text(out_path, report_text)
    print(f"Done: {out_path}", flush=True)
    return out_path


def summarize_report_workflow(*, report_path: Optional[Path] = None, timestamp: Optional[str] = None) -> dict:
    progress = StepProgress(total=4)

    progress.step("Selecting report to summarize")
    if report_path is None:
        report_path = latest_report(REPORTS_DIR)
        if report_path is None:
            legacy = Path("dna_report.txt")
            if legacy.exists():
                report_path = legacy
            else:
                raise FileNotFoundError("No report found. Run 'Build report' first.")
    report_path = Path(report_path)
    print(f"  report: {report_path}", flush=True)

    progress.step("Loading prompt/config and preparing outputs")
    prompt_file = Path("dna_summarize_prompt.txt")
    if not prompt_file.exists():
        prompt_file = None
    config_file = Path("ollama_config.json")
    summaries_dir = ensure_dir(SUMMARIES_DIR)

    cfg = load_ollama_config(config_file)
    spec = resolve_summary_model_spec(cfg)
    print(f"  model: {spec['name']}", flush=True)

    progress.step("Running Ollama model")

    def log(msg: str) -> None:
        print(f"  {msg}", flush=True)

    result = summarize_report_with_ollama(
        report_path=report_path,
        prompt_file=prompt_file,
        config_file=config_file,
        summaries_dir=summaries_dir,
        run_timestamp=timestamp,
        log=log,
    )

    progress.step("Summary outputs written")
    print(f"  prompt used: {result['prompt_used']}", flush=True)
    print(f"  summary:     {result['summary']}", flush=True)
    return result


def build_then_summarize_workflow(*, dna_path: Optional[Path] = None) -> None:
    ts = now_timestamp()
    report_path = build_report_workflow(dna_path=dna_path, timestamp=ts)
    summarize_report_workflow(report_path=report_path, timestamp=ts)


def warmup_ollama_workflow() -> None:
    progress = StepProgress(total=2)
    progress.step("Loading Ollama config and checking models")

    def log(msg: str) -> None:
        print(f"  {msg}", flush=True)

    config_file = Path("ollama_config.json")
    if not config_file.exists():
        raise FileNotFoundError("Missing ollama_config.json")

    progress.step("Warming up configured models (short prompt)")
    warmup_models_from_config(
        config_file=config_file,
        log=log,
        progress_interval_s=5.0,
        timeout_s=300.0,
        max_num_predict=32,
    )


def menu_main() -> int:
    while True:
        _print_header()
        print("1) Build report (default DNA)")
        print("2) Build report (choose DNA file)")
        print("3) Summarize latest report with Ollama (defaults)")
        print("4) Build report + summarize (default DNA)")
        print("5) Build report + summarize (choose DNA file)")
        print("6) Warm up Ollama models (quick test)")
        print("7) Show folders")
        print("8) Exit")
        print("")

        choice = _ask("Choose an option", "1")
        try:
            if choice == "1":
                build_report_workflow()
            elif choice == "2":
                dna_path = choose_dna_file_interactive()
                build_report_workflow(dna_path=dna_path)
            elif choice == "3":
                summarize_report_workflow()
            elif choice == "4":
                build_then_summarize_workflow()
            elif choice == "5":
                dna_path = choose_dna_file_interactive()
                build_then_summarize_workflow(dna_path=dna_path)
            elif choice == "6":
                warmup_ollama_workflow()
            elif choice == "7":
                print(f"  dna/:       {Path('dna').resolve()}")
                print(f"  reports/:   {REPORTS_DIR.resolve()}")
                print(f"  summaries/: {SUMMARIES_DIR.resolve()}")
            elif choice == "8":
                return 0
            else:
                print("Invalid option. Choose 1-8.")
        except Exception as e:
            print("")
            print("ERROR:")
            print(f"  {e}")

        _ = input("\nPress Enter to return to the menu...")


def run(argv: Optional[list[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv:
        # Forward to package CLI when args are provided.
        from .cli import main as pkg_main

        return int(pkg_main(argv))
    return menu_main()
