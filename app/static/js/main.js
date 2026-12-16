// Starts the page: workspace menu, the passage drawer, and a tiny hash router.
//
// Hash routing: the part of the address after "#" picks the view, e.g. #/ask or
// #/overview/<doc_id>. Changing it never reloads the page, and the server only ever has
// to serve index.html. Each view is a <section data-view-panel="..."> in index.html.

import * as api from "./api.js";
import { listBookmarks } from "./bookmarks.js";
import { toast } from "./dom.js";
import { closePassage, setUpPassageDrawer } from "./passage.js";
import { loadSections } from "./state.js";
import * as ask from "./views/ask.js";
import * as compare from "./views/compare.js";
import * as library from "./views/library.js";
import * as overview from "./views/overview.js";
import * as reports from "./views/reports.js";
import * as saved from "./views/saved.js";

// Each view module gets show(param) each time it opens.
const VIEWS = { library, overview, ask, reports, compare, saved };

function route() {
  const [, name, param] = location.hash.split("/");
  if (!(name in VIEWS)) {
    location.replace("#/library");
    return;
  }
  closePassage();
  for (const panel of document.querySelectorAll("[data-view-panel]")) {
    panel.hidden = panel.dataset.viewPanel !== name;
  }
  for (const tab of document.querySelectorAll("#tabs [data-view]")) {
    const active = tab.dataset.view === name;
    tab.classList.toggle("tab-active", active);
    if (active) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
  VIEWS[name].show(param ? decodeURIComponent(param) : null);
}

function setUpWorkspaceMenu() {
  document.getElementById("workspace-id").textContent = api.workspaceId();
  document.getElementById("workspace-copy").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(api.workspaceId());
      toast("Workspace ID copied.");
    } catch {
      toast("Couldn't copy. Select the ID and copy it by hand.", true);
    }
  });
  document.getElementById("workspace-switch").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = document.getElementById("workspace-input");
    const problem = document.getElementById("workspace-error");
    if (!api.switchWorkspace(input.value)) {
      problem.textContent = "That doesn't look like a workspace ID. It has 36 characters, like the one above.";
      problem.hidden = false;
      return;
    }
    // Reload so every view starts fresh with the other workspace's documents.
    location.hash = "#/library";
    location.reload();
  });
  document.getElementById("workspace-new").addEventListener("click", async (event) => {
    const sure = confirm("Delete every document, Overview, report and comparison in this " +
      "workspace and start an empty one? This can't be undone. Saved items in this browser stay.");
    if (!sure) return;
    const problem = document.getElementById("workspace-new-error");
    event.target.disabled = true;
    try {
      await api.deleteWorkspace();
    } catch (error) {
      // Keep the old workspace if the server couldn't delete it, so nothing is left behind.
      problem.textContent = error.message;
      problem.hidden = false;
      event.target.disabled = false;
      return;
    }
    // A new ID as well, so anyone who was given the old ID can't see what comes next.
    for (const kind of ["chat", "report", "compare"]) {
      sessionStorage.removeItem(`sdi.${kind}.${api.workspaceId()}`);
    }
    api.startNewWorkspace();
    location.hash = "#/library";
    location.reload();
  });
}

function updateSavedCount() {
  const count = listBookmarks().length;
  const badge = document.getElementById("saved-count");
  badge.textContent = String(count);
  badge.hidden = count === 0;
}

setUpWorkspaceMenu();
setUpPassageDrawer();
for (const view of Object.values(VIEWS)) view.setUp();
document.addEventListener("bookmarks-changed", updateSavedCount);
updateSavedCount();
window.addEventListener("hashchange", route);
route();
loadSections();  // each view loads the documents itself when it opens
