// Every call the page makes to the server lives in this file, so one place shows the whole
// API the page depends on (a test checks each path exists on the server).

const WORKSPACE_KEY = "workspaceId";
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// --- Workspace: a random ID kept in this browser and sent with every request. ---

export function newId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  // randomUUID only exists on https or localhost; build a version-4 UUID by hand elsewhere.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export function workspaceId() {
  let id = localStorage.getItem(WORKSPACE_KEY);
  if (!id || !UUID_PATTERN.test(id)) {
    id = newId();
    localStorage.setItem(WORKSPACE_KEY, id);
  }
  return id;
}

// Returns false for text that is not a workspace ID, so the page can say so.
export function switchWorkspace(id) {
  const clean = id.trim().toLowerCase();
  if (!UUID_PATTERN.test(clean)) return false;
  localStorage.setItem(WORKSPACE_KEY, clean);
  return true;
}

export function startNewWorkspace() {
  localStorage.setItem(WORKSPACE_KEY, newId());
}

// --- The request helper ---

// On an error the server sends a short plain-text message meant for the user. We throw
// it as it is, with the status code, so the view can show it (and react to a 404).
// With { raw: true } the response itself comes back, for a file download.
async function request(path, options = {}) {
  const { raw, ...fetchOptions } = options;
  const headers = { "X-Workspace-Id": workspaceId(), ...(fetchOptions.headers || {}) };
  let response;
  try {
    response = await fetch(path, { ...fetchOptions, headers });
  } catch {
    const error = new Error("We can't reach the server. Check your connection and try again.");
    error.status = 0;
    throw error;
  }
  if (!response.ok) {
    const error = new Error((await response.text()) || "Something went wrong. Please try again.");
    error.status = response.status;
    throw error;
  }
  if (raw) return response;
  return response.status === 204 ? null : response.json();
}

function jsonBody(method, body) {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

// --- The endpoints (see docs/API.md) ---

// filters: section, language, q (text search in names and document text), sort
// (uploaded, opened, pages, name). Empty values are left out.
export function listDocuments(filters = {}) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) if (value) query.set(key, value);
  return request(`/documents?${query}`);
}

export function uploadDocuments(files) {
  const form = new FormData();
  for (const file of files) form.append("files", file);
  return request("/documents", { method: "POST", body: form });
}

export function changeSection(docId, section) {
  return request(`/documents/${encodeURIComponent(docId)}`, jsonBody("PATCH", { section }));
}

export function deleteDocument(docId) {
  return request(`/documents/${encodeURIComponent(docId)}`, { method: "DELETE" });
}

// cachedOnly: return the Overview only if it is already built (null if not), so the page
// can ask before spending Groq quota on building one.
export function getOverview(docId, language, cachedOnly = false) {
  const query = new URLSearchParams({ language });
  if (cachedOnly) query.set("cached_only", "true");
  return request(`/documents/${encodeURIComponent(docId)}/overview?${query}`);
}

export function getPassage(chunkId) {
  return request(`/chunks/${encodeURIComponent(chunkId)}`);
}

export function ask(question, docIds, answerLanguage) {
  return request("/ask", jsonBody("POST", {
    question,
    doc_ids: docIds.length ? docIds : null,
    answer_language: answerLanguage,
  }));
}

// Deletes every document, Overview, report and comparison of this workspace on the server.
export function deleteWorkspace() {
  return request("/workspace", { method: "DELETE" });
}

export function listSections() {
  return request("/sections");
}

// "?cached_only=true" makes a peek: the cached result, or null (204) when there is none
// yet. A peek never calls the AI, so the page can show an old result for free.
function peekQuery(cachedOnly) {
  return cachedOnly ? new URLSearchParams({ cached_only: "true" }) : "";
}

// A new report costs one AI request; the same documents + template + language again
// come back from the server's cache for free.
export function createReport(docIds, template, language, cachedOnly = false) {
  return request(`/reports?${peekQuery(cachedOnly)}`, jsonBody("POST", { doc_ids: docIds, template, language }));
}

// The report's Markdown file as the server builds it: { text, filename }.
export async function downloadReport(reportId) {
  const response = await request(`/reports/${encodeURIComponent(reportId)}/markdown`, { raw: true });
  const named = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") || "");
  return { text: await response.text(), filename: named ? named[1] : "report.md" };
}

// Order matters: A first (e.g. the old version), B second.
export function compare(docIdA, docIdB, language, cachedOnly = false) {
  return request(`/compare?${peekQuery(cachedOnly)}`, jsonBody("POST", { doc_ids: [docIdA, docIdB], language }));
}
