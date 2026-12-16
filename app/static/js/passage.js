// The side drawer that shows a cited passage: the chunk itself, with the text just before
// and after it for context. Opened by citation chips in Ask, and by facts, quotes and
// sources in the Overview. The passage is always the original text, never translated.

import * as api from "./api.js";
import { addBookmark } from "./bookmarks.js";
import { button, el, errorBox, loading, toast } from "./dom.js";

const drawer = () => document.getElementById("passage");
const backdrop = () => document.getElementById("drawer-backdrop");
let returnFocusTo = null;
let shownPassage = null;

// Split text into plain text nodes and one <mark> around the quote, if we can find it.
// Words may be split by different spaces or line breaks, so we match word by word.
function withQuoteMarked(text, quote) {
  const words = (quote || "").split(/\s+/).filter(Boolean)
    .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const match = words.length ? new RegExp(words.join("\\s+"), "i").exec(text) : null;
  if (!match) return [document.createTextNode(text)];
  return [
    document.createTextNode(text.slice(0, match.index)),
    el("mark", "rounded bg-amber-200 px-0.5", match[0]),
    document.createTextNode(text.slice(match.index + match[0].length)),
  ];
}

function show(passage, quote) {
  shownPassage = passage;
  document.getElementById("passage-title").textContent = `${passage.filename}, ${passage.page_label}`;
  const body = document.getElementById("passage-body");
  body.replaceChildren();
  if (passage.previous_text) {
    body.append(el("p", "whitespace-pre-wrap text-slate-500", passage.previous_text));
  }
  const cited = el("p", "whitespace-pre-wrap rounded-md border-l-4 border-indigo-400 bg-indigo-50/60 p-3 text-slate-900");
  cited.append(...withQuoteMarked(passage.text, quote));
  body.append(cited);
  if (passage.next_text) {
    body.append(el("p", "whitespace-pre-wrap text-slate-500", passage.next_text));
  }
  if (quote && !cited.querySelector("mark")) {
    // The server checks quotes with normalised text, so a quote may not match here
    // letter for letter. Show it anyway, so the reader knows what to look for.
    body.prepend(el("p", "note-box", `Quote: “${quote}”`));
  }
  document.getElementById("passage-save").hidden = false;
  cited.scrollIntoView({ block: "center" });
}

export async function openPassage(chunkId, quote = "") {
  returnFocusTo = document.activeElement;
  drawer().hidden = false;
  backdrop().hidden = false;
  document.getElementById("passage-title").textContent = "";
  document.getElementById("passage-save").hidden = true;
  const body = document.getElementById("passage-body");
  body.replaceChildren(loading("Loading the passage…"));
  drawer().focus();
  try {
    show(await api.getPassage(chunkId), quote);
  } catch (error) {
    const message = error.status === 404
      ? `${error.message} It may have been deleted, or this session's documents were cleared.`
      : error.message;
    body.replaceChildren(errorBox(message, error.status === 404 ? null : () => openPassage(chunkId, quote)));
  }
}

export function closePassage() {
  if (drawer().hidden) return;
  drawer().hidden = true;
  backdrop().hidden = true;
  if (returnFocusTo) returnFocusTo.focus();
}

export function setUpPassageDrawer() {
  document.getElementById("passage-close").addEventListener("click", closePassage);
  backdrop().addEventListener("click", closePassage);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closePassage();
  });
  document.getElementById("passage-save").addEventListener("click", () => {
    const p = shownPassage;
    if (!p) return;
    const added = addBookmark({
      kind: "passage", doc_id: p.doc_id, chunk_id: p.chunk_id, text: p.text,
      filename: p.filename, page_label: p.page_label,
    });
    toast(added ? "Passage saved." : "This passage is already saved.");
  });
}

// A chip for a fact, quote or source: hover shows the quote, click opens its passage.
export function evidenceChip(text, evidence, className = "chip") {
  const first = evidence && evidence[0];
  const chip = button(text, className, first ? () => openPassage(first.chunk_id, first.quote) : null);
  if (first) chip.title = `“${first.quote}” (click to open the passage)`;
  else chip.disabled = true;
  return chip;
}

// A citation chip: [S2] in answers and reports, [A4] / [B4] in Compare (one colour per
// document). Click opens the cited passage; hover shows where it is.
const CITE_CLASSES = { A: "cite cite-a", B: "cite cite-b" };

export function citeChip(citation, text = citation.label) {
  const chip = button(text, CITE_CLASSES[citation.label[0]] || "cite", () => openPassage(citation.chunk_id));
  chip.title = `${citation.filename}, ${citation.page_label}`;
  chip.setAttribute("aria-label", `Source ${citation.label}: ${citation.filename}, ${citation.page_label}`);
  return chip;
}

// Append text to a node, turning each [S1] / [A4] / [B4] marker the server kept into a
// chip, and **bold** into <strong>. Markers the server dropped are left as plain text.
export function appendCited(node, text, citations) {
  const byLabel = Object.fromEntries(citations.map((c) => [c.label, c]));
  for (const part of text.split(/(\[[A-Z]\d+\])/)) {
    const citation = byLabel[part.slice(1, -1)];
    if (citation) {
      node.append(citeChip(citation));
      continue;
    }
    part.split(/\*\*(.+?)\*\*/).forEach((piece, index) => {
      node.append(index % 2 ? el("strong", "font-semibold", piece) : document.createTextNode(piece));
    });
  }
  return node;
}

// An Ask answer (or a saved one) as a paragraph with its citation chips.
export function answerText(answer) {
  return appendCited(el("p", "whitespace-pre-wrap text-slate-800"), answer.answer, answer.citations);
}
