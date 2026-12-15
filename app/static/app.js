// Plain JavaScript for the page: upload, list, delete, Overview, ask, citation click-through.
// Everything from the server is put on the page with textContent, never innerHTML, so
// text from a document or the LLM can never run as code.

// --- Workspace: a random ID kept in this browser, sent with every request. ---
function workspaceId() {
  let id = localStorage.getItem("workspaceId");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("workspaceId", id);
  }
  return id;
}

// Calls our API. On an error the server sends a short plain-text message; we throw it
// so the caller can show it as it is.
async function api(path, options = {}) {
  const headers = { "X-Workspace-Id": workspaceId(), ...(options.headers || {}) };
  const response = await fetch(path, { ...options, headers });
  if (!response.ok) {
    throw new Error((await response.text()) || "Something went wrong. Please try again.");
  }
  return response.status === 204 ? null : response.json();
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

const LANGUAGES = { en: "English", hi: "Hindi", mr: "Marathi" };

// --- Documents ---
async function loadDocuments() {
  const list = document.getElementById("doc-list");
  const documents = await api("/documents");
  list.replaceChildren();
  if (documents.length === 0) {
    list.append(el("li", "muted", "No documents yet."));
    return;
  }
  for (const doc of documents) {
    const item = el("li");
    const label = el("label");
    const box = el("input");
    box.type = "checkbox";
    box.value = doc.id;
    box.className = "doc-pick";
    label.append(box, el("span", "doc-name", doc.filename));
    const details = `${doc.pages} pages · ${LANGUAGES[doc.language] || doc.language} · ${doc.chunk_count} chunks`;
    const remove = el("button", "link", "Delete");
    remove.type = "button";
    remove.onclick = async () => {
      if (!confirm(`Delete ${doc.filename}?`)) return;
      try {
        await api(`/documents/${doc.id}`, { method: "DELETE" });
      } catch (error) {
        alert(error.message);
      }
      loadDocuments();
    };
    const open = el("button", "link", "Overview");
    open.type = "button";
    open.onclick = () => openOverview(doc);
    item.append(label, el("span", "muted small", `${details} · ${doc.section}`), open, remove);
    list.append(item);
  }
}

document.getElementById("upload-form").onsubmit = async (event) => {
  event.preventDefault();
  const input = document.getElementById("file-input");
  const status = document.getElementById("upload-status");
  if (input.files.length === 0) return;
  const form = new FormData();
  for (const file of input.files) form.append("files", file);
  status.replaceChildren(el("p", "muted", "Reading and indexing… large files take a minute."));
  try {
    const result = await api("/documents", { method: "POST", body: form });
    status.replaceChildren();
    for (const doc of result.documents) {
      status.append(el("p", "ok", `✓ ${doc.filename} is ready.`));
    }
    for (const error of result.errors) {
      status.append(el("p", "error", `✗ ${error.filename}: ${error.message}`));
    }
    input.value = "";
  } catch (error) {
    status.replaceChildren(el("p", "error", error.message));
  }
  loadDocuments();
};

// --- Ask ---
document.getElementById("ask-form").onsubmit = async (event) => {
  event.preventDefault();
  const question = document.getElementById("question").value;
  const answerLanguage = document.getElementById("answer-language").value;
  const box = document.getElementById("answer");
  const picked = [...document.querySelectorAll(".doc-pick:checked")].map((b) => b.value);
  box.hidden = false;
  box.replaceChildren(el("p", "muted", "Thinking…"));
  document.getElementById("passage").hidden = true;
  try {
    const answer = await api("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      // Citations still open the original passage, whatever language the answer is in.
      body: JSON.stringify({
        question,
        doc_ids: picked.length ? picked : null,
        answer_language: answerLanguage,
      }),
    });
    showAnswer(answer);
  } catch (error) {
    box.replaceChildren(el("p", "error", error.message));
  }
};

function showAnswer(answer) {
  const box = document.getElementById("answer");
  box.replaceChildren();
  if (answer.not_found) {
    box.append(el("span", "badge", "Not found"), el("p", "", answer.answer));
    return;
  }
  if (!answer.verified) {
    box.append(el("span", "badge warn", "Unverified: no source could be checked"));
  }
  const byLabel = Object.fromEntries(answer.citations.map((c) => [c.label, c]));
  // Turn each [S1] marker into a button that opens the cited passage.
  const text = el("p", "answer-text");
  for (const part of answer.answer.split(/(\[S\d+\])/)) {
    const citation = byLabel[part.slice(1, -1)];
    if (citation) {
      const button = el("button", "cite", part);
      button.type = "button";
      button.title = `${citation.filename}, ${citation.page_label}`;
      button.onclick = () => showPassage(citation);
      text.append(button);
    } else {
      text.append(document.createTextNode(part));
    }
  }
  box.append(text);
  if (answer.citations.length) {
    const sources = el("ol", "sources");
    for (const c of answer.citations) {
      const item = el("li");
      const button = el("button", "link", `[${c.label}] ${c.filename}, ${c.page_label}`);
      button.type = "button";
      button.onclick = () => showPassage(c);
      item.append(button);
      sources.append(item);
    }
    box.append(el("h3", "", "Sources"), sources);
  }
}

async function showPassage(citation) {
  const panel = document.getElementById("passage");
  panel.hidden = false;
  panel.replaceChildren(el("p", "muted", "Loading passage…"));
  try {
    const p = await api(`/chunks/${encodeURIComponent(citation.chunk_id)}`);
    panel.replaceChildren(el("h3", "", `${p.filename}, ${p.page_label}`));
    if (p.previous_text) panel.append(el("p", "context", p.previous_text));
    panel.append(el("p", "cited", p.text));
    if (p.next_text) panel.append(el("p", "context", p.next_text));
    panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (error) {
    panel.replaceChildren(el("p", "error", error.message));
  }
}

// --- Overview ---
let sections = [];        // from GET /sections: key, name, starter_questions
let overviewDoc = null;   // the document whose Overview is open

async function loadSections() {
  sections = await api("/sections");
  const select = document.getElementById("overview-section");
  select.replaceChildren(...sections.map((s) => {
    const option = el("option", "", s.name);
    option.value = s.key;
    return option;
  }));
}

function openOverview(doc) {
  overviewDoc = doc;
  document.getElementById("overview-panel").hidden = false;
  document.getElementById("overview-title").textContent = `Overview: ${doc.filename}`;
  loadOverview();
}

async function loadOverview() {
  const box = document.getElementById("overview");
  const language = document.getElementById("overview-language").value;
  box.replaceChildren(el("p", "muted", "Reading the document… the first time takes up to a minute."));
  document.getElementById("overview-panel").scrollIntoView({ behavior: "smooth", block: "start" });
  try {
    const params = new URLSearchParams({ language });
    showOverview(await api(`/documents/${overviewDoc.id}/overview?${params}`));
  } catch (error) {
    box.replaceChildren(el("p", "error", error.message));
  }
}

// A fact or quote the user can hover (shows the quote) and click (opens the passage).
function evidenceChip(text, evidence, className = "chip") {
  const chip = el("button", className, text);
  chip.type = "button";
  if (evidence.length) {
    chip.title = `“${evidence[0].quote}”`;
    chip.onclick = () => showPassage({ chunk_id: evidence[0].chunk_id });
  }
  return chip;
}

function showOverview(o) {
  const box = document.getElementById("overview");
  document.getElementById("overview-section").value = o.section;
  box.replaceChildren(el("p", "muted small", o.coverage.label));

  const cards = el("div", "cards");
  const takeaway = el("div", "card");
  takeaway.append(el("h3", "", "Key takeaway"), el("p", "", o.key_takeaway));
  const sources = el("div", "chips");
  o.key_takeaway_evidence.forEach((e, i) => sources.append(evidenceChip(`Source ${i + 1}`, [e])));
  takeaway.append(sources);
  const risk = el("div", "card risk");
  risk.append(el("h3", "", "Biggest risk"));
  if (o.biggest_risk) {
    const w = o.biggest_risk;
    const title = el("p");
    title.append(el("span", `level ${w.level}`, w.level), el("strong", "", w.title));
    risk.append(title, el("p", "", w.explanation));
    for (const e of w.evidence) risk.append(evidenceChip(`“${e.quote}”`, [e], "link quote"));
  } else {
    risk.append(el("p", "muted", "No risks found in the parts read."));
  }
  cards.append(takeaway, risk);
  box.append(cards);

  if (o.facts.length) {
    const chips = el("div", "chips");
    for (const f of o.facts) chips.append(evidenceChip(`${f.kind.replace("_", " ")}: ${f.value}`, f.evidence));
    box.append(el("h3", "", "Key facts (hover to see the quote, click to open it)"), chips);
  }

  const ranked = el("ol", "ranked");
  for (const s of o.sections) {
    const item = el("li");
    const pages = s.page_start === s.page_end ? `p. ${s.page_start}` : `pp. ${s.page_start}–${s.page_end}`;
    item.append(el("strong", "", s.title), el("span", "muted small", ` ${pages} · score ${s.score.toFixed(2)}`));
    const signals = Object.entries(s.signals).map(([k, v]) => `${k} ${v.toFixed(2)}`).join(" · ");
    item.append(el("div", "signals", signals));
    if (s.summary) item.append(el("div", "", s.summary));
    ranked.append(item);
  }
  box.append(el("h3", "", "Sections, most important first (score from C, D, K, Q, computed in code)"), ranked);

  if (o.warnings.length > 1) {
    const list = el("ul");
    for (const w of o.warnings) {
      const item = el("li");
      item.append(el("span", `level ${w.level}`, w.level), el("strong", "", w.title), document.createTextNode(` ${w.explanation} `));
      item.append(evidenceChip("quote", w.evidence, "link"));
      list.append(item);
    }
    box.append(el("h3", "", "All warnings"), list);
  }

  const laws = (o.extras && o.extras.related_laws) || [];
  if (laws.length) {
    const list = el("ul");
    for (const law of laws) {
      const item = el("li");
      const link = el("a", "", law.name);
      link.href = law.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      item.append(link, document.createTextNode(" "), evidenceChip("why?", law.evidence, "link"));
      list.append(item);
    }
    box.append(el("h3", "", "Related Acts (official India Code links)"), list);
  }
  showStarterQuestions(o.section);
}

function showStarterQuestions(sectionKey) {
  const box = document.getElementById("starter-questions");
  const section = sections.find((s) => s.key === sectionKey);
  box.replaceChildren();
  for (const question of section ? section.starter_questions : []) {
    const button = el("button", "", question);
    button.type = "button";
    button.onclick = () => { document.getElementById("question").value = question; };
    box.append(button);
  }
}

document.getElementById("overview-language").onchange = () => overviewDoc && loadOverview();
document.getElementById("overview-section").onchange = async (event) => {
  if (!overviewDoc) return;
  try {
    await api(`/documents/${overviewDoc.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ section: event.target.value }),
    });
    loadDocuments();
    loadOverview();
  } catch (error) {
    alert(error.message);
  }
};

loadSections().catch(() => {});
document.getElementById("workspace-id").textContent = workspaceId();
loadDocuments().catch((error) => {
  document.getElementById("doc-list").replaceChildren(el("li", "error", error.message));
});
