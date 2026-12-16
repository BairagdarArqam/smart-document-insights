// Compare: two documents side by side (POST /compare).
//
// The server pairs the parts of A and B in code and says which are the same, changed, or
// only in one document; the AI then describes the differences, citing [A4] / [B4]
// labels. This page shows those differences first, then every part side by side. For a
// changed part we fetch both passages (GET /chunks) and highlight the words that differ,
// with a plain word diff in diff.js: code, not AI.

import * as api from "../api.js";
import { wordDiff, sideOf } from "../diff.js";
import { button, el, errorBox, fillSelect, formatDate, languageName, loading } from "../dom.js";
import { appendCited, citeChip } from "../passage.js";
import { readyDocuments, refreshDocuments, state } from "../state.js";

const sessionKey = () => `sdi.compare.${api.workspaceId()}`;
const STATUS = {  // badge text, badge class, and how the counts line says it
  same: ["Same", "badge", "same"],
  changed: ["Changed", "badge badge-warn", "changed"],
  only_a: ["Only in A", "badge doc-a", "only in A"],
  only_b: ["Only in B", "badge doc-b", "only in B"],
};

let current = null;  // the comparison on screen
let running = false;

// --- Fetching passage text, a few at a time ---

const MAX_AT_ONCE = 4;  // so a long comparison doesn't fire dozens of requests together
const texts = new Map();  // chunk_id -> Promise of the passage text
const waiting = [];
let active = 0;

function pump() {
  while (active < MAX_AT_ONCE && waiting.length) {
    const task = waiting.shift();
    active++;
    task().finally(() => {
      active--;
      pump();
    });
  }
}

function passageText(chunkId) {
  if (!texts.has(chunkId)) {
    const promise = new Promise((resolve, reject) => {
      waiting.push(() => api.getPassage(chunkId).then((p) => resolve(p.text), reject));
      pump();
    });
    promise.catch(() => texts.delete(chunkId));  // let a retry fetch it again
    texts.set(chunkId, promise);
  }
  return texts.get(chunkId);
}

// --- Choosing the two documents ---

function renderPickers() {
  const options = [["", "Choose a document"], ...readyDocuments().map((d) => [d.id, d.filename])];
  const a = document.getElementById("compare-a");
  const b = document.getElementById("compare-b");
  fillSelect(a, options);
  fillSelect(b, options);
  // "Compare these two" in the Library; kept until the documents are loaded and shown.
  if (state.compareIds.length === 2) {
    [a.value, b.value] = state.compareIds;
    if (a.value && b.value) state.compareIds = [];
  }
}

function setProblem(text) {
  const problem = document.getElementById("compare-problem");
  problem.textContent = text;
  problem.hidden = !text;
}

async function run() {
  if (running) return;
  const a = document.getElementById("compare-a").value;
  const b = document.getElementById("compare-b").value;
  if (!a || !b) return setProblem("Choose both documents.");
  if (a === b) return setProblem("Choose two different documents.");
  setProblem("");

  running = true;
  const submit = document.getElementById("compare-run");
  submit.disabled = true;
  submit.textContent = "Comparing…";
  const area = document.getElementById("comparison");
  area.replaceChildren(loading("Comparing the documents. A new comparison can take up to a minute…"));
  try {
    current = await api.compare(a, b, document.getElementById("compare-language").value);
    sessionStorage.setItem(sessionKey(), JSON.stringify(current));
    renderComparison();
  } catch (error) {
    const final = error.status === 400 || error.status === 404;
    area.replaceChildren(errorBox(error.message, final ? null : run));
    if (error.status === 404) refreshDocuments();
  } finally {
    running = false;
    submit.disabled = false;
    submit.textContent = "Compare";
  }
}

// --- The result ---

function header(c) {
  const card = el("div", "card space-y-2");
  for (const [letter, name] of [["A", c.filename_a], ["B", c.filename_b]]) {
    const line = el("p", "flex items-center gap-2 text-sm font-medium text-slate-900");
    line.append(el("span", `badge doc-${letter.toLowerCase()}`, letter), el("span", "break-all", name));
    card.append(line);
  }
  const counts = {};
  for (const p of c.parts) counts[p.status] = (counts[p.status] || 0) + 1;
  const meta = el("p", "text-xs text-slate-500 break-words", [
    c.coverage.label,
    ...Object.keys(STATUS).filter((s) => counts[s]).map((s) => `${counts[s]} ${STATUS[s][2]}`),
    languageName(c.language),
    c.model === "none" ? "no AI call" : c.model,
    formatDate(c.generated_at),
  ].join(" · "));
  card.append(meta);
  return card;
}

function differences(c) {
  const box = el("section", "card space-y-3");
  box.append(el("h2", "font-semibold text-slate-900", `Differences (${c.differences.length})`));
  if (!c.verified) {
    box.append(el("p", "note-box border-amber-200 bg-amber-50 text-amber-900",
      "The AI listed differences, but none cited a passage that could be checked, so none are shown. Use the side-by-side view below."));
  } else if (!c.differences.length) {
    box.append(el("p", "text-sm text-slate-600", c.parts.some((p) => p.status !== "same")
      ? "The text differs in places, but the AI found no change in meaning. The side-by-side view below shows each change."
      : "The two documents have the same text."));
  }
  const list = el("ol", "space-y-3");
  for (const d of c.differences) {
    const item = el("li", "rounded-md border border-slate-200 p-3");
    const head = el("div", "flex flex-wrap items-center gap-2");
    head.append(el("h3", "font-medium text-slate-900", d.title),
      d.cites_both ? el("span", "badge badge-ok", "Cites both") : el("span", "badge", "One side only"));
    item.append(head, appendCited(el("p", "mt-1 text-sm text-slate-800"), d.detail, d.citations));
    list.append(item);
  }
  box.append(list);
  if (c.coverage.parts_sent < c.coverage.parts_total) {
    box.append(el("p", "text-xs text-amber-800",
      `Only ${c.coverage.label.toLowerCase()} by the AI; the rest are still shown side by side below.`));
  }
  return box;
}

// One column of a part: its citation chip on top, then the passage text.
function column(citation, side) {
  const col = el("div", "min-w-0 space-y-1.5");
  if (!citation) {
    col.append(el("p", "text-sm text-slate-400 italic", side === "a" ? "Not in A" : "Not in B"));
    return [col, null];
  }
  const top = el("div", "flex flex-wrap items-center gap-1.5 text-xs text-slate-500");
  top.append(citeChip(citation, `${citation.label} · ${citation.page_label}`));
  const body = el("div", "text-sm leading-relaxed whitespace-pre-wrap text-slate-800 wrap-anywhere");
  body.append(el("div", "skeleton h-16 w-full"));
  col.append(top, body);
  return [col, body];
}

function showRuns(body, runs) {
  body.replaceChildren(...runs.flatMap((run, index) => {
    const space = index ? [document.createTextNode(" ")] : [];
    if (run.op === "removed") return [...space, el("del", "diff-removed", run.text)];
    if (run.op === "added") return [...space, el("ins", "diff-added", run.text)];
    return [...space, document.createTextNode(run.text)];
  }));
}

// Fill both columns: the word diff for a changed part, the plain text otherwise.
async function fillPart(part, bodyA, bodyB) {
  try {
    const [textA, textB] = await Promise.all([
      part.a ? passageText(part.a.chunk_id) : null,
      part.b ? passageText(part.b.chunk_id) : null,
    ]);
    if (part.status === "changed") {
      const runs = wordDiff(textA, textB);
      showRuns(bodyA, sideOf(runs, "a"));
      showRuns(bodyB, sideOf(runs, "b"));
    } else {
      if (bodyA) bodyA.textContent = textA;
      if (bodyB) bodyB.textContent = textB;
    }
  } catch (error) {
    // One message for the part, in the first column; 404 = a document was deleted.
    const retry = error.status === 404 ? null : () => {
      for (const body of [bodyA, bodyB]) if (body) body.replaceChildren(el("div", "skeleton h-16 w-full"));
      fillPart(part, bodyA, bodyB);
    };
    (bodyA || bodyB).replaceChildren(errorBox(error.message, retry));
    if (bodyA && bodyB) bodyB.replaceChildren();
  }
}

function partRow(part) {
  const row = el("div", "rounded-lg border border-slate-200 bg-white p-3");
  const [name, badgeClass] = STATUS[part.status];
  const head = el("div", "mb-2 flex flex-wrap items-center gap-2 text-xs text-slate-500");
  head.append(el("span", badgeClass, name));
  if (part.similarity !== null && part.status === "changed") {
    head.append(el("span", "", `similarity ${part.similarity.toFixed(3)}`));
  }
  const grid = el("div", "grid gap-3 md:grid-cols-2 md:divide-x md:divide-slate-100");
  const [colA, bodyA] = column(part.a, "a");
  const [colB, bodyB] = column(part.b, "b");
  colB.classList.add("md:pl-3");
  grid.append(colA, colB);
  row.append(head, grid);
  fillPart(part, bodyA, bodyB);
  return row;
}

// Identical parts are folded away, and their text loads only when opened.
function sameGroup(parts) {
  const group = el("details", "rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2");
  const pages = [...new Set(parts.map((p) => p.a.page_label))].join(", ");
  group.append(el("summary", "cursor-pointer text-sm text-slate-600",
    `${parts.length === 1 ? "1 identical part" : `${parts.length} identical parts`} (A ${pages})`));
  const inside = el("div", "mt-2 space-y-2");
  group.append(inside);
  group.addEventListener("toggle", () => {
    if (group.open && !inside.childElementCount) inside.append(...parts.map(partRow));
  });
  return group;
}

function sideBySide(c) {
  const box = el("section", "space-y-2");
  box.append(el("h2", "font-semibold text-slate-900", "Side by side"));
  const key = el("p", "flex flex-wrap items-center gap-2 text-xs text-slate-500");
  key.append(el("span", "", "Word changes:"), el("del", "diff-removed", "removed from A"),
    el("ins", "diff-added", "added in B"));
  box.append(key);
  let sameRun = [];
  const flush = () => {
    if (sameRun.length) box.append(sameGroup(sameRun));
    sameRun = [];
  };
  for (const part of c.parts) {
    if (part.status === "same") {
      sameRun.push(part);
    } else {
      flush();
      box.append(partRow(part));
    }
  }
  flush();
  return box;
}

function renderComparison() {
  const area = document.getElementById("comparison");
  if (!current) {
    area.replaceChildren(el("p", "note-box",
      "Choose document A and document B, then press Compare. Put the older version first."));
    return;
  }
  area.replaceChildren(el("div", "space-y-4"));
  area.firstChild.append(header(current), differences(current), sideBySide(current));
}

function restore() {
  try {
    current = JSON.parse(sessionStorage.getItem(sessionKey()) || "null");
  } catch {
    current = null;
  }
}

export function setUp() {
  document.getElementById("compare-form").addEventListener("submit", (event) => {
    event.preventDefault();
    run();
  });
  document.getElementById("compare-swap").addEventListener("click", () => {
    const a = document.getElementById("compare-a");
    const b = document.getElementById("compare-b");
    [a.value, b.value] = [b.value, a.value];
  });
  document.addEventListener("documents-changed", () => {
    if (!document.getElementById("view-compare").hidden) renderPickers();
  });
  restore();
}

export function show() {
  renderPickers();
  if (!document.getElementById("comparison").childElementCount) renderComparison();
  refreshDocuments();
}
