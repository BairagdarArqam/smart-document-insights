// Small helpers for building the page. Text from documents and the LLM is always put on
// the page with textContent, never innerHTML, so a document can never run code here.

export function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

export function button(text, className, onClick) {
  const node = el("button", className, text);
  node.type = "button";
  if (onClick) node.addEventListener("click", onClick);
  return node;
}

export const LANGUAGE_NAMES = { en: "English", hi: "Hindi", mr: "Marathi" };

export function languageName(code) {
  return LANGUAGE_NAMES[code] || code;
}

// "p. 3" for one page, "pp. 3–4" for a range: the same rule as the server's page_label.
export function pageLabel(start, end) {
  return start === end ? `p. ${start}` : `pp. ${start}–${end}`;
}

export function formatDate(iso) {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleString(undefined, {
    day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
  });
}

// A spinner with a message, shown while a request runs.
export function loading(message) {
  const box = el("div", "flex items-center gap-2 text-sm text-slate-600");
  box.append(el("span", "spinner text-indigo-600"), el("span", "", message));
  return box;
}

// The server's message, as it sent it, plus a Retry button when retrying makes sense.
export function errorBox(message, onRetry) {
  const box = el("div", "error-box flex flex-wrap items-center gap-3");
  box.setAttribute("role", "alert");
  box.append(el("span", "", message));
  if (onRetry) box.append(button("Try again", "btn btn-small", onRetry));
  return box;
}

export function toast(message, isError = false) {
  const area = document.getElementById("toasts");
  const note = el("div", isError
    ? "rounded-md bg-red-700 px-4 py-2 text-sm text-white shadow-lg"
    : "rounded-md bg-slate-900 px-4 py-2 text-sm text-white shadow-lg", message);
  area.append(note);
  setTimeout(() => note.remove(), isError ? 6000 : 2500);
}

// Fill a <select> with [value, label] pairs, keeping the current choice if it still exists.
export function fillSelect(select, options) {
  const current = select.value;
  select.replaceChildren(...options.map(([value, label]) => {
    const option = el("option", "", label);
    option.value = value;
    return option;
  }));
  if (options.some(([value]) => value === current)) select.value = current;
}

// Risk levels come from the LLM as Low, Medium or High: a label, never a score.
const LEVEL_CLASSES = { High: "badge level-high", Medium: "badge level-medium", Low: "badge level-low" };

export function levelBadge(level) {
  return el("span", LEVEL_CLASSES[level] || "badge", level);
}

// Hand text to the user as a file download, built in the browser.
export function downloadText(text, filename) {
  const blob = new Blob([text], { type: "text/markdown" });
  const link = el("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
