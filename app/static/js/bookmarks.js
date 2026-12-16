// Saved items live only in this browser (localStorage), as docs/PLAN.md says: no login.
// Each one keeps its own text, file name and page, so it still reads fine after the
// session's documents are gone from the server.
//
// Shape: { id, kind: "answer" | "passage" | "overview", doc_id, chunk_id?, text,
//          saved_at, filename?, page_label?, question?, citations? }

import { newId } from "./api.js";

const KEY = "sdi.saved";

export function listBookmarks() {
  try {
    const items = JSON.parse(localStorage.getItem(KEY) || "[]");
    return Array.isArray(items) ? items : [];
  } catch {
    return [];  // a damaged entry should not break the page
  }
}

function store(items) {
  localStorage.setItem(KEY, JSON.stringify(items));
  document.dispatchEvent(new CustomEvent("bookmarks-changed"));
}

export function isSaved(kind, text, chunkId = null) {
  return listBookmarks().some((b) => b.kind === kind && b.text === text
    && (b.chunk_id || null) === chunkId);
}

// Returns false when the same thing is already saved, so it is never saved twice.
export function addBookmark(item) {
  if (isSaved(item.kind, item.text, item.chunk_id || null)) return false;
  const items = listBookmarks();
  items.unshift({ ...item, id: newId(), saved_at: new Date().toISOString() });
  store(items);
  return true;
}

export function removeBookmark(id) {
  store(listBookmarks().filter((b) => b.id !== id));
}

export function clearBookmarks() {
  store([]);
}

const KIND_TITLES = { answer: "Answer", passage: "Passage", overview: "Overview note" };

export function bookmarksToMarkdown(items) {
  const lines = ["# Saved from Smart Document Insights", ""];
  for (const b of items) {
    const where = [b.filename, b.page_label].filter(Boolean).join(", ");
    lines.push(`## ${KIND_TITLES[b.kind] || b.kind}${where ? `: ${where}` : ""}`, "");
    if (b.question) lines.push(`**Question:** ${b.question}`, "");
    lines.push(b.kind === "passage" ? b.text.split("\n").map((l) => `> ${l}`).join("\n") : b.text, "");
    for (const c of b.citations || []) lines.push(`- [${c.label}] ${c.filename}, ${c.page_label}`);
    if (b.citations && b.citations.length) lines.push("");
    lines.push(`_Saved ${new Date(b.saved_at).toLocaleString()}_`, "");
  }
  return lines.join("\n");
}
