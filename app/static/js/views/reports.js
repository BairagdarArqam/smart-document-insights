// Reports: tick documents, pick a template, and the server writes a report heading by
// heading (POST /reports). Each heading is shown with its citation chips, or as "not
// found" when the documents don't cover it. The report can be saved in this browser or
// exported as the Markdown file the server builds.
//
// We draw the report from its `sections` rather than its Markdown: the page never turns
// server text into HTML, and the sections already say which parts are not found or
// unverified. The Markdown is only used for the export.
//
// Each time the choice changes we "peek" (cached_only=true): if this exact report was
// written before, it is shown at once and costs nothing; if not, a note says writing it
// uses one AI request.

import * as api from "../api.js";
import { addBookmark } from "../bookmarks.js";
import { button, downloadText, el, errorBox, fillSelect, formatDate, languageName, loading, toast } from "../dom.js";
import { appendCited, citeChip } from "../passage.js";
import { readyDocuments, refreshDocuments, state } from "../state.js";

const MAX_DOCS = 5;  // REPORT_MAX_DOCS on the server
const sessionKey = () => `sdi.report.${api.workspaceId()}`;

let current = null;          // { report, documents: [file names] }, the report on screen
let templateChosen = false;  // once the user picks a template, we stop suggesting one
let writing = false;
let peekNumber = 0;          // so a slow, older peek never replaces a newer result
const QUOTA_NOTE = "A new report uses one AI request from today's limit. The same report again is free.";

// --- Templates (from GET /sections) ---

function allTemplates() {
  return state.sections.flatMap((s) => s.report_templates.map((t) => ({ ...t, section: s.key, sectionName: s.name })));
}

// Suggest the template of the section most of the ticked documents belong to.
function suggestedTemplate(templates) {
  const counts = {};
  for (const d of pickedDocuments()) counts[d.section] = (counts[d.section] || 0) + 1;
  const top = Object.keys(counts).sort((a, b) => counts[b] - counts[a])[0] || "general";
  return templates.find((t) => t.section === top) || templates[0];
}

function renderTemplates() {
  const select = document.getElementById("report-template");
  const templates = allTemplates();
  fillSelect(select, templates.map((t) => [t.id, `${t.name} (${t.sectionName})`]));
  if (!templates.length) {
    fillSelect(select, [["", "Templates couldn't be loaded"]]);
  } else if (!templateChosen) {
    select.value = suggestedTemplate(templates).id;
  }
  const chosen = templates.find((t) => t.id === select.value);
  document.getElementById("report-headings").replaceChildren(
    ...(chosen ? chosen.headings.map((h) => el("li", "", h.title)) : []));
}

// --- Which documents ---

function pickedDocuments() {
  return readyDocuments().filter((d) => state.reportDocIds.has(d.id));
}

function renderPicker() {
  const docs = readyDocuments();
  const list = document.getElementById("report-docs");
  if (!docs.length) {
    const note = el("p", "text-xs text-slate-500");
    const link = el("a", "btn-link text-xs", "Upload one in the Library");
    link.href = "#/library";
    note.append(el("span", "", "No documents yet. "), link);
    list.replaceChildren(note);
  } else {
    const full = pickedDocuments().length >= MAX_DOCS;
    list.replaceChildren(...docs.map((d) => {
      const label = el("label", "flex items-start gap-2 text-sm text-slate-700");
      const box = el("input", "mt-0.5 size-4 shrink-0 accent-indigo-600");
      box.type = "checkbox";
      box.checked = state.reportDocIds.has(d.id);
      box.disabled = full && !box.checked;  // at most 5 documents in one report
      box.addEventListener("change", () => {
        if (box.checked) state.reportDocIds.add(d.id); else state.reportDocIds.delete(d.id);
        document.getElementById("report-problem").hidden = true;
        renderPicker();
        peek();
      });
      label.append(box, el("span", "break-all", d.filename));
      return label;
    }));
  }
  renderTemplates();
}

// --- Writing the report ---

function setProblem(text) {
  const problem = document.getElementById("report-problem");
  problem.textContent = text;
  problem.hidden = false;
}

function chosen() {
  return {
    docs: pickedDocuments(),
    template: document.getElementById("report-template").value,
    language: document.getElementById("report-language").value,
  };
}

function showResult(report, docs) {
  current = { report, documents: docs.map((d) => d.filename) };
  sessionStorage.setItem(sessionKey(), JSON.stringify(current));
  renderReport();
}

// Is this report written already? Free: the server never calls the AI for a peek.
async function peek() {
  const mine = ++peekNumber;
  const note = document.getElementById("report-quota");
  const { docs, template, language } = chosen();
  if (!docs.length || !template) {
    note.hidden = true;
    return;
  }
  note.textContent = "Checking whether this report was written before…";
  note.hidden = false;
  try {
    const report = await api.createReport(docs.map((d) => d.id), template, language, true);
    if (mine !== peekNumber) return;
    if (report) {
      note.hidden = true;  // shown below at no cost, so no quota note
      showResult(report, docs);
    } else {
      note.textContent = QUOTA_NOTE;
    }
  } catch {
    // The peek is only a convenience; "Write the report" shows any real error.
    if (mine === peekNumber) note.textContent = QUOTA_NOTE;
  }
}

async function generate() {
  if (writing) return;
  const { docs, template, language } = chosen();
  if (!docs.length) return setProblem("Tick at least one document.");
  if (!template) return setProblem("Choose a template.");
  document.getElementById("report-problem").hidden = true;

  writing = true;
  peekNumber++;  // a peek still on its way must not replace what this writes
  const submit = document.getElementById("report-generate");
  submit.disabled = true;
  submit.textContent = "Writing…";
  const area = document.getElementById("report");
  area.replaceChildren(loading("Writing the report. A new one can take up to a minute…"));
  try {
    showResult(await api.createReport(docs.map((d) => d.id), template, language), docs);
    document.getElementById("report-quota").hidden = true;  // it is cached now
  } catch (error) {
    // 400 and 404 won't change by trying again; 404 means a document was deleted.
    const final = error.status === 400 || error.status === 404;
    area.replaceChildren(errorBox(error.message, final ? null : generate));
    if (error.status === 404) refreshDocuments();
  } finally {
    writing = false;
    submit.disabled = false;
    submit.textContent = "Write the report";
  }
}

// --- Showing a report (also used by Saved) ---

// A heading's text: paragraphs, and "- item" / "1. item" lines as lists.
function richText(text, citations) {
  const box = el("div", "space-y-2 text-slate-800");
  let list = null;
  for (const line of text.split("\n")) {
    const bullet = /^\s*(?:[-*•]|(\d+)[.)])\s+(.*)$/.exec(line);
    if (bullet) {
      const tag = bullet[1] ? "ol" : "ul";
      if (!list || list.tagName.toLowerCase() !== tag) {
        list = el(tag, tag === "ol" ? "list-decimal space-y-1 pl-5" : "list-disc space-y-1 pl-5");
        box.append(list);
      }
      list.append(appendCited(el("li"), bullet[2], citations));
    } else if (line.trim()) {
      list = null;
      box.append(appendCited(el("p", "whitespace-pre-wrap"), line, citations));
    } else {
      list = null;
    }
  }
  return box;
}

function reportSection(section) {
  const part = el("section", "space-y-2 border-t border-slate-100 pt-4 first:border-t-0 first:pt-0");
  const head = el("div", "flex flex-wrap items-center gap-2");
  head.append(el("h3", section.not_found ? "font-semibold text-slate-500" : "font-semibold text-slate-900", section.title));
  if (section.not_found) {
    head.append(el("span", "badge", "Not found"));
    // The server's own sentence, already in the report's language.
    part.append(head, el("p", "text-sm text-slate-500 italic", section.text));
    return part;
  }
  if (!section.verified) head.append(el("span", "badge badge-warn", "Unverified"));
  part.append(head, richText(section.text, section.citations));
  if (!section.verified) {
    part.append(el("p", "text-xs text-amber-800",
      "No source could be checked for this part. Treat it with care."));
  }
  return part;
}

// The headings and the list of sources, without buttons.
export function reportBody(report) {
  const body = el("div", "space-y-4");
  body.append(...report.sections.map(reportSection));
  if (report.citations.length) {
    const sources = el("section", "space-y-2 border-t border-slate-200 pt-4");
    sources.append(el("h3", "text-sm font-semibold text-slate-900", "Sources"));
    const list = el("ul", "space-y-1 text-sm text-slate-700");
    for (const c of report.citations) {
      const item = el("li", "flex flex-wrap items-center gap-1.5");
      item.append(citeChip(c), el("span", "break-all", `${c.filename}, ${c.page_label}`));
      list.append(item);
    }
    sources.append(list);
    body.append(sources);
  }
  return body;
}

export function reportSummary(report, documents) {
  const found = report.sections.filter((s) => !s.not_found).length;
  const missing = report.sections.length - found;
  const bits = [
    `${documents.length === 1 ? "Document" : "Documents"}: ${documents.join(", ")}`,
    languageName(report.language),
    `${found} of ${report.sections.length} headings written${missing ? `, ${missing} not found` : ""}`,
    report.model === "none" ? "no AI call (nothing matched)" : `written by ${report.model}`,
    formatDate(report.generated_at),
  ];
  return el("p", "text-xs text-slate-500 break-words", bits.filter(Boolean).join(" · "));
}

// The file name the server gives the export, e.g. legal_contract_review.md.
export function reportFilename(report) {
  return `${report.template.replace(/\./g, "_")}.md`;
}

async function exportReport() {
  const { report } = current;
  try {
    const file = await api.downloadReport(report.id);
    downloadText(file.text, file.filename);
  } catch (error) {
    if (error.status !== 404) {
      toast(error.message, true);
      return;
    }
    // The server forgot it (a document was deleted, or the 7-day cleanup); the copy we
    // have is the same Markdown, so export that.
    downloadText(report.markdown, reportFilename(report));
    toast("The server no longer has this report, so the copy in this page was exported.");
  }
}

function saveReport() {
  const { report, documents } = current;
  const added = addBookmark({
    kind: "report", doc_id: report.doc_ids[0], text: report.markdown,
    filename: documents.join(", "), report, documents,
  });
  toast(added ? "Report saved." : "This report is already saved.");
}

function renderReport() {
  const area = document.getElementById("report");
  if (!current) {
    area.replaceChildren(el("p", "note-box",
      "Tick documents, choose a template, and press “Write the report”. It appears here."));
    return;
  }
  const { report, documents } = current;
  const card = el("article", "card space-y-4");
  const top = el("div", "flex flex-wrap items-start gap-3");
  const titles = el("div", "mr-auto min-w-0");
  titles.append(el("h2", "text-lg font-semibold text-slate-900", report.template_name),
    reportSummary(report, documents));
  const actions = el("div", "flex gap-2");
  actions.append(button("Save", "btn btn-small", saveReport),
    button("Export .md", "btn btn-small", exportReport));
  top.append(titles, actions);
  card.append(top, reportBody(report));
  area.replaceChildren(card);
}

function restore() {
  try {
    current = JSON.parse(sessionStorage.getItem(sessionKey()) || "null");
  } catch {
    current = null;
  }
}

export function setUp() {
  document.getElementById("report-form").addEventListener("submit", (event) => {
    event.preventDefault();
    generate();
  });
  document.getElementById("report-template").addEventListener("change", () => {
    templateChosen = true;
    renderTemplates();
    peek();
  });
  document.getElementById("report-language").addEventListener("change", peek);
  document.addEventListener("documents-changed", () => {
    if (!document.getElementById("view-reports").hidden) renderPicker();
  });
  restore();
}

export function show() {
  renderPicker();
  renderReport();
  peek();
  refreshDocuments();
}
