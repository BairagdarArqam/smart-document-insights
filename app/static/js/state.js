// What several views share: the workspace's documents, the list of sections, and which
// documents Ask should search. Views listen for "documents-changed" to redraw.

import * as api from "./api.js";

export const state = {
  documents: [],          // from GET /documents
  documentsError: null,   // the message if the last load failed
  sections: [],           // from GET /sections: key, name, starter_questions
  askDocIds: new Set(),   // empty = search every document
  askDraft: "",           // a question another view wants Ask to start with
  reportDocIds: new Set(),  // documents ticked in Reports
  compareIds: [],         // [A, B] picked in the Library for Compare
};

const POLL_MS = 3000;
let pollTimer = null;

export async function refreshDocuments() {
  try {
    state.documents = await api.listDocuments();
    state.documentsError = null;
  } catch (error) {
    state.documentsError = error.message;
  }
  // Forget picks for documents that are gone.
  const ids = new Set(state.documents.map((d) => d.id));
  for (const id of state.askDocIds) if (!ids.has(id)) state.askDocIds.delete(id);
  for (const id of state.reportDocIds) if (!ids.has(id)) state.reportDocIds.delete(id);
  document.dispatchEvent(new CustomEvent("documents-changed"));

  // Upload runs synchronously today, so "processing" is rare; if a document ever is,
  // check again in a few seconds until it is ready or failed.
  clearTimeout(pollTimer);
  if (state.documents.some((d) => d.status === "processing")) {
    pollTimer = setTimeout(refreshDocuments, POLL_MS);
  }
}

export async function loadSections() {
  try {
    state.sections = await api.listSections();
  } catch {
    state.sections = [];  // the page still works; names fall back to the key
  }
  document.dispatchEvent(new CustomEvent("documents-changed"));
}

export function sectionName(key) {
  const section = state.sections.find((s) => s.key === key);
  return section ? section.name : key.charAt(0).toUpperCase() + key.slice(1);
}

export function sectionOptions() {
  const keys = state.sections.length
    ? state.sections.map((s) => s.key)
    : ["legal", "research", "financial", "business", "general"];
  return keys.map((key) => [key, sectionName(key)]);
}

export function findDocument(docId) {
  return state.documents.find((d) => d.id === docId);
}

export function readyDocuments() {
  return state.documents.filter((d) => d.status === "ready");
}
