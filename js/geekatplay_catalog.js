/*
 * Geekatplay Studio · Master Workflow Browser (v2)
 * Vladimir Chopine | https://www.geekatplay.com
 *
 * Adds a "Geekatplay Templates" launcher to ComfyUI's action bar, top menu, canvas and node
 * context menus, and GeekatplayCatalogLauncher nodes. Fetches catalog/catalog.json from
 * /geekatplay/video_catalog and loads the selected workflow with app.loadGraphData().
 */

import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const EXTENSION_NAME = "Geekatplay.VideoSuite.MasterCatalog";
const MODAL_ID = "geekatplay-master-catalog-modal";
const STYLE_ID = "geekatplay-master-catalog-styles";
const LAUNCHER_NODE_TYPE = "GeekatplayCatalogLauncher";

function injectStyles() {
  if (document.getElementById(STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = `
    #${MODAL_ID} {
      position: fixed;
      inset: 0;
      z-index: 100050;
      background: rgba(6, 10, 15, 0.78);
      backdrop-filter: blur(6px);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 24px;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: #e6edf3;
      box-sizing: border-box;
    }
    #${MODAL_ID} * { box-sizing: border-box; }
    .gap-cat-shell {
      width: min(1240px, 96vw);
      max-height: 90vh;
      background: #0f141b;
      border: 1px solid #263445;
      border-radius: 14px;
      box-shadow: 0 24px 64px rgba(0, 0, 0, 0.65);
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }
    .gap-cat-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 16px 20px;
      background: linear-gradient(135deg, #132c38 0%, #101924 65%, #1d1a14 100%);
      border-bottom: 1px solid #223242;
      flex-wrap: wrap;
    }
    .gap-cat-brand {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .gap-cat-title {
      font-size: 16px;
      font-weight: 700;
      letter-spacing: 0.4px;
      color: #f4f7fb;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .gap-cat-accent {
      color: #dbb778;
      font-weight: 800;
      letter-spacing: 1.2px;
      font-size: 11px;
      text-transform: uppercase;
    }
    .gap-cat-controls {
      display: flex;
      align-items: center;
      gap: 10px;
      flex: 1;
      justify-content: flex-end;
      min-width: 240px;
    }
    .gap-cat-search {
      width: min(320px, 100%);
      padding: 8px 12px;
      border-radius: 8px;
      border: 1px solid #2b3c4f;
      background: #0b1016;
      color: #e6edf3;
      font-size: 13px;
      outline: none;
    }
    .gap-cat-search:focus {
      border-color: #dbb778;
    }
    .gap-cat-close {
      background: #1b2430;
      color: #cfd8e3;
      border: 1px solid #2d3b4d;
      border-radius: 8px;
      width: 34px;
      height: 34px;
      cursor: pointer;
      font-size: 18px;
      line-height: 1;
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }
    .gap-cat-close:hover {
      background: #2b3748;
      color: #ffffff;
    }
    .gap-cat-toolbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 12px 20px;
      background: #111821;
      border-bottom: 1px solid #1e2a38;
      flex-wrap: wrap;
    }
    .gap-cat-pills {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .gap-cat-pill {
      padding: 6px 13px;
      border-radius: 999px;
      border: 1px solid #29384a;
      background: #161f2b;
      color: #b7c4d4;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.14s ease;
    }
    .gap-cat-pill:hover {
      border-color: #4d6b8a;
      color: #ffffff;
    }
    .gap-cat-pill.active {
      background: #dbb778;
      border-color: #dbb778;
      color: #17130b;
    }
    .gap-cat-count {
      font-size: 12px;
      color: #8b9bb0;
      white-space: nowrap;
    }
    .gap-cat-grid-wrap {
      padding: 18px 20px 22px;
      overflow-y: auto;
      flex: 1;
    }
    .gap-cat-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
      gap: 16px;
    }
    .gap-cat-card {
      background: #141c26;
      border: 1px solid #243345;
      border-radius: 12px;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      transition: transform 0.14s ease, border-color 0.14s ease, box-shadow 0.14s ease;
    }
    .gap-cat-card:hover {
      transform: translateY(-2px);
      border-color: #4b7a94;
      box-shadow: 0 10px 26px rgba(0, 0, 0, 0.35);
    }
    .gap-cat-thumb {
      position: relative;
      width: 100%;
      aspect-ratio: 16 / 9;
      background: linear-gradient(135deg, #163742, #1f2e47);
      overflow: hidden;
      border-bottom: 1px solid #1f2d3d;
    }
    .gap-cat-thumb img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }
    .gap-cat-badges {
      position: absolute;
      top: 8px;
      left: 8px;
      right: 8px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 6px;
      pointer-events: none;
    }
    .gap-badge {
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.3px;
      backdrop-filter: blur(4px);
    }
    .gap-badge-vram-0 { background: rgba(24, 77, 61, 0.92); color: #b7f5de; border: 1px solid #2d8a6d; }
    .gap-badge-vram-8 { background: rgba(34, 92, 54, 0.92); color: #c4f7cf; border: 1px solid #41a862; }
    .gap-badge-vram-12 { background: rgba(31, 74, 102, 0.92); color: #bfe4ff; border: 1px solid #3c8dbc; }
    .gap-badge-vram-24 { background: rgba(94, 67, 30, 0.92); color: #ffe2b3; border: 1px solid #c99242; }
    .gap-badge-cat {
      background: rgba(12, 18, 26, 0.86);
      color: #d7e2ee;
      border: 1px solid rgba(255, 255, 255, 0.14);
    }
    .gap-cat-body {
      padding: 12px 14px 14px;
      display: flex;
      flex-direction: column;
      gap: 8px;
      flex: 1;
    }
    .gap-cat-card-title {
      font-size: 14px;
      font-weight: 700;
      color: #f3f7fc;
      line-height: 1.3;
    }
    .gap-cat-desc {
      font-size: 12px;
      color: #a9b8ca;
      line-height: 1.45;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
      min-height: 34px;
    }
    .gap-cat-meta {
      font-size: 11px;
      color: #7d90a6;
      line-height: 1.35;
    }
    .gap-cat-actions {
      margin-top: auto;
      padding-top: 6px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .gap-cat-tier {
      font-size: 11px;
      color: #dbb778;
      font-weight: 600;
    }
    .gap-cat-open-btn {
      padding: 7px 13px;
      border-radius: 7px;
      border: 0;
      background: #1d6b57;
      color: #f3fffb;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
      transition: background 0.14s ease;
    }
    .gap-cat-open-btn:hover {
      background: #25876e;
    }
    .gap-cat-open-btn:disabled {
      opacity: 0.45;
      cursor: not-allowed;
    }
    .gap-cat-footer {
      padding: 10px 20px;
      background: #0c1117;
      border-top: 1px solid #1e2a38;
      font-size: 11px;
      color: #8294a8;
      display: flex;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .gap-cat-empty {
      text-align: center;
      padding: 48px 16px;
      color: #8b9bb0;
      font-size: 14px;
    }
  `;
  document.head.appendChild(style);
}

async function fetchCatalog() {
  const resp = await api.fetchApi("/geekatplay/video_catalog", { cache: "no-store" });
  if (!resp.ok) {
    throw new Error(`Catalog request failed (${resp.status})`);
  }
  return resp.json();
}

function vramBadgeClass(vramMin) {
  const text = String(vramMin || "").toUpperCase();
  if (text.startsWith("0GB")) return "gap-badge-vram-0";
  if (text.startsWith("8GB")) return "gap-badge-vram-8";
  if (text.startsWith("12GB") || text.startsWith("16GB")) return "gap-badge-vram-12";
  return "gap-badge-vram-24";
}

function matchesFilter(entry, activeFilter, query) {
  if (!(entry.filters || []).includes(activeFilter)) return false;
  if (!query) return true;
  const haystack = [
    entry.title,
    entry.description,
    entry.category,
    entry.vram_min,
    entry.best_for,
    entry.filename,
    ...(Array.isArray(entry.models_required) ? entry.models_required : []),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return haystack.includes(query);
}

function toastError(summary, detail) {
  app.extensionManager.toast.add({ severity: "error", summary, detail, life: 6000 });
}

async function loadWorkflowIntoCanvas(entry, buttonEl, closeModal) {
  const title = entry.title || entry.filename;
  buttonEl.disabled = true;
  buttonEl.textContent = "Opening…";
  try {
    const resp = await api.fetchApi(`/geekatplay/video_catalog/workflow/${encodeURIComponent(entry.id)}`, {
      cache: "no-store",
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.error || `HTTP ${resp.status}`);
    }
    const graphData = await resp.json();
    const name = String(entry.filename || entry.id).replace(/\.json$/i, "");
    closeModal();
    await app.loadGraphData(graphData, true, true, name, { openSource: "template" });
  } catch (error) {
    console.error("[Geekatplay Catalog] Failed to load workflow:", error);
    toastError(`Could not open "${title}"`, error.message);
    buttonEl.textContent = "Open Workflow";
    buttonEl.disabled = false;
  }
}

let closeOpenModal = null;

async function openGeekatplayCatalogModal(initialFilter = "All") {
  closeOpenModal?.();
  injectStyles();

  let activeFilter = initialFilter;
  let searchQuery = "";
  let catalogData = null;

  const overlay = document.createElement("div");
  overlay.id = MODAL_ID;

  const shell = document.createElement("div");
  shell.className = "gap-cat-shell";
  overlay.appendChild(shell);

  const header = document.createElement("div");
  header.className = "gap-cat-header";
  header.innerHTML = `
    <div class="gap-cat-brand">
      <span class="gap-cat-accent">Geekatplay Studio · Video Editor Suite v2</span>
      <span class="gap-cat-title">🎬 Master Workflow Catalog</span>
    </div>
  `;

  const controls = document.createElement("div");
  controls.className = "gap-cat-controls";
  const searchInput = document.createElement("input");
  searchInput.className = "gap-cat-search";
  searchInput.type = "search";
  searchInput.placeholder = "Search workflows, MiniMax H3, 8GB, LTX-2.5, models…";
  const closeBtn = document.createElement("button");
  closeBtn.className = "gap-cat-close";
  closeBtn.title = "Close (Esc)";
  closeBtn.textContent = "×";
  controls.append(searchInput, closeBtn);
  header.appendChild(controls);

  const toolbar = document.createElement("div");
  toolbar.className = "gap-cat-toolbar";
  const pillsWrap = document.createElement("div");
  pillsWrap.className = "gap-cat-pills";
  const countEl = document.createElement("div");
  countEl.className = "gap-cat-count";
  toolbar.append(pillsWrap, countEl);

  const gridWrap = document.createElement("div");
  gridWrap.className = "gap-cat-grid-wrap";
  const grid = document.createElement("div");
  grid.className = "gap-cat-grid";
  gridWrap.append(grid);

  const footer = document.createElement("div");
  footer.className = "gap-cat-footer";
  const licenseNote = document.createElement("span");
  const refreshLink = document.createElement("button");
  refreshLink.className = "gap-cat-pill";
  refreshLink.textContent = "↻ Refresh Catalog";
  footer.append(licenseNote, refreshLink);

  shell.append(header, toolbar, gridWrap, footer);
  document.body.appendChild(overlay);

  const keyHandler = (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopImmediatePropagation();
      closeModal();
      return;
    }
    // Keep ComfyUI shortcuts from firing while typing in the modal
    event.stopPropagation();
  };

  function closeModal() {
    window.removeEventListener("keydown", keyHandler, true);
    overlay.remove();
    if (closeOpenModal === closeModal) closeOpenModal = null;
  }
  closeOpenModal = closeModal;

  window.addEventListener("keydown", keyHandler, true);
  closeBtn.addEventListener("click", closeModal);
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay) closeModal();
  });

  function showMessage(text) {
    const msg = document.createElement("div");
    msg.className = "gap-cat-empty";
    msg.textContent = text;
    grid.replaceChildren(msg);
  }

  function renderPills() {
    pillsWrap.replaceChildren(
      ...catalogData.categories.map((label) => {
        const pill = document.createElement("button");
        pill.className = `gap-cat-pill${activeFilter === label ? " active" : ""}`;
        pill.textContent = label;
        pill.addEventListener("click", () => {
          activeFilter = label;
          renderPills();
          renderCards();
        });
        return pill;
      })
    );
  }

  function renderCards() {
    const workflows = catalogData.workflows;
    const filtered = workflows.filter((entry) => matchesFilter(entry, activeFilter, searchQuery));
    countEl.textContent = `Showing ${filtered.length} of ${workflows.length} workflows`;

    if (!filtered.length) {
      showMessage("No workflows match this filter. Try switching to 'All' or clearing your search.");
      return;
    }

    grid.replaceChildren(
      ...filtered.map((entry) => {
        const card = document.createElement("div");
        card.className = "gap-cat-card";

        const thumb = document.createElement("div");
        thumb.className = "gap-cat-thumb";
        if (entry.preview_url) {
          const img = document.createElement("img");
          img.src = api.apiURL(entry.preview_url);
          img.alt = entry.title || entry.id;
          img.loading = "lazy";
          img.onerror = () => img.remove();
          thumb.appendChild(img);
        }

        const badges = document.createElement("div");
        badges.className = "gap-cat-badges";
        const vramBadge = document.createElement("span");
        vramBadge.className = `gap-badge ${vramBadgeClass(entry.vram_min)}`;
        vramBadge.textContent = entry.vram_min || "VRAM N/A";
        const catBadge = document.createElement("span");
        catBadge.className = "gap-badge gap-badge-cat";
        catBadge.textContent = entry.category || "VideoSuite";
        badges.append(vramBadge, catBadge);
        thumb.appendChild(badges);

        const body = document.createElement("div");
        body.className = "gap-cat-body";

        const title = document.createElement("div");
        title.className = "gap-cat-card-title";
        title.textContent = entry.title || entry.filename;

        const desc = document.createElement("div");
        desc.className = "gap-cat-desc";
        desc.textContent = entry.description || "";
        desc.title = entry.description || "";

        const meta = document.createElement("div");
        meta.className = "gap-cat-meta";
        const modelsCount = Array.isArray(entry.models_required) ? entry.models_required.length : 0;
        const modelsLabel = modelsCount ? `${modelsCount} model file${modelsCount > 1 ? "s" : ""}` : "No AI models needed";
        meta.textContent = entry.best_for ? `Best for: ${entry.best_for} · ${modelsLabel}` : modelsLabel;

        const actions = document.createElement("div");
        actions.className = "gap-cat-actions";
        const tier = document.createElement("span");
        tier.className = "gap-cat-tier";
        tier.textContent = entry.speed_tier || "";

        const openBtn = document.createElement("button");
        openBtn.className = "gap-cat-open-btn";
        openBtn.textContent = entry.available ? "Open Workflow" : "Missing File";
        openBtn.disabled = !entry.available;
        openBtn.addEventListener("click", () => loadWorkflowIntoCanvas(entry, openBtn, closeModal));

        actions.append(tier, openBtn);
        body.append(title, desc, meta, actions);
        card.append(thumb, body);
        return card;
      })
    );
  }

  searchInput.addEventListener("input", () => {
    searchQuery = searchInput.value.trim().toLowerCase();
    if (catalogData) renderCards();
  });

  async function loadAndRender() {
    showMessage("Loading Geekatplay Workflow Catalog…");
    try {
      catalogData = await fetchCatalog();
    } catch (error) {
      showMessage(`Failed to load catalog: ${error.message}`);
      return;
    }
    if (!catalogData.categories.includes(activeFilter)) activeFilter = "All";
    licenseNote.textContent = catalogData.license_notice || "";
    renderPills();
    renderCards();
  }

  refreshLink.addEventListener("click", loadAndRender);
  searchInput.focus();
  await loadAndRender();
}

const OPEN_COMMAND = "Geekatplay.VideoSuite.OpenTemplates";
const suiteNodeTypes = new Set();

app.registerExtension({
  name: EXTENSION_NAME,

  commands: [
    {
      id: OPEN_COMMAND,
      label: "Geekatplay Templates",
      icon: "icon-[lucide--clapperboard]",
      function: () => openGeekatplayCatalogModal("All"),
    },
  ],

  menuCommands: [{ path: ["Geekatplay"], commands: [OPEN_COMMAND] }],

  actionBarButtons: [
    {
      icon: "icon-[lucide--clapperboard] size-4",
      label: "Templates",
      tooltip: "Open the Geekatplay Video Editor Suite workflow catalog",
      onClick: () => openGeekatplayCatalogModal("All"),
    },
  ],

  getCanvasMenuItems() {
    return [null, { content: "🎬 Geekatplay Templates…", callback: () => openGeekatplayCatalogModal("All") }];
  },

  getNodeMenuItems(node) {
    if (!suiteNodeTypes.has(node.type)) return [];
    return [{ content: "🎬 Open Geekatplay Templates…", callback: () => openGeekatplayCatalogModal("All") }, null];
  },

  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (String(nodeData?.category || "").startsWith("Geekatplay/VideoSuite")) {
      suiteNodeTypes.add(nodeData.name);
    }
    if (nodeData.name !== LAUNCHER_NODE_TYPE) return;

    const origCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const res = origCreated?.apply(this, arguments);
      const root = document.createElement("div");
      Object.assign(root.style, {
        display: "flex",
        flexDirection: "column",
        gap: "8px",
        padding: "10px",
        background: "#111923",
        border: "1px solid #26394c",
        borderRadius: "8px",
        color: "#dbe5f0",
        font: "12px system-ui, sans-serif",
      });
      root.innerHTML = `
        <div style="font-size:10px;letter-spacing:1.2px;color:#dbb778;font-weight:700;text-transform:uppercase;">
          Geekatplay Video Editor Suite v2
        </div>
        <div style="font-size:12px;color:#a9b8ca;line-height:1.4;">
          Browse MiniMax H3, 8GB Low-VRAM, LTX-2.5, Smart Timeline, and Editorial workflows with previews.
        </div>
      `;
      const openBtn = document.createElement("button");
      openBtn.type = "button";
      openBtn.textContent = "🎬 Browse Geekatplay Templates";
      Object.assign(openBtn.style, {
        padding: "8px 12px",
        borderRadius: "7px",
        border: "0",
        background: "#dbb778",
        color: "#1a1409",
        fontWeight: "700",
        cursor: "pointer",
      });
      openBtn.addEventListener("click", (event) => {
        event.stopPropagation();
        const filterWidget = this.widgets?.find((w) => w.name === "filter_category");
        openGeekatplayCatalogModal(filterWidget?.value || "All");
      });
      root.appendChild(openBtn);

      const domWidget = this.addDOMWidget("catalog_launcher_ui", "geekatplay_catalog_launcher", root, {
        getValue: () => undefined,
        setValue: () => {},
        serialize: false,
      });
      domWidget.serialize = false;
      domWidget.computeSize = (width) => [width, 118];
      this.setSize([Math.max(this.size?.[0] ?? 0, 340), Math.max(this.size?.[1] ?? 0, 195)]);
      return res;
    };
  },
});
