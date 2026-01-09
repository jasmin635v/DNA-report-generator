# dna

Generate a policy-driven DNA SNP report from an AncestryDNA raw export, then (optionally) summarize that report using a local Ollama model.

## Layout

- `dna/` - input DNA files (place your raw export here)
- `reports/` - generated reports (timestamped; grouped by DNA file)
- `summaries/` - LLM summaries (timestamped; grouped by DNA file and model)

## Generate a report (defaults)

1. Put your raw file at `dna/AncestryDNA.txt`.
2. Run:
   - `python main.py` (menu; choose "Build report" or "Build report (choose DNA file)")
   - or non-interactive: `python main.py build`

Output goes to `reports/<dna-tag>/dna_report__<YYYYMMDD_HHMMSS>.txt`.

## Summarize with Ollama (defaults)

Configure the model in `ollama_config.json`, then run:

Example `ollama_config.json`:
```json
{
  "model": "qwen3:8b",
  "params": {
    "temperature": 0.15,
    "top_p": 0.9,
    "num_ctx": 8192,
    "num_predict": 1200,
    "repeat_penalty": 1.1
  }
}
```
- `python main.py` (menu; choose "Summarize...")
- or non-interactive: `python main.py summarize`
- or wrapper script: `python summarize_report_ollama.py`

By default it summarizes the newest `reports/**/dna_report__*.txt` and writes:
- `summaries/<dna-tag>/<model-slug>/dna_report_summary__<model-slug>__<report-tag>__<timestamp>.txt`
- `summaries/<dna-tag>/prompts/dna_report_summary_prompt_used__<report-tag>__<timestamp>.txt`

## Troubleshooting

- To confirm Ollama is available and which models are installed: `ollama list`
- To see if a model is currently running/loaded: `ollama ps`
- If summarization feels “stuck”, it may just be slow (8B models on CPU can take minutes); the script prints periodic “still running …” lines while waiting.
- To warm up / sanity-check your configured model(s): `python main.py warmup` (or use menu option "Warm up Ollama models")
- If you see “No matching rule in rs_dict.csv”, add a matching `gt` row (or `gt=ANY`). For legacy rs_dict allele codings, you can debug with `python main.py build --allow-complement`.
- Alternatively, just paste your report to an online LLM

## CLI (optional)

- `python -m dna_report build`
- `python -m dna_report summarize`
- `python -m dna_report warmup`

## GitHub Pages (browser-only)

This repo includes a static Pages site under `docs/` that runs the report locally in the browser using Pyodide.

1. In GitHub, open Settings -> Pages.
2. Set Source to the main branch and `/docs` folder.
3. Visit the Pages URL and drag/drop your AncestryDNA `.txt` file.

Notes:
- The report runs locally in your browser; the DNA file is not uploaded.
- If you update `dna_report` or the CSVs, re-copy them into `docs/py/dna_report/` and `docs/`.
