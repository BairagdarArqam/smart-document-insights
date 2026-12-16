// Library: upload documents, list them, filter and sort them, change a document's section,
// delete it, or pick several to ask about.
//
// Search, section, language and sort are done by the server (GET /documents). Only the
// status filter runs here, because the API has no status parameter.

import * as api from "../api.js";
import { button, el, errorBox, fillSelect, formatDate, languageName, loading, toast } from "../dom.js";
import { refreshDocuments, sectionOptions, state } from "../state.js";

// The same limits as the server (config.py); the server still checks every file.
const MAX_FILES = 5;
const MAX_MB = 20;
const EXTENSIONS = [".pdf", ".docx", ".txt"];

const picked = new Set();  // documents ticked in the list
let uploading = false;

// --- Filtering and sorting (by the server) ---

const SEARCH_WAIT_MS = 300;  // wait for a pause in typing before searching
let searchTimer = null;
let listNumber = 0;          // so a slow, older reply never replaces a newer one

function serverFilters() {
  return {
    q: document.getElementById("library-search").value.trim(),
    section: document.getElementById("library-section").value,
    language: document.getElementById("library-language").value,
    sort: document.getElementById("library-sort").value,
  };
}

// --- Upload ---

// Catch the obvious problems before sending, so the user isn't kept waiting for them.
function problemWith(file) {
  const name = file.name.toLowerCase();
  if (!EXTENSIONS.some((ext) => name.endsWith(ext))) return "Please upload a PDF, DOCX or TXT file.";
  if (file.size > MAX_MB * 1024 * 1024) return `This file is larger than ${MAX_MB} MB.`;
  return null;
}

function statusLine(ok, text) {
  return el("p", ok ? "text-sm text-emerald-700" : "text-sm text-red-700", `${ok ? "✓" : "✗"} ${text}`);
}

async function upload(fileList) {
  const files = [...fileList];
  const status = document.getElementById("upload-status");
  if (uploading || files.length === 0) return;
  if (files.length > MAX_FILES) {
    status.replaceChildren(errorBox(`Please upload at most ${MAX_FILES} files at a time.`));
    return;
  }
  const lines = [];
  const good = [];
  for (const file of files) {
    const problem = problemWith(file);
    if (problem) lines.push(statusLine(false, `${file.name}: ${problem}`));
    else good.push(file);
  }
  if (good.length === 0) {
    status.replaceChildren(...lines);
    return;
  }
  uploading = true;
  const input = document.getElementById("file-input");
  input.disabled = true;
  const plural = good.length === 1 ? "1 file" : `${good.length} files`;
  status.replaceChildren(loading(`Reading and indexing ${plural}… large files take a minute.`), ...lines);
  try {
    const result = await api.uploadDocuments(good);
    for (const doc of result.documents) lines.push(statusLine(true, `${doc.filename} is ready.`));
    for (const error of result.errors) lines.push(statusLine(false, `${error.filename}: ${error.message}`));
    status.replaceChildren(...lines);
  } catch (error) {
    status.replaceChildren(errorBox(error.message), ...lines);
  } finally {
    uploading = false;
    input.disabled = false;
    input.value = "";
    refreshDocuments();
  }
}

// --- The list ---

const STATUS_BADGES = {
  processing: ["badge badge-warn", "Processing…"],
  failed: ["badge badge-error", "Failed"],
};

async function onSectionChange(doc, select) {
  select.disabled = true;
  try {
    await api.changeSection(doc.id, select.value);
    document.dispatchEvent(new CustomEvent("section-changed", { detail: doc.id }));
    toast("Section changed. The Overview is rebuilt the next time you open it.");
  } catch (error) {
    toast(error.message, true);
  }
  refreshDocuments();
}

async function onDelete(doc) {
  if (!confirm(`Delete ${doc.filename}? Its text, Overview and passages are removed from the server.`)) return;
  try {
    await api.deleteDocument(doc.id);
    picked.delete(doc.id);
    toast(`${doc.filename} deleted.`);
  } catch (error) {
    toast(error.message, true);
  }
  refreshDocuments();
}

function documentRow(doc) {
  const row = el("div", "card flex flex-wrap items-center gap-x-4 gap-y-2 py-3");
  const ready = doc.status === "ready";

  const box = el("input", "size-4 accent-indigo-600");
  box.type = "checkbox";
  box.checked = picked.has(doc.id);
  box.disabled = !ready;
  box.setAttribute("aria-label", `Pick ${doc.filename}`);
  box.addEventListener("change", () => {
    if (box.checked) picked.add(doc.id); else picked.delete(doc.id);
    renderSelectionBar();
  });

  const info = el("div", "min-w-0 flex-1");
  const title = el("div", "flex flex-wrap items-center gap-2");
  const name = el("a", "break-all font-medium text-slate-900 hover:text-indigo-700 hover:underline", doc.filename);
  if (ready) name.href = `#/overview/${encodeURIComponent(doc.id)}`;
  title.append(name);
  if (STATUS_BADGES[doc.status]) title.append(el("span", ...STATUS_BADGES[doc.status]));
  const details = [languageName(doc.language), `${doc.pages} pages`, `${doc.chunk_count} passages`,
    `uploaded ${formatDate(doc.uploaded_at)}`];
  if (doc.times_opened) details.push(`opened ${doc.times_opened === 1 ? "once" : `${doc.times_opened} times`}`);
  info.append(title, el("p", "mt-0.5 text-xs text-slate-500", details.join(" · ")));
  if (doc.error) info.append(el("p", "mt-1 text-xs text-red-700", doc.error));

  // The section is detected at the first Overview; the user can always change it.
  const section = el("label", "flex items-center gap-1.5 text-xs text-slate-500");
  const select = el("select", "field py-1 text-xs");
  fillSelect(select, sectionOptions());
  select.value = doc.section;
  select.disabled = !ready;
  select.setAttribute("aria-label", `Section of ${doc.filename}`);
  select.title = doc.section_source === "user" ? "Chosen by you" : "Detected automatically";
  select.addEventListener("change", () => onSectionChange(doc, select));
  section.append(select, el("span", "", doc.section_source === "user" ? "(yours)" : "(auto)"));

  const actions = el("div", "flex items-center gap-1");
  if (ready) {
    actions.append(
      button("Overview", "btn btn-small", () => { location.hash = `#/overview/${encodeURIComponent(doc.id)}`; }),
      button("Ask", "btn btn-small", () => {
        state.askDocIds = new Set([doc.id]);
        location.hash = "#/ask";
      }),
    );
  }
  actions.append(button("Delete", "btn btn-small btn-danger", () => onDelete(doc)));

  row.append(box, info, section, actions);
  return row;
}

function renderSelectionBar() {
  for (const id of picked) if (!state.documents.some((d) => d.id === id)) picked.delete(id);
  document.getElementById("selection-bar").hidden = picked.size === 0;
  document.getElementById("selection-count").textContent =
    picked.size === 1 ? "1 document selected" : `${picked.size} documents selected`;
  document.getElementById("compare-selected").hidden = picked.size !== 2;
}

function render() {
  fillSelect(document.getElementById("library-section"), [["", "All sections"], ...sectionOptions()]);
  const list = document.getElementById("doc-list");
  if (state.documentsError) {
    list.replaceChildren(errorBox(state.documentsError, refreshDocuments));
    return;
  }
  renderSelectionBar();
  if (state.documents.length === 0) {
    list.replaceChildren(el("p", "note-box",
      "No documents yet. Upload a PDF, DOCX or TXT above to get started."));
    return;
  }
  loadList();
}

// Ask the server for the filtered, sorted list, then apply the status filter here.
async function loadList() {
  const mine = ++listNumber;
  const list = document.getElementById("doc-list");
  try {
    const found = await api.listDocuments(serverFilters());
    if (mine !== listNumber) return;
    const status = document.getElementById("library-status").value;
    const shown = found.filter((d) => !status || d.status === status);
    list.replaceChildren(...(shown.length ? shown.map(documentRow)
      : [el("p", "note-box", "No documents match these filters.")]));
  } catch (error) {
    if (mine === listNumber) list.replaceChildren(errorBox(error.message, loadList));
  }
}

export function setUp() {
  const input = document.getElementById("file-input");
  input.addEventListener("change", () => upload(input.files));

  const zone = document.getElementById("dropzone");
  zone.addEventListener("dragover", (event) => {
    event.preventDefault();
    zone.classList.add("border-indigo-500", "bg-indigo-50");
  });
  zone.addEventListener("dragleave", () => zone.classList.remove("border-indigo-500", "bg-indigo-50"));
  zone.addEventListener("drop", (event) => {
    event.preventDefault();
    zone.classList.remove("border-indigo-500", "bg-indigo-50");
    upload(event.dataTransfer.files);
  });

  document.getElementById("library-search").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(render, SEARCH_WAIT_MS);
  });
  for (const id of ["library-section", "library-language", "library-status", "library-sort"]) {
    document.getElementById(id).addEventListener("change", render);
  }
  document.getElementById("ask-selected").addEventListener("click", () => {
    state.askDocIds = new Set(picked);
    location.hash = "#/ask";
  });
  document.getElementById("report-selected").addEventListener("click", () => {
    state.reportDocIds = new Set([...picked].slice(0, 5));  // a report takes at most 5
    location.hash = "#/reports";
  });
  document.getElementById("compare-selected").addEventListener("click", () => {
    state.compareIds = [...picked];  // in the order they were ticked: A, then B
    location.hash = "#/compare";
  });
  document.getElementById("clear-selection").addEventListener("click", () => {
    picked.clear();
    render();
  });
  document.addEventListener("documents-changed", render);
  document.getElementById("doc-list").replaceChildren(loading("Loading your documents…"));
}

export function show() {
  refreshDocuments();
}
