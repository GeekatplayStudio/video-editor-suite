/*
 * Geekatplay Studio · Master Workflow Browser (v2)
 * Vladimir Chopine | https://www.geekatplay.com
 *
 * Adds a "Geekatplay Templates" launcher in ComfyUI's top menu bar, canvas right-click
 * menu, and on GeekatplayCatalogLauncher nodes. Fetches workflows/catalog.json from
 * /geekatplay/video_catalog and loads any selected workflow directly via app.loadGraphData().
 */

import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const EXTENSION_NAME = "Geekatplay.VideoSuite.MasterCatalog";
const MODAL_ID = "geekatplay-master-catalog-modal";
const STYLE_ID = "geekatplay-master-catalog-styles";
const TOP_BTN_ID = "geekatplay-templates-top-btn";
const LAUNCHER_NODE_TYPE = "GeekatplayCatalogLauncher";

const FILTER_PILLS = [
  "All",
  "8GB Low VRAM",
  "MiniMax H3",
  "LTX-2.5 / Kling",
  "Tools & Existing",
];

let cachedCatalog = null;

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
    #${TOP_BTN_ID} {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 11px;
      border-radius: 7px;
      border: 1px solid #35586b;
      background: linear-gradient(135deg, #163742, #1d4b5a);
      color: #f0f7fa;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
      white-space: nowrap;
      margin: 0 4px;
    }
    #${TOP_BTN_ID}:hover {
      border-color: #dbb778;
      color: #fff4df;
    }
  `;
  document.head.appendChild(style);
}

async function fetchCatalog(force = false) {
  if (cachedCatalog && !force) return cachedCatalog;
  const resp = await api.fetchApi("/geekatplay/video_catalog");
  if (!resp.ok) {
    throw new Error(`Catalog request failed (${resp.status})`);
  }
  cachedCatalog = await resp.json();
  return cachedCatalog;
}

function vramBadgeClass(vramMin) {
  const text = String(vramMin || "").toUpperCase();
  if (text.startsWith("0GB")) return "gap-badge-vram-0";
  if (text.startsWith("8GB")) return "gap-badge-vram-8";
  if (text.startsWith("12GB") || text.startsWith("16GB")) return "gap-badge-vram-12";
  return "gap-badge-vram-24";
}

function matchesFilter(entry, activeFilter, query) {
  if (activeFilter === "8GB Low VRAM") {
    const vram = String(entry.vram_min || "").toUpperCase();
    const is8gb = vram.startsWith("8GB") || vram.startsWith("0GB") || Boolean(entry.low_vram_friendly);
    if (!is8gb) return false;
  } else if (activeFilter !== "All") {
    if (entry.category !== activeFilter) return false;
  }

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

async function loadWorkflowIntoCanvas(entry, buttonEl, closeModal, showStatus) {
  const originalLabel = buttonEl.textContent;
  buttonEl.disabled = true;
  buttonEl.textContent = "Opening…";
  try {
    const resp = await api.fetchApi(`/geekatplay/video_catalog/workflow/${encodeURIComponent(entry.id)}`, {
      cache: "no-store",
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      const msg = err.error || `HTTP ${resp.status}`;
      if (resp.status === 404) {
        throw new Error(`${msg} — Restart ComfyUI if you recently updated or moved workflow files.`);
      }
      throw new Error(msg);
    }
    const graphData = await resp.json();
    const safeName = String(entry.filename || entry.id || "Geekatplay_Workflow")
      .replace(/\.json$/i, "")
      .replace(/[\\/:*?"<>|]+/g, "-");

    // Close modal before loading so ComfyUI's fitView/canvas focus runs cleanly
    closeModal();

    const loadOpts = { openSource: "template", initiator: "user", newWorkflow: true };
    let loaded;
    try {
      loaded = await app.loadGraphData(graphData, true, true, safeName, loadOpts);
    } catch (innerErr) {
      console.warn("[Geekatplay Catalog] template loadGraphData fallback:", innerErr);
      loaded = await app.loadGraphData(graphData, true, true, null, loadOpts);
    }
    if (loaded === false) {
      // Fallback: force load into a fresh unnamed graph if named load returned false
      await app.loadGraphData(graphData, true, true, null, { newWorkflow: true });
    }
  } catch (error) {
    console.error("[Geekatplay Catalog] Failed to load workflow:", error);
    showStatus?.(`Could not open "${entry.title || entry.filename}": ${error.message}`);
    buttonEl.textContent = "Load Failed";
    setTimeout(() => {
      buttonEl.textContent = originalLabel;
      buttonEl.disabled = false;
    }, 2200);
  }
}

export async function openGeekatplayCatalogModal(initialFilter = "All") {
  injectStyles();
  const existing = document.getElementById(MODAL_ID);
  if (existing) existing.remove();

  let activeFilter = FILTER_PILLS.includes(initialFilter) ? initialFilter : "All";
  let searchQuery = "";

  const overlay = document.createElement("div");
  overlay.id = MODAL_ID;

  const shell = document.createElement("div");
  shell.className = "gap-cat-shell";
  overlay.appendChild(shell);

  // Header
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

  // Toolbar with filter pills
  const toolbar = document.createElement("div");
  toolbar.className = "gap-cat-toolbar";
  const pillsWrap = document.createElement("div");
  pillsWrap.className = "gap-cat-pills";
  const countEl = document.createElement("div");
  countEl.className = "gap-cat-count";
  toolbar.append(pillsWrap, countEl);

  // Grid area
  const gridWrap = document.createElement("div");
  gridWrap.className = "gap-cat-grid-wrap";
  const statusBanner = document.createElement("div");
  Object.assign(statusBanner.style, {
    display: "none",
    marginBottom: "14px",
    padding: "10px 14px",
    borderRadius: "8px",
    background: "#3a1d22",
    border: "1px solid #8a3845",
    color: "#ffd6dc",
    fontSize: "12px",
    lineHeight: "1.45",
  });
  const showStatus = (message) => {
    if (!message) {
      statusBanner.style.display = "none";
      statusBanner.textContent = "";
      return;
    }
    statusBanner.style.display = "block";
    statusBanner.textContent = message;
  };
  const grid = document.createElement("div");
  grid.className = "gap-cat-grid";
  gridWrap.append(statusBanner, grid);

  // Footer
  const footer = document.createElement("div");
  footer.className = "gap-cat-footer";
  const licenseNote = document.createElement("span");
  licenseNote.textContent =
    "License Note: MiniMax H3 open weights carry non-commercial / geographic restrictions — verify MiniMax H3 license terms before commercial use.";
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
    // Shield ComfyUI shortcuts while typing or browsing inside modal
    if (document.getElementById(MODAL_ID)) {
      event.stopPropagation();
    }
  };

  function closeModal() {
    window.removeEventListener("keydown", keyHandler, true);
    overlay.remove();
  }

  window.addEventListener("keydown", keyHandler, true);
  closeBtn.addEventListener("click", closeModal);
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay) closeModal();
  });

  let catalogData = null;

  function renderPills() {
    pillsWrap.replaceChildren(
      ...FILTER_PILLS.map((label) => {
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
    const workflows = Array.isArray(catalogData?.workflows) ? catalogData.workflows : [];
    const filtered = workflows.filter((entry) => matchesFilter(entry, activeFilter, searchQuery));
    countEl.textContent = `Showing ${filtered.length} of ${workflows.length} workflows`;

    if (!filtered.length) {
      grid.replaceChildren();
      const empty = document.createElement("div");
      empty.className = "gap-cat-empty";
      empty.textContent = "No workflows match this filter. Try switching to 'All' or clearing your search.";
      grid.appendChild(empty);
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
        openBtn.textContent = entry.available === false ? "Missing File" : "Open Workflow";
        openBtn.disabled = entry.available === false;
        openBtn.addEventListener("click", () => {
          showStatus("");
          loadWorkflowIntoCanvas(entry, openBtn, closeModal, showStatus);
        });

        actions.append(tier, openBtn);
        body.append(title, desc, meta, actions);
        card.append(thumb, body);
        return card;
      })
    );
  }

  searchInput.addEventListener("input", () => {
    searchQuery = searchInput.value.trim().toLowerCase();
    renderCards();
  });

  async function loadAndRender(force = false) {
    grid.innerHTML = `<div class="gap-cat-empty">Loading Geekatplay Workflow Catalog…</div>`;
    try {
      catalogData = await fetchCatalog(force);
      if (catalogData.license_notice) {
        licenseNote.textContent = catalogData.license_notice;
      }
      renderPills();
      renderCards();
    } catch (error) {
      grid.innerHTML = `<div class="gap-cat-empty">Failed to load catalog: ${error.message}</div>`;
    }
  }

  refreshLink.addEventListener("click", () => loadAndRender(true));
  renderPills();
  await loadAndRender(true);
  searchInput.focus();
}

function attachTopMenuButton() {
  injectStyles();
  if (document.getElementById(TOP_BTN_ID)) return;

  const btn = document.createElement("button");
  btn.id = TOP_BTN_ID;
  btn.type = "button";
  btn.title = "Open Geekatplay Video Editor Suite Master Workflow Catalog";
  btn.textContent = "🎬 Geekatplay Templates";
  btn.addEventListener("click", () => openGeekatplayCatalogModal("All"));

  const tryMount = () => {
    if (document.getElementById(TOP_BTN_ID)) return true;

    // 1. Modern ComfyUI top menu bar (v0.49+)
    const menuGroup =
      app.menu?.settingsGroup?.element ||
      document.querySelector(".comfyui-menu-right") ||
      document.querySelector(".actionbar-container") ||
      document.querySelector(".comfyui-menu .flex");

    if (menuGroup) {
      menuGroup.prepend(btn);
      return true;
    }

    // 2. Legacy floating ComfyUI menu
    const legacyMenu = document.querySelector(".comfy-menu");
    if (legacyMenu) {
      legacyMenu.appendChild(btn);
      return true;
    }

    return false;
  };

  if (!tryMount()) {
    let attempts = 0;
    const timer = setInterval(() => {
      attempts += 1;
      if (tryMount() || attempts >= 20) {
        clearInterval(timer);
      }
    }, 500);
  }
}

app.registerExtension({
  name: EXTENSION_NAME,

  async setup() {
    attachTopMenuButton();

    // Add canvas right-click shortcut for quick access
    const proto = window.LGraphCanvas?.prototype;
    if (proto && !proto.__geekatplayCatalogMenuPatched) {
      proto.__geekatplayCatalogMenuPatched = true;
      const origGetCanvasMenuOptions = proto.getCanvasMenuOptions;
      proto.getCanvasMenuOptions = function () {
        const options = origGetCanvasMenuOptions ? origGetCanvasMenuOptions.apply(this, arguments) : [];
        options.push(null, {
          content: "🎬 Geekatplay Templates…",
          callback: () => openGeekatplayCatalogModal("All"),
        });
        return options;
      };
    }
  },

  async beforeRegisterNodeDef(nodeType, nodeData) {
    // Add right-click menu shortcut on all Geekatplay/VideoSuite nodes
    if (String(nodeData?.category || "").startsWith("Geekatplay/VideoSuite")) {
      const origExtra = nodeType.prototype.getExtraMenuOptions;
      nodeType.prototype.getExtraMenuOptions = function (_, options) {
        const res = origExtra?.apply(this, arguments);
        options.unshift(
          {
            content: "🎬 Open Geekatplay Templates…",
            callback: () => openGeekatplayCatalogModal("All"),
          },
          null
        );
        return res;
      };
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
      domWidget.options = { ...(domWidget.options || {}), serialize: false };
      domWidget.computeSize = (width) => [width, 118];
      this.setSize([Math.max(this.size?.[0] ?? 0, 340), Math.max(this.size?.[1] ?? 0, 195)]);
      return res;
    };
  },
});
