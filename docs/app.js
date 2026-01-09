const state = {
  pyodide: null,
  buildReport: null,
  ready: false,
  pendingFile: null,
  lastBlobUrl: null,
};

const dropzone = document.getElementById("dropzone");
const fileInput = document.getElementById("fileInput");
const chooseButton = document.getElementById("chooseButton");
const statusEl = document.getElementById("status");
const outputEl = document.getElementById("output");
const downloadLink = document.getElementById("downloadLink");
const reportMeta = document.getElementById("reportMeta");
const fileMeta = document.getElementById("fileMeta");

const PY_FILES = [
  "__init__.py",
  "ancestry.py",
  "report.py",
  "report_dict.py",
  "rs_dict.py",
  "traits.py",
  "timeutil.py",
  "csv_utils.py",
];

const CSV_FILES = ["rs_dict.csv", "report_dict.csv"];

function setStatus(message, stateName = "info") {
  statusEl.textContent = message;
  statusEl.dataset.state = stateName;
}

function sanitizeFileName(name) {
  const cleaned = String(name || "").replace(/[^a-zA-Z0-9._-]+/g, "_");
  return cleaned || "dna.txt";
}

function formatSize(bytes) {
  if (!bytes) {
    return "0 KB";
  }
  const kb = bytes / 1024;
  if (kb < 1024) {
    return `${Math.round(kb)} KB`;
  }
  const mb = kb / 1024;
  return `${mb.toFixed(1)} MB`;
}

function formatTimestamp(date) {
  const pad = (value) => String(value).padStart(2, "0");
  return `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}_${pad(date.getHours())}${pad(date.getMinutes())}${pad(date.getSeconds())}`;
}

function setDownload(reportText, baseName) {
  if (state.lastBlobUrl) {
    URL.revokeObjectURL(state.lastBlobUrl);
  }
  const safeBase = sanitizeFileName(baseName).replace(/\.[^/.]+$/, "") || "dna";
  const blob = new Blob([reportText], { type: "text/plain" });
  const url = URL.createObjectURL(blob);
  state.lastBlobUrl = url;
  downloadLink.href = url;
  downloadLink.download = `dna_report__${safeBase}__${formatTimestamp(new Date())}.txt`;
  downloadLink.classList.remove("disabled");
  downloadLink.setAttribute("aria-disabled", "false");
}

function clearDownload() {
  if (state.lastBlobUrl) {
    URL.revokeObjectURL(state.lastBlobUrl);
    state.lastBlobUrl = null;
  }
  downloadLink.href = "#";
  downloadLink.removeAttribute("download");
  downloadLink.classList.add("disabled");
  downloadLink.setAttribute("aria-disabled", "true");
}

function ensureDir(path) {
  try {
    state.pyodide.FS.mkdir(path);
  } catch (err) {
    // Directory already exists.
  }
}

async function loadFileToFs(pyodide, fsPath, url) {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`Failed to load ${url}`);
  }
  const data = new Uint8Array(await response.arrayBuffer());
  pyodide.FS.writeFile(fsPath, data);
}

async function initPyodide() {
  setStatus("Loading Python runtime (first load can take a bit)...", "loading");
  const pyodide = await loadPyodide({ indexURL: "https://cdn.jsdelivr.net/pyodide/v0.24.1/full/" });
  state.pyodide = pyodide;

  setStatus("Loading report engine...", "loading");
  ensureDir("/py");
  ensureDir("/py/dna_report");

  for (const fileName of PY_FILES) {
    await loadFileToFs(pyodide, `/py/dna_report/${fileName}`, `py/dna_report/${fileName}`);
  }

  for (const fileName of CSV_FILES) {
    await loadFileToFs(pyodide, `/${fileName}`, fileName);
  }

  await pyodide.runPythonAsync(`
import sys
sys.path.append("/py")
from pathlib import Path
from dna_report.report import build_report_text


def build_report(dna_path):
    return build_report_text(Path(dna_path), Path("/rs_dict.csv"), Path("/report_dict.csv"))
`);

  state.buildReport = pyodide.globals.get("build_report");
  state.ready = true;
  setStatus("Ready. Drop a DNA .txt file.", "ready");

  if (state.pendingFile) {
    const file = state.pendingFile;
    state.pendingFile = null;
    await runReport(file);
  }
}

async function runReport(file) {
  if (!file || !state.ready) {
    return;
  }

  clearDownload();
  reportMeta.textContent = "";
  outputEl.textContent = "Reading file...";
  setStatus("Reading file...", "loading");

  const buffer = await file.arrayBuffer();
  const safeName = sanitizeFileName(file.name || "dna.txt");
  ensureDir("/input");
  const fsPath = `/input/${safeName}`;
  state.pyodide.FS.writeFile(fsPath, new Uint8Array(buffer));

  setStatus("Generating report...", "loading");
  const result = state.buildReport(fsPath);
  const reportText = typeof result === "string" ? result : result.toString();
  if (result && typeof result.destroy === "function") {
    result.destroy();
  }

  outputEl.textContent = reportText;
  reportMeta.textContent = `Source: ${file.name || safeName}`;
  setStatus("Report ready.", "ready");
  setDownload(reportText, safeName);
}

function handleFile(file) {
  if (!file) {
    return;
  }

  fileMeta.textContent = `${file.name} (${formatSize(file.size)})`;
  if (!state.ready) {
    state.pendingFile = file;
    setStatus("Queued file. Still loading Python...", "loading");
    return;
  }

  runReport(file).catch((err) => {
    setStatus("Failed to generate report.", "error");
    outputEl.textContent = `Error: ${err}`;
  });
}

function attachEvents() {
  chooseButton.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      fileInput.click();
    }
  });

  fileInput.addEventListener("change", (event) => {
    const file = event.target.files[0];
    handleFile(file);
    fileInput.value = "";
  });

  dropzone.addEventListener("dragover", (event) => {
    event.preventDefault();
    dropzone.classList.add("is-drag");
  });

  dropzone.addEventListener("dragleave", () => {
    dropzone.classList.remove("is-drag");
  });

  dropzone.addEventListener("drop", (event) => {
    event.preventDefault();
    dropzone.classList.remove("is-drag");
    const file = event.dataTransfer.files[0];
    handleFile(file);
  });

  window.addEventListener("dragover", (event) => event.preventDefault());
  window.addEventListener("drop", (event) => event.preventDefault());
}

attachEvents();
initPyodide().catch((err) => {
  setStatus("Failed to load Python runtime.", "error");
  outputEl.textContent = `Error: ${err}`;
});
