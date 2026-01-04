from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .paths import REPORTS_DIR, dna_tag_from_path, ensure_dir, report_tag_from_path, slugify_model_name
from .textio import read_text, write_text
from .timeutil import now_iso, now_timestamp


PLACEHOLDER = "<<<REPORT_TEXT>>>"

BUILTIN_PROMPT = f"""You are reading a personal DNA SNP report generated from an AncestryDNA raw file and curated dictionaries.

MANDATORY RULES:
1) ONLY use information explicitly present in the report text. Do not guess missing SNPs/genotypes.
2) For any non-trivial claim, QUOTE the exact report line(s) that support it.
3) Separate output into:
   (A) What was found (facts; with quotes)
   (B) What it might imply (cautious; not diagnostic)
   (C) Practical next steps (low-risk; labs/questions; no prescriptions)
   (D) What NOT to over-interpret (GWAS/tiny effects)
4) Do NOT diagnose. Do NOT prescribe medications. Do NOT claim certainty.

REPORT:
{PLACEHOLDER}
"""


def load_ollama_config(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise RuntimeError(f"Missing config file: {path}")
    cfg = json.loads(read_text(path))
    if not isinstance(cfg, dict):
        raise RuntimeError("Config must be a JSON object.")
    if "model" not in cfg and ("models" not in cfg or not isinstance(cfg["models"], list) or len(cfg["models"]) == 0):
        raise RuntimeError("Config must contain either 'model' or a non-empty 'models' list.")
    return cfg


def resolve_summary_model_spec(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """
    Return the single model spec to use for summarization.

    Supported config shapes:
    - {"model": "llama3.1:8b", "params": {...}}
    - {"model": {"name": "llama3.1:8b", "params": {...}}}
    - Legacy: {"models": [{"name": "...", "params": {...}}]} (must be length 1)
    - Mixed: {"model": "name", "models": [...]} (params may be looked up by name in models[])
    """

    def _normalize(name: str, params: Any) -> Dict[str, Any]:
        name2 = str(name or "").strip()
        if not name2:
            raise RuntimeError("Config model name must be a non-empty string.")
        params2: Dict[str, Any] = params if isinstance(params, dict) else {}
        return {"name": name2, "params": params2}

    if "model" in cfg:
        model_val = cfg.get("model")
        if isinstance(model_val, str):
            model_name = model_val.strip()
            params: Any = None
            models_val = cfg.get("models")
            if isinstance(models_val, list):
                for spec in models_val:
                    if not isinstance(spec, dict):
                        continue
                    n = spec.get("name") or spec.get("model")
                    if isinstance(n, str) and n.strip() == model_name:
                        params = spec.get("params")
                        break
            if params is None:
                params = cfg.get("params")
            return _normalize(model_name, params)

        if isinstance(model_val, dict):
            model_name = model_val.get("name") or model_val.get("model")
            params: Any = model_val.get("params")
            if params is None:
                models_val = cfg.get("models")
                if isinstance(models_val, list):
                    for spec in models_val:
                        if not isinstance(spec, dict):
                            continue
                        n = spec.get("name") or spec.get("model")
                        if isinstance(n, str) and str(model_name or "").strip() == n.strip():
                            params = spec.get("params")
                            break
            if params is None:
                params = cfg.get("params")
            return _normalize(str(model_name or ""), params)

        raise RuntimeError("Config 'model' must be a string or object.")

    models_val = cfg.get("models")
    if not isinstance(models_val, list) or len(models_val) == 0:
        raise RuntimeError("Config must contain 'model' or a non-empty 'models' list.")
    if len(models_val) != 1:
        raise RuntimeError("Config contains multiple models; set 'model' to choose one for summarization.")
    spec0 = models_val[0]
    if not isinstance(spec0, dict):
        raise RuntimeError("Config models[0] must be an object.")
    return _normalize(spec0.get("name") or spec0.get("model") or "", spec0.get("params"))


def resolve_warmup_model_specs(cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Return model specs to warm up.

    - If config contains a non-empty models[] list, warm those.
    - Otherwise warm the single summary model.
    """

    out: List[Dict[str, Any]] = []
    models_val = cfg.get("models")
    if isinstance(models_val, list) and models_val:
        for spec in models_val:
            if not isinstance(spec, dict):
                continue
            name = spec.get("name") or spec.get("model")
            if not isinstance(name, str) or not name.strip():
                continue
            params = spec.get("params")
            out.append({"name": name.strip(), "params": params if isinstance(params, dict) else {}})
        if out:
            return out

    return [resolve_summary_model_spec(cfg)]


def build_prompt(report_text: str, prompt_file: Optional[Path]) -> str:
    if prompt_file and prompt_file.exists():
        template = read_text(prompt_file)
    else:
        template = BUILTIN_PROMPT

    if PLACEHOLDER in template:
        return template.replace(PLACEHOLDER, report_text)
    return template.rstrip() + "\n\nREPORT:\n" + report_text


def ollama_base_url() -> str:
    host = (os.environ.get("OLLAMA_HOST") or "127.0.0.1:11434").strip()
    if not host:
        host = "127.0.0.1:11434"
    if "://" not in host:
        host = "http://" + host
    return host.rstrip("/")


def list_ollama_models(*, timeout_s: float = 5.0) -> List[str]:
    url = ollama_base_url() + "/api/tags"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as e:
        raise RuntimeError(
            "Could not connect to Ollama\n"
            f"URL: {url}\n"
            f"Reason: {getattr(e, 'reason', e)}\n"
        ) from e

    obj = json.loads(body)
    models = obj.get("models", [])
    out: List[str] = []
    if isinstance(models, list):
        for m in models:
            if not isinstance(m, dict):
                continue
            name = m.get("name") or m.get("model")
            if isinstance(name, str) and name.strip():
                out.append(name.strip())
    return out


def list_running_models(*, timeout_s: float = 5.0) -> List[str]:
    url = ollama_base_url() + "/api/ps"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as e:
        raise RuntimeError(
            "Could not connect to Ollama\n"
            f"URL: {url}\n"
            f"Reason: {getattr(e, 'reason', e)}\n"
        ) from e

    obj = json.loads(body)
    models = obj.get("models", [])
    out: List[str] = []
    if isinstance(models, list):
        for m in models:
            if not isinstance(m, dict):
                continue
            name = m.get("name") or m.get("model")
            if isinstance(name, str) and name.strip():
                out.append(name.strip())
    return out


def run_ollama(
    model_name: str,
    params: Dict[str, Any],
    prompt: str,
    *,
    timeout_s: float = 60 * 60,
    progress_interval_s: float = 10.0,
    log: Optional[Callable[[str], None]] = None,
) -> str:
    # We use the HTTP API so we can pass generation options (temperature, top_p, etc).
    url = ollama_base_url() + "/api/generate"

    payload: Dict[str, Any] = {
        "model": model_name,
        "prompt": prompt,
        "stream": True,
        # Avoid "thinking-only" output; we want actual response text.
        "think": False,
    }
    if params:
        payload["options"] = params

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})

    start = time.monotonic()
    stop = threading.Event()
    received_chars = 0
    first_output_logged = False

    def heartbeat() -> None:
        # Prints even if the server hasn't produced the first token yet.
        while not stop.wait(progress_interval_s):
            if not log:
                continue
            elapsed = int(time.monotonic() - start)
            loaded_note = ""
            try:
                running = list_running_models(timeout_s=1.0)
                loaded_note = " (loaded)" if model_name in set(running) else " (not loaded yet)"
            except Exception:
                loaded_note = ""
            log(f"{model_name}: still running ({elapsed}s elapsed, ~{received_chars} chars received){loaded_note}")

    if log:
        threading.Thread(target=heartbeat, daemon=True).start()

    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            chunks: List[str] = []
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                piece = json.loads(line)
                if isinstance(piece.get("error"), str):
                    raise RuntimeError(str(piece["error"]))
                text = piece.get("response")
                if isinstance(text, str) and text:
                    chunks.append(text)
                    received_chars += len(text)
                    if log and not first_output_logged:
                        first_output_logged = True
                        elapsed = int(time.monotonic() - start)
                        log(f"{model_name}: first output received after {elapsed}s")
                if piece.get("done") is True:
                    break
            return "".join(chunks).strip() + "\n"
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", errors="replace")
        except Exception:
            err_body = ""
        raise RuntimeError(
            "Ollama HTTP request failed\n"
            f"URL: {url}\n"
            f"HTTP status: {e.code}\n"
            f"Body:\n{err_body.strip()}\n"
        ) from e
    except urllib.error.URLError as e:
        raise RuntimeError(
            "Could not connect to Ollama\n"
            f"URL: {url}\n"
            f"Reason: {getattr(e, 'reason', e)}\n"
        ) from e
    finally:
        stop.set()


def dna_tag_from_report(report_path: Path, report_text: str) -> str:
    try:
        rel = report_path.resolve().relative_to(REPORTS_DIR.resolve())
        if len(rel.parts) >= 2 and rel.parts[0]:
            return str(rel.parts[0])
    except Exception:
        pass

    m = re.search(r"^DNA file:\s*(.+)$", report_text, flags=re.MULTILINE)
    if m:
        dna_str = (m.group(1) or "").strip()
        if dna_str:
            return dna_tag_from_path(Path(dna_str))

    return "unknown_dna"


def warmup_models_from_config(
    *,
    config_file: Path,
    prompt: str = "Reply with exactly: READY",
    max_num_predict: int = 32,
    timeout_s: float = 300.0,
    progress_interval_s: float = 5.0,
    log: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    cfg = load_ollama_config(config_file)
    model_specs: List[Dict[str, Any]] = resolve_warmup_model_specs(cfg)

    available = set(list_ollama_models())
    running_before = set(list_running_models())
    if log:
        log(f"Ollama host: {ollama_base_url()}")
        log("Available models:")
        for m in sorted(available):
            log(f"- {m}")
        if running_before:
            log("Models currently loaded (ollama ps):")
            for m in sorted(running_before):
                log(f"- {m}")

    results: Dict[str, Any] = {"ok": True, "models": {}}
    for spec in model_specs:
        name = str(spec.get("name") or "").strip()
        if not name:
            continue
        if name not in available:
            results["ok"] = False
            results["models"][name] = {"ok": False, "error": "not installed"}
            if log:
                log(f"{name}: NOT INSTALLED")
            continue

        params = dict(spec.get("params", {}) or {})
        params["num_predict"] = min(int(params.get("num_predict", max_num_predict) or max_num_predict), max_num_predict)

        if log:
            log(f"{name}: warming up...")
        t0 = time.monotonic()
        try:
            out = run_ollama(
                name,
                params,
                prompt,
                timeout_s=timeout_s,
                progress_interval_s=progress_interval_s,
                log=log,
            )
            elapsed = round(time.monotonic() - t0, 2)
            results["models"][name] = {"ok": True, "seconds": elapsed, "sample": out.strip()[:120]}
            if log:
                log(f"{name}: OK in {elapsed}s ({results['models'][name]['sample']!r})")
        except Exception as e:
            elapsed = round(time.monotonic() - t0, 2)
            results["ok"] = False
            results["models"][name] = {"ok": False, "seconds": elapsed, "error": str(e)}
            if log:
                log(f"{name}: FAILED in {elapsed}s ({e})")

    return results


def summarize_report_with_ollama(
    *,
    report_path: Path,
    prompt_file: Optional[Path] = None,
    config_file: Path,
    summaries_dir: Path,
    max_chars: int = 450_000,
    run_timestamp: Optional[str] = None,
    log: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    if not report_path.exists():
        raise FileNotFoundError(f"Missing report file: {report_path}")

    report_text = read_text(report_path)
    if max_chars and len(report_text) > max_chars:
        report_text = report_text[:max_chars] + "\n\n[TRUNCATED: report too long]\n"

    prompt = build_prompt(report_text, prompt_file)

    run_ts = run_timestamp or now_timestamp()
    run_iso = now_iso()
    report_tag = report_tag_from_path(report_path)
    dna_tag = dna_tag_from_report(report_path, report_text)

    summaries_root = ensure_dir(summaries_dir / dna_tag)
    prompts_dir = ensure_dir(summaries_root / "prompts")

    out_prompt_used = prompts_dir / f"dna_report_summary_prompt_used__{report_tag}__{run_ts}.txt"
    write_text(out_prompt_used, prompt)

    cfg = load_ollama_config(config_file)
    spec = resolve_summary_model_spec(cfg)
    model_name = spec["name"]
    params = spec.get("params", {}) if isinstance(spec.get("params"), dict) else {}

    available_models: Optional[set[str]] = None
    try:
        available_models = set(list_ollama_models())
    except Exception:
        available_models = None
    if available_models is not None and model_name not in available_models:
        raise RuntimeError(
            f"Ollama model not found: {model_name}\n"
            "Available models (ollama list):\n"
            + "\n".join(f"- {m}" for m in sorted(available_models))
            + "\n"
        )

    model_slug = slugify_model_name(model_name)
    model_dir = ensure_dir(summaries_root / model_slug)
    out_file = model_dir / f"dna_report_summary__{model_slug}__{report_tag}__{run_ts}.txt"

    if log:
        log(f"Running Ollama model: {model_name}")
    t0 = time.monotonic()
    output = run_ollama(model_name, params, prompt, log=log)
    elapsed_s = int(time.monotonic() - t0)
    write_text(out_file, output)
    if log:
        log(f"Finished {model_name} in {elapsed_s}s; wrote {out_file}")

    return {
        "run_timestamp": run_ts,
        "run_iso": run_iso,
        "report": str(report_path),
        "dna_tag": dna_tag,
        "prompt_used": str(out_prompt_used),
        "model": model_name,
        "summary": str(out_file),
    }
