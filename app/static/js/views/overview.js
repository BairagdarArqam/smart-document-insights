// Overview of one document: key takeaway and biggest-risk cards, fact chips with their
// quotes, the document's sections ranked by the score computed in code (rank.py), all
// warnings, related Acts for legal documents, and starter questions.
//
// The first open of a document builds the Overview with LLM calls; the server caches it
// per language, and we also keep it here so switching tabs never asks again.

import * as api from "../api.js";
import { addBookmark } from "../bookmarks.js";
import { button, el, errorBox, fillSelect, levelBadge, loading, pageLabel, toast } from "../dom.js";
import { evidenceChip } from "../passage.js";
import { findDocument, readyDocuments, refreshDocuments, sectionOptions, state } from "../state.js";

let docId = null;           // the document shown
const cache = new Map();    // "docId|language" -> Overview
let requestNumber = 0;      // so a slow, older reply never replaces a newer one

const SIGNALS = {
  C: "Centrality: how close this section is to what the whole document is about",
  D: "Fact density: amounts, dates, percentages and durations per 1,000 characters",
  K: "Keywords: words that signal obligations, risk or findings for this section type",
  Q: "Question hits: how often questions in this workspace found this section",
};

const box = () => document.getElementById("overview");
const languageChoice = () => document.getElementById("overview-language").value;

// --- Small pieces ---

function heading(text, ...hints) {
  const wrap = el("div", "mb-2 mt-8");
  wrap.append(el("h2", "text-base font-semibold text-slate-900", text));
  for (const hint of hints) wrap.append(el("p", "text-xs text-slate-500", hint));
  return wrap;
}

function saveButton(item) {
  return button("Save", "btn btn-small", () => {
    toast(addBookmark(item) ? "Saved." : "This is already saved.");
  });
}

function quoteButton(evidence) {
  return evidenceChip(`“${evidence.quote}”`, [evidence],
    "block text-left text-sm italic text-slate-600 hover:text-indigo-700 hover:underline");
}

function humanKind(kind) {
  const words = kind.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function askAbout(question) {
  state.askDocIds = new Set([docId]);
  state.askDraft = question;
  location.hash = "#/ask";
}

// --- The parts of an Overview ---

function cards(o, doc) {
  const grid = el("div", "grid gap-4 md:grid-cols-2");

  const takeaway = el("div", "card");
  const top = el("div", "flex items-start justify-between gap-2");
  top.append(el("h2", "text-sm font-semibold uppercase tracking-wide text-indigo-700", "Key takeaway"),
    saveButton({ kind: "overview", doc_id: o.doc_id, filename: doc.filename,
      chunk_id: o.key_takeaway_evidence[0]?.chunk_id, text: `Key takeaway: ${o.key_takeaway}` }));
  takeaway.append(top, el("p", "mt-2 text-slate-900", o.key_takeaway));
  const sources = el("div", "mt-3 flex flex-wrap gap-1.5");
  o.key_takeaway_evidence.forEach((e, i) => sources.append(evidenceChip(`Source ${i + 1}`, [e])));
  takeaway.append(sources);

  const risk = el("div", "card border-amber-300 bg-amber-50/50");
  const riskTop = el("div", "flex items-start justify-between gap-2");
  riskTop.append(el("h2", "text-sm font-semibold uppercase tracking-wide text-amber-800", "Biggest risk or open question"));
  risk.append(riskTop);
  const w = o.biggest_risk;
  if (w) {
    riskTop.append(saveButton({ kind: "overview", doc_id: o.doc_id, filename: doc.filename,
      chunk_id: w.evidence[0]?.chunk_id, text: `Risk (${w.level}): ${w.title}. ${w.explanation}` }));
    const title = el("p", "mt-2 flex flex-wrap items-center gap-2");
    title.append(levelBadge(w.level), el("strong", "text-slate-900", w.title));
    risk.append(title, el("p", "mt-1 text-sm text-slate-700", w.explanation));
    const quotes = el("div", "mt-2 space-y-1");
    for (const e of w.evidence) quotes.append(quoteButton(e));
    risk.append(quotes);
  } else {
    risk.append(el("p", "mt-2 text-sm text-slate-600", "No risks were found in the parts that were read."));
  }
  grid.append(takeaway, risk);
  return grid;
}

// "Licence fee: ₹26,000 per month" when the fact has a label or unit, else just the value.
// Today's API sends only kind and value; label and unit are read if the server adds them.
function factChip(f) {
  let value = f.value;
  if (f.unit && !value.endsWith(f.unit)) value = `${value} ${f.unit}`;
  const chip = evidenceChip(f.label ? `${f.label}: ${value}` : value, f.evidence, "chip fact-chip");
  if (f.label) chip.replaceChildren(el("span", "font-medium", `${f.label}:`), document.createTextNode(` ${value}`));
  return chip;
}

function facts(o) {
  const wrap = el("div");
  wrap.append(heading("Key facts", "Hover a fact to see its quote; click it to open the passage."));
  const byKind = new Map();
  for (const f of o.facts) {
    if (!byKind.has(f.kind)) byKind.set(f.kind, []);
    byKind.get(f.kind).push(f);
  }
  const list = el("dl", "card space-y-3");
  for (const [kind, items] of byKind) {
    const row = el("div", "grid gap-1 sm:grid-cols-[10rem_1fr]");
    const chips = el("dd", "flex flex-wrap gap-1.5");
    for (const f of items) chips.append(factChip(f));
    row.append(el("dt", "pt-0.5 text-xs font-medium uppercase tracking-wide text-slate-500", humanKind(kind)), chips);
    list.append(row);
  }
  wrap.append(list);
  return wrap;
}

// No rank badge: the order shows the rank, and a title's own number ("4. Deposit") is the
// document's clause number, so a "#1" next to it would read as a second number.
function sectionItem(s) {
  const item = el("li", "card");
  const top = el("div", "flex flex-wrap items-baseline gap-x-3 gap-y-1");
  top.append(el("h3", "font-medium text-slate-900", s.title),
    el("span", "text-xs text-slate-500", pageLabel(s.page_start, s.page_end)));
  item.append(top);

  const scoreRow = el("div", "mt-2 flex flex-wrap items-center gap-3");
  const bar = el("div", "h-1.5 w-32 overflow-hidden rounded-full bg-slate-100");
  const fill = el("div", "h-full rounded-full bg-indigo-500");
  fill.style.width = `${Math.round(Math.max(0, Math.min(1, s.score)) * 100)}%`;
  bar.append(fill);
  bar.title = "Score from the four signals, computed in code (never by the LLM)";
  scoreRow.append(bar, el("span", "text-xs font-medium text-slate-700", `score ${s.score.toFixed(2)}`));
  for (const [key, value] of Object.entries(s.signals)) {
    const signal = el("span", "rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-600",
      `${key} ${value.toFixed(2)}`);
    signal.title = SIGNALS[key] || key;
    scoreRow.append(signal);
  }
  item.append(scoreRow);
  if (s.summary) item.append(el("p", "mt-2 text-sm text-slate-700", s.summary));
  item.append(button("Ask about this section", "btn-link mt-2",
    () => askAbout(`What does the section “${s.title}” say?`)));
  return item;
}

function rankedSections(o) {
  const wrap = el("div");
  wrap.append(heading("Sections, most important first",
    "Score = 0.35 C + 0.25 D + 0.25 K + 0.15 Q, computed in code. Hover a signal to see what it measures.",
    "Q counts once questions are asked; until then its weight is shared by C, D and K. Scores are relative within this document."));
  // Sections with a summary are the top ones; the rest fold away to keep the page short.
  const withSummary = o.sections.filter((s) => s.summary);
  const top = withSummary.length ? withSummary : o.sections.slice(0, 5);
  const list = el("ol", "space-y-2");
  top.forEach((s) => list.append(sectionItem(s)));
  wrap.append(list);
  const rest = o.sections.filter((s) => !top.includes(s));
  if (rest.length) {
    const more = el("details", "mt-2");
    more.append(el("summary", "btn-link cursor-pointer", `Show the other ${rest.length} sections`));
    const restList = el("ol", "mt-2 space-y-2");
    rest.forEach((s) => restList.append(sectionItem(s)));
    more.append(restList);
    wrap.append(more);
  }
  return wrap;
}

function warnings(o) {
  const wrap = el("div");
  wrap.append(heading("All warnings", "Low / Medium / High are labels from the AI, shown with the quote they come from."));
  const list = el("ul", "space-y-2");
  for (const w of o.warnings) {
    const item = el("li", "card");
    const title = el("p", "flex flex-wrap items-center gap-2");
    title.append(levelBadge(w.level), el("strong", "text-slate-900", w.title));
    item.append(title, el("p", "mt-1 text-sm text-slate-700", w.explanation));
    for (const e of w.evidence) item.append(quoteButton(e));
    list.append(item);
  }
  wrap.append(list);
  return wrap;
}

function relatedLaws(laws) {
  const wrap = el("div");
  wrap.append(heading("Related Acts", "From our checked list, with official India Code links."));
  const list = el("ul", "card space-y-2");
  for (const law of laws) {
    const item = el("li", "flex flex-wrap items-center gap-2 text-sm");
    const link = el("a", "font-medium text-indigo-700 hover:underline", law.name);
    link.href = law.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    item.append(link, evidenceChip("Why?", law.evidence, "btn-link text-xs"));
    list.append(item);
  }
  wrap.append(list);
  return wrap;
}

function starterQuestions(o) {
  const section = state.sections.find((s) => s.key === o.section);
  const questions = section ? section.starter_questions : [];
  const wrap = el("div");
  if (!questions.length) return wrap;
  wrap.append(heading("Ask next", "Opens Ask with this document selected."));
  const list = el("div", "flex flex-wrap gap-2");
  for (const q of questions) list.append(button(q, "btn text-left", () => askAbout(q)));
  wrap.append(list);
  return wrap;
}

function render(o) {
  const doc = findDocument(o.doc_id) || { filename: "" };
  document.getElementById("overview-section").value = o.section;
  const coverage = el("p", "note-box flex flex-wrap gap-x-3");
  coverage.append(el("span", "font-medium text-slate-700", o.coverage.label),
    el("span", "", "Facts and quotes are checked against the document; anything unchecked was dropped."));
  const parts = [coverage, cards(o, doc)];
  if (o.facts.length) parts.push(facts(o));
  if (o.sections.length) parts.push(rankedSections(o));
  if (o.warnings.length > 1) parts.push(warnings(o));
  const laws = (o.extras && o.extras.related_laws) || [];
  if (laws.length) parts.push(relatedLaws(laws));
  parts.push(starterQuestions(o));
  box().replaceChildren(...parts);
}

function loadingState() {
  const wrap = el("div", "space-y-4");
  wrap.append(loading("Reading the document… This takes up to a minute."));
  const grid = el("div", "grid gap-4 md:grid-cols-2");
  grid.append(el("div", "skeleton h-36"), el("div", "skeleton h-36"));
  wrap.append(grid, el("div", "skeleton h-6 w-1/3"), el("div", "skeleton h-24"), el("div", "skeleton h-24"));
  return wrap;
}

// --- Loading an Overview ---

// Nothing is built until the user says so: building an Overview spends Groq quota.
function buildPrompt() {
  const select = document.getElementById("overview-language");
  const language = select.value === "auto" ? "its own language" : select.options[select.selectedIndex].text;
  const card = el("div", "card max-w-2xl space-y-3");
  card.append(el("h2", "font-semibold text-slate-900", "No Overview yet"),
    el("p", "text-sm text-slate-700", `This document has no Overview in ${language} yet. ` +
      "Building one reads the document with the AI service: it uses some of today's free " +
      "AI quota and takes up to a minute. After that it opens instantly, for everyone in this workspace."),
    button("Build the Overview", "btn btn-primary", () => load(true)));
  return card;
}

// First a cached_only peek (free: no AI call, no quota). Only `build` (the user's click)
// asks the server to build a missing Overview.
async function load(build = false) {
  if (!docId) return;
  const language = languageChoice();
  const key = `${docId}|${language}`;
  if (cache.has(key)) {
    render(cache.get(key));
    return;
  }
  const mine = ++requestNumber;
  box().replaceChildren(build ? loadingState() : loading("Looking for a saved Overview…"));
  try {
    const overview = await api.getOverview(docId, language, !build);
    if (mine !== requestNumber) return;
    if (overview === null) {  // 204: not built yet in this language
      box().replaceChildren(buildPrompt());
      return;
    }
    cache.set(key, overview);
    render(overview);
    if (build) refreshDocuments();  // the section may have just been detected
  } catch (error) {
    if (mine !== requestNumber) return;
    if (error.status === 404) {
      refreshDocuments();
      box().replaceChildren(errorBox(`${error.message} Pick another document above.`));
    } else {
      box().replaceChildren(errorBox(error.message, () => load(build)));
    }
  }
}

function forget(id) {
  for (const key of [...cache.keys()]) if (key.startsWith(`${id}|`)) cache.delete(key);
}

// Before a document is chosen: a short list to pick from (nothing is generated yet).
function renderPicker() {
  const docs = readyDocuments();
  if (state.documentsError) {
    box().replaceChildren(errorBox(state.documentsError, refreshDocuments));
    return;
  }
  if (!docs.length) {
    const note = el("div", "note-box");
    const link = el("a", "btn-link", "Go to the Library");
    link.href = "#/library";
    note.append(el("span", "", "Upload a document first. "), link);
    box().replaceChildren(note);
    return;
  }
  const list = el("div", "grid gap-2 sm:grid-cols-2");
  for (const d of docs) {
    const link = el("a", "card block hover:border-indigo-300");
    link.href = `#/overview/${encodeURIComponent(d.id)}`;
    link.append(el("span", "font-medium text-slate-900", d.filename),
      el("span", "block text-xs text-slate-500", `${d.pages} pages`));
    list.append(link);
  }
  box().replaceChildren(el("p", "mb-3 text-sm text-slate-600", "Choose a document to see its Overview."), list);
}

function syncControls() {
  const docSelect = document.getElementById("overview-doc");
  const docs = readyDocuments();
  fillSelect(docSelect, [["", docs.length ? "Choose a document" : "No documents yet"],
    ...docs.map((d) => [d.id, d.filename])]);
  docSelect.value = docId && findDocument(docId) ? docId : "";
  fillSelect(document.getElementById("overview-section"), sectionOptions());
  const doc = docId && findDocument(docId);
  const sectionSelect = document.getElementById("overview-section");
  sectionSelect.disabled = !doc;
  if (doc) sectionSelect.value = doc.section;
}

export function setUp() {
  document.getElementById("overview-doc").addEventListener("change", (event) => {
    location.hash = event.target.value ? `#/overview/${encodeURIComponent(event.target.value)}` : "#/overview";
  });
  document.getElementById("overview-language").addEventListener("change", () => load());
  document.getElementById("overview-section").addEventListener("change", async (event) => {
    if (!docId) return;
    const select = event.target;
    select.disabled = true;
    try {
      await api.changeSection(docId, select.value);
      forget(docId);
      toast("Section changed. Build the Overview again for the new section.");
      await refreshDocuments();
      load();
    } catch (error) {
      toast(error.message, true);
    } finally {
      select.disabled = false;
    }
  });
  document.addEventListener("section-changed", (event) => forget(event.detail));
  document.addEventListener("documents-changed", () => {
    syncControls();
    if (!document.getElementById("view-overview").hidden && !docId) renderPicker();
  });
}

export function show(param) {
  if (param) {
    if (param !== docId) {
      docId = param;
      box().replaceChildren();
    }
    syncControls();
    load();
  } else if (docId && findDocument(docId)) {
    location.replace(`#/overview/${encodeURIComponent(docId)}`);
    return;
  } else {
    syncControls();
    renderPicker();
  }
  refreshDocuments();
}
