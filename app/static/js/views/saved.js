// Saved: bookmarked answers, passages and Overview notes from localStorage. They keep
// their own text, so they still read fine after the documents are gone from the server;
// only "Open passage" needs the document to still be there.

import { bookmarksToMarkdown, clearBookmarks, listBookmarks, removeBookmark } from "../bookmarks.js";
import { button, downloadText, el, formatDate } from "../dom.js";
import { answerText, openPassage } from "../passage.js";
import { reportBody, reportFilename, reportSummary } from "./reports.js";

const KIND_LABELS = { answer: "Answer", passage: "Passage", overview: "Overview note", report: "Report" };

function shown() {
  const kind = document.getElementById("saved-kind").value;
  return listBookmarks().filter((b) => !kind || b.kind === kind);
}

function savedCard(b) {
  const card = el("article", "card space-y-2");
  const top = el("div", "flex flex-wrap items-center gap-2 text-xs text-slate-500");
  top.append(el("span", "badge badge-info", KIND_LABELS[b.kind] || b.kind));
  const where = [b.filename, b.page_label].filter(Boolean).join(", ");
  if (where && b.kind !== "report") top.append(el("span", "font-medium text-slate-700", where));
  top.append(el("span", "ml-auto", `Saved ${formatDate(b.saved_at)}`));
  card.append(top);

  if (b.question) card.append(el("p", "text-sm font-medium text-slate-900", b.question));
  if (b.kind === "report") {
    // The whole report is kept, so it reads (and exports) the same after the documents
    // are gone; only the citation chips need the server.
    card.append(el("h3", "text-base font-semibold text-slate-900", b.report.template_name),
      reportSummary(b.report, b.documents), reportBody(b.report));
  } else if (b.kind === "answer") {
    card.append(answerText({ answer: b.text, citations: b.citations || [] }));
  } else {
    card.append(el("p", b.kind === "passage"
      ? "whitespace-pre-wrap border-l-4 border-indigo-200 pl-3 text-sm text-slate-700"
      : "whitespace-pre-wrap text-sm text-slate-800", b.text));
  }

  if (b.kind !== "report" && b.citations && b.citations.length) {
    const sources = el("div", "flex flex-wrap gap-1.5");
    for (const c of b.citations) {
      sources.append(button(`[${c.label}] ${c.filename}, ${c.page_label}`, "chip text-xs",
        () => openPassage(c.chunk_id)));
    }
    card.append(sources);
  }

  const actions = el("div", "flex gap-2");
  if (b.chunk_id) actions.append(button("Open passage", "btn btn-small", () => openPassage(b.chunk_id)));
  if (b.kind === "report") {
    actions.append(button("Export .md", "btn btn-small", () => downloadText(b.text, reportFilename(b.report))));
  }
  actions.append(button("Delete", "btn btn-small btn-danger", () => removeBookmark(b.id)));
  card.append(actions);
  return card;
}

function render() {
  const list = document.getElementById("saved-list");
  const items = shown();
  const total = listBookmarks().length;
  document.getElementById("saved-export").disabled = total === 0;
  document.getElementById("saved-clear").disabled = total === 0;
  if (!items.length) {
    list.replaceChildren(el("p", "note-box", total
      ? "Nothing of this kind saved yet."
      : "Nothing saved yet. Use “Save” on an answer in Ask, a passage, an Overview card or a report."));
    return;
  }
  list.replaceChildren(...items.map(savedCard));
}

function exportMarkdown() {
  downloadText(bookmarksToMarkdown(shown()), "saved-insights.md");
}

export function setUp() {
  document.getElementById("saved-kind").addEventListener("change", render);
  document.getElementById("saved-export").addEventListener("click", exportMarkdown);
  document.getElementById("saved-clear").addEventListener("click", () => {
    if (confirm("Delete everything saved in this browser?")) clearBookmarks();
  });
  document.addEventListener("bookmarks-changed", render);
}

export function show() {
  render();
}
