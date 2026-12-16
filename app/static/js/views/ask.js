// Ask: a chat over all documents or the ones picked. Each answer cites its sources as
// [S1]-style chips that open the passage. "Not found" means the server found nothing
// close enough and did not ask the LLM; "Unverified" means no citation could be checked.
//
// Every question is sent on its own: the server keeps no chat memory. The chat log is kept
// in sessionStorage, so it survives a reload but not closing the tab.

import * as api from "../api.js";
import { addBookmark } from "../bookmarks.js";
import { button, el, errorBox, toast } from "../dom.js";
import { answerText, openPassage } from "../passage.js";
import { findDocument, readyDocuments, refreshDocuments, state } from "../state.js";

const MAX_STARTERS = 6;
let messages = [];
let waiting = false;

const chatKey = () => `sdi.chat.${api.workspaceId()}`;

function loadChat() {
  try {
    messages = JSON.parse(sessionStorage.getItem(chatKey()) || "[]");
  } catch {
    messages = [];
  }
}

function saveChat() {
  sessionStorage.setItem(chatKey(), JSON.stringify(messages));
}

// --- Which documents to search ---

function pickedIds() {
  const ready = new Set(readyDocuments().map((d) => d.id));
  return [...state.askDocIds].filter((id) => ready.has(id));
}

function scopeText() {
  const ids = pickedIds();
  const count = readyDocuments().length;
  if (!ids.length) return count === 1 ? "Searching your 1 document" : `Searching all ${count} documents`;
  const names = ids.map((id) => readyDocuments().find((d) => d.id === id).filename);
  return `Searching ${names.length === 1 ? "1 document" : `${names.length} documents`}: ${names.join(", ")}`;
}

function renderPicker() {
  const docs = readyDocuments();
  const all = document.getElementById("ask-all");
  all.checked = pickedIds().length === 0;
  const list = document.getElementById("ask-docs");
  if (!docs.length) {
    const note = el("p", "text-xs text-slate-500");
    const link = el("a", "btn-link text-xs", "Upload one in the Library");
    link.href = "#/library";
    note.append(el("span", "", "No documents yet. "), link);
    list.replaceChildren(note);
  } else {
    list.replaceChildren(...docs.map((d) => {
      const label = el("label", "flex items-start gap-2 text-sm text-slate-700");
      const box = el("input", "mt-0.5 size-4 shrink-0 accent-indigo-600");
      box.type = "checkbox";
      box.checked = state.askDocIds.has(d.id);
      box.addEventListener("change", () => {
        if (box.checked) state.askDocIds.add(d.id); else state.askDocIds.delete(d.id);
        renderPicker();
      });
      label.append(box, el("span", "break-all", d.filename));
      return label;
    }));
  }
  document.getElementById("ask-scope").textContent = docs.length ? scopeText() : "";
  renderStarters();
}

// Starter questions come from the sections of the documents being searched.
function renderStarters() {
  const ids = pickedIds();
  const docs = readyDocuments().filter((d) => !ids.length || ids.includes(d.id));
  const keys = [...new Set(docs.map((d) => d.section))];
  const questions = [];
  for (const key of keys.length ? keys : ["general"]) {
    const section = state.sections.find((s) => s.key === key);
    for (const q of section ? section.starter_questions : []) {
      if (!questions.includes(q)) questions.push(q);
    }
  }
  const box = document.getElementById("starter-questions");
  box.replaceChildren(...questions.slice(0, MAX_STARTERS).map((q) =>
    button(q, "btn-link text-left text-xs", () => {
      const input = document.getElementById("question");
      input.value = q;
      updateCount();
      input.focus();
    })));
}

// --- Drawing the chat ---

// The scope the server reports (searched_doc_ids), not the one we asked for: a picked
// document deleted meanwhile is left out by the server, and we say so.
function searchedText(searchedIds, pickedIds) {
  const names = searchedIds.map((id) => findDocument(id)?.filename || "a removed document");
  let text = names.length === 1 ? `Searched 1 document: ${names[0]}` : `Searched ${names.length} documents`;
  if (names.length > 1 && names.length <= 3) text += `: ${names.join(", ")}`;
  const gone = pickedIds.length ? pickedIds.length - searchedIds.length : 0;
  if (gone > 0) text += ` (${gone === 1 ? "1 picked document no longer exists" : `${gone} picked documents no longer exist`})`;
  return text;
}

function answerBubble(message) {
  const { answer, question } = message;
  const bubble = el("div", "max-w-[90%] space-y-2 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3");
  // Check not_found first: then the answer is only a short "not found" message.
  if (answer.not_found) {
    bubble.append(el("span", "badge", "Not found"), el("p", "text-slate-800", answer.answer),
      el("p", "text-xs text-slate-500", "The documents don't seem to cover this. Try other words, or pick other documents."));
    if (message.searched) bubble.append(el("p", "text-xs text-slate-500", message.searched));
    return bubble;
  }
  if (!answer.verified) {
    const badge = el("span", "badge badge-warn", "Unverified");
    badge.title = "No source in this answer could be checked. Read it with care.";
    bubble.append(badge);
  }
  bubble.append(answerText(answer));
  if (answer.citations.length) {
    const sources = el("ol", "space-y-0.5 border-t border-slate-200 pt-2 text-xs");
    for (const c of answer.citations) {
      const item = el("li");
      item.append(button(`[${c.label}] ${c.filename}, ${c.page_label}`, "btn-link text-xs",
        () => openPassage(c.chunk_id)));
      sources.append(item);
    }
    bubble.append(sources);
  }
  if (message.searched) bubble.append(el("p", "text-xs text-slate-500", message.searched));
  bubble.append(button("Save answer", "btn btn-small", () => {
    const first = answer.citations[0];
    const added = addBookmark({
      kind: "answer", doc_id: first ? first.doc_id : null, text: answer.answer, question,
      citations: answer.citations, filename: first ? first.filename : null,
    });
    toast(added ? "Answer saved." : "This answer is already saved.");
  }));
  return bubble;
}

function messageNode(message, index) {
  const row = el("div", message.role === "user" ? "flex justify-end" : "flex justify-start");
  if (message.role === "user") {
    const bubble = el("div", "max-w-[85%] rounded-lg bg-indigo-600 px-4 py-2 text-white");
    bubble.append(el("p", "whitespace-pre-wrap", message.text));
    row.append(bubble);
  } else if (message.role === "answer") {
    row.append(answerBubble(message));
  } else {
    // A failed request: show the server's message, and let the user send it again.
    const retry = index === messages.length - 1 && !waiting
      ? () => { messages.pop(); send(message.question, message.docIds, message.language); }
      : null;
    row.append(errorBox(message.text, retry));
  }
  return row;
}

function renderChat() {
  const chat = document.getElementById("chat");
  if (!messages.length && !waiting) {
    chat.replaceChildren(el("p", "py-12 text-center text-sm text-slate-500",
      "Ask a question about your documents. Every answer cites the document and page."));
    return;
  }
  chat.replaceChildren(...messages.map(messageNode));
  if (waiting) {
    const thinking = el("div", "flex items-center gap-2 text-sm text-slate-500");
    thinking.append(el("span", "spinner text-indigo-600"), el("span", "", "Searching the documents and writing an answer…"));
    chat.append(thinking);
  }
  chat.scrollTop = chat.scrollHeight;
}

// --- Sending ---

async function send(question, docIds, language) {
  waiting = true;
  document.getElementById("ask-send").disabled = true;
  renderChat();
  try {
    const answer = await api.ask(question, docIds, language);
    // Names are worked out now and stored, so the chat still reads right after a delete.
    const searched = searchedText(answer.searched_doc_ids || [], docIds);
    messages.push({ role: "answer", answer, question, searched });
  } catch (error) {
    messages.push({ role: "error", text: error.message, question, docIds, language });
  } finally {
    waiting = false;
    document.getElementById("ask-send").disabled = false;
    saveChat();
    renderChat();
  }
}

function submit() {
  const input = document.getElementById("question");
  const question = input.value.trim();
  if (!question || waiting) return;
  if (!readyDocuments().length) {
    toast("Upload a document in the Library first.", true);
    return;
  }
  const docIds = pickedIds();
  messages.push({ role: "user", text: question });
  input.value = "";
  updateCount();
  send(question, docIds, document.getElementById("answer-language").value);
}

function updateCount() {
  document.getElementById("question-count").textContent = String(document.getElementById("question").value.length);
}

export function setUp() {
  loadChat();
  document.getElementById("ask-form").addEventListener("submit", (event) => {
    event.preventDefault();
    submit();
  });
  const input = document.getElementById("question");
  input.addEventListener("input", updateCount);
  input.addEventListener("keydown", (event) => {
    // isComposing: don't send while a Hindi or Marathi keyboard is still composing a letter.
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      submit();
    }
  });
  document.getElementById("ask-all").addEventListener("change", (event) => {
    if (event.target.checked) state.askDocIds.clear();
    renderPicker();
  });
  document.getElementById("chat-clear").addEventListener("click", () => {
    messages = [];
    saveChat();
    renderChat();
  });
  document.addEventListener("documents-changed", renderPicker);
  renderChat();
}

export function show() {
  if (state.askDraft) {
    document.getElementById("question").value = state.askDraft;
    state.askDraft = "";
    updateCount();
  }
  renderPicker();
  renderChat();
  document.getElementById("question").focus();
  refreshDocuments();
}
