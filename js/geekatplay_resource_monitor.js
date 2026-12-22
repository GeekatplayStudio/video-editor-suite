/*
 * Geekatplay Studio · Live Resource Monitor (action-bar toggle, floating HUD & canvas node widget)
 * Vladimir Chopine | https://www.geekatplay.com
 *
 * Polls GET /geekatplay/system_stats once a second while the HUD or a monitor node is visible and
 * listens to ComfyUI execution events, showing VRAM, system RAM, GPU load, CPU, temperature / power,
 * peak VRAM, the active node / step, and a 60-second history.
 */

import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const EXTENSION_NAME = "Geekatplay.VideoSuite.ResourceMonitor";
const NODE_TYPE = "GeekatplayResourceMonitor";
const STYLE_ID = "geekatplay-resmon-styles";
const HUD_ID = "geekatplay-resource-hud";
const STORAGE_HUD_OPEN = "geekatplay.resmon.hudOpen";
const HISTORY_LEN = 60;
const POLL_MS = 1000;
const IDLE_CHECK_MS = 2000;

const state = {
  stats: null,
  offline: false,
  vramHistory: [],
  gpuHistory: [],
  rendering: false,
  renderStartMs: null,
  lastDurationSec: null,
  activeNodeLabel: "Idle",
  stepText: "",
  errorText: "",
};

const views = new Set();

function injectStyles() {
  if (document.getElementById(STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = `
    .gap-rm-dot {
      width: 8px;
      height: 8px;
      border-radius: 999px;
      background: #48c78e;
      box-shadow: 0 0 6px rgba(72, 199, 142, 0.7);
      flex-shrink: 0;
    }
    .gap-rm-dot.busy {
      background: #f5b942;
      box-shadow: 0 0 8px rgba(245, 185, 66, 0.9);
    }
    .gap-rm-dot.hot {
      background: #ef5b5b;
      box-shadow: 0 0 8px rgba(239, 91, 91, 0.9);
    }
    #${HUD_ID} {
      position: fixed;
      top: 56px;
      right: 18px;
      width: 348px;
      z-index: 99990;
      background: rgba(13, 18, 26, 0.95);
      backdrop-filter: blur(8px);
      border: 1px solid #2a3c4e;
      border-radius: 12px;
      box-shadow: 0 18px 44px rgba(0, 0, 0, 0.6);
      color: #e4edf7;
      font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
      overflow: hidden;
      user-select: none;
    }
    .gap-rm-hud-hdr {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 9px 12px;
      background: linear-gradient(135deg, #142c38, #111822);
      border-bottom: 1px solid #233344;
      cursor: move;
    }
    .gap-rm-hud-title {
      font-size: 11px;
      font-weight: 800;
      letter-spacing: 0.9px;
      text-transform: uppercase;
      color: #dbb778;
      display: flex;
      align-items: center;
      gap: 7px;
    }
    .gap-rm-hud-close {
      background: transparent;
      border: 0;
      color: #93a7bc;
      font-size: 16px;
      cursor: pointer;
      line-height: 1;
      padding: 2px 5px;
      border-radius: 4px;
    }
    .gap-rm-hud-close:hover {
      background: #233142;
      color: #ffffff;
    }
    .gap-rm-panel {
      display: flex;
      flex-direction: column;
      gap: 8px;
      padding: 10px 12px 12px;
      font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
      color: #dce7f3;
      box-sizing: border-box;
    }
    .gap-rm-panel * { box-sizing: border-box; }
    .gap-rm-gpu-line {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-size: 11px;
      color: #9fb3c8;
    }
    .gap-rm-gpu-name {
      font-weight: 700;
      color: #f0f6fc;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .gap-rm-status-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      padding: 5px 8px;
      border-radius: 7px;
      background: #0c121a;
      border: 1px solid #1f2e3d;
      font-size: 11px;
    }
    .gap-rm-node-lbl {
      color: #9ad8c6;
      font-weight: 600;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .gap-rm-timer {
      color: #dbb778;
      font-weight: 700;
      white-space: nowrap;
    }
    .gap-rm-metric {
      display: flex;
      flex-direction: column;
      gap: 3px;
    }
    .gap-rm-metric-top {
      display: flex;
      justify-content: space-between;
      font-size: 11px;
      color: #b7c8da;
    }
    .gap-rm-metric-val {
      font-weight: 700;
      color: #eef5fc;
      font-variant-numeric: tabular-nums;
    }
    .gap-rm-bar-bg {
      width: 100%;
      height: 7px;
      background: #17212d;
      border-radius: 999px;
      overflow: hidden;
    }
    .gap-rm-bar-fill {
      height: 100%;
      border-radius: 999px;
      transition: width 0.25s ease, background-color 0.25s ease;
    }
    .gap-rm-grid2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
    }
    .gap-rm-spark {
      width: 100%;
      height: 54px;
      display: block;
      background: #0a1017;
      border: 1px solid #1d2b3a;
      border-radius: 7px;
    }
    .gap-rm-foot {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      font-size: 10px;
      color: #889db2;
    }
    .gap-rm-btns {
      display: flex;
      gap: 6px;
    }
    .gap-rm-btn {
      padding: 4px 8px;
      border-radius: 6px;
      border: 1px solid #2b3f52;
      background: #172330;
      color: #d6e4f2;
      font-size: 10px;
      font-weight: 700;
      cursor: pointer;
    }
    .gap-rm-btn:hover {
      border-color: #dbb778;
      color: #fff6e6;
    }
  `;
  document.head.appendChild(style);
}

function pctColor(pct, baseColor) {
  if (pct >= 90) return "#ef5b5b";
  if (pct >= 75) return "#f0ad4e";
  return baseColor;
}

function formatElapsed(sec) {
  const s = Math.max(0, sec);
  if (s < 60) return `${s.toFixed(1)}s`;
  const m = Math.floor(s / 60);
  const rem = Math.floor(s % 60).toString().padStart(2, "0");
  return `${m}:${rem}`;
}

// Execution ids of nodes inside subgraphs look like "12:5" (subgraph node 12, inner node 5).
function resolveNodeTitle(nodeId) {
  let graph = app.rootGraph;
  let node = null;
  for (const part of String(nodeId).split(":")) {
    node = graph?.getNodeById(Number(part));
    graph = node?.subgraph;
  }
  return node ? node.title || node.type : `Node #${nodeId}`;
}

function drawSparkline(canvas) {
  const dpr = window.devicePixelRatio || 1;
  const w = Math.max(80, canvas.clientWidth || 300);
  const h = Math.max(40, canvas.clientHeight || 54);
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  ctx.strokeStyle = "rgba(255,255,255,0.06)";
  ctx.lineWidth = 1;
  for (const frac of [0.25, 0.5, 0.75]) {
    const y = Math.round(h * frac) + 0.5;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    ctx.stroke();
  }

  const drawSeries = (series, stroke, fill) => {
    if (series.length < 2) return;
    const step = w / Math.max(1, HISTORY_LEN - 1);
    const offset = (HISTORY_LEN - series.length) * step;
    ctx.beginPath();
    series.forEach((val, idx) => {
      const x = offset + idx * step;
      const clamped = Math.max(0, Math.min(100, Number(val) || 0));
      const y = h - 3 - (clamped / 100) * (h - 6);
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 1.75;
    ctx.stroke();
    ctx.lineTo(offset + (series.length - 1) * step, h);
    ctx.lineTo(offset, h);
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
  };

  drawSeries(state.gpuHistory, "#53c9a8", "rgba(83, 201, 168, 0.12)");
  drawSeries(state.vramHistory, "#dbb778", "rgba(219, 183, 120, 0.16)");

  ctx.font = "600 9px system-ui, sans-serif";
  ctx.fillStyle = "#dbb778";
  ctx.fillText("VRAM%", 6, 11);
  ctx.fillStyle = "#53c9a8";
  ctx.fillText("GPU%", 48, 11);
}

function setBar(bar, pct, baseColor) {
  bar.style.width = `${Math.min(100, pct)}%`;
  bar.style.backgroundColor = pctColor(pct, baseColor);
}

function createMonitorPanel(compact) {
  const root = document.createElement("div");
  root.className = "gap-rm-panel";
  if (compact) {
    Object.assign(root.style, {
      background: "#0f151f",
      border: "1px solid #243547",
      borderRadius: "8px",
      width: "100%",
    });
  }

  root.innerHTML = `
    <div class="gap-rm-gpu-line">
      <span class="gap-rm-gpu-name" data-ref="gpuName">Detecting GPU…</span>
      <span data-ref="tempPower">--</span>
    </div>
    <div class="gap-rm-status-row">
      <span class="gap-rm-node-lbl" data-ref="activeNode">Idle</span>
      <span class="gap-rm-timer" data-ref="timer"></span>
    </div>
    <div class="gap-rm-metric">
      <div class="gap-rm-metric-top">
        <span>ComfyUI VRAM <span style="color:#7e93a8" data-ref="activeSub"></span></span>
        <span class="gap-rm-metric-val" data-ref="comfyVramVal">--</span>
      </div>
      <div class="gap-rm-bar-bg"><div class="gap-rm-bar-fill" data-ref="comfyVramBar" style="width:0%"></div></div>
    </div>
    <div class="gap-rm-metric">
      <div class="gap-rm-metric-top">
        <span>Total GPU VRAM</span>
        <span class="gap-rm-metric-val" data-ref="vramVal">--</span>
      </div>
      <div class="gap-rm-bar-bg"><div class="gap-rm-bar-fill" data-ref="vramBar" style="width:0%"></div></div>
    </div>
    <div class="gap-rm-metric">
      <div class="gap-rm-metric-top">
        <span>System RAM</span>
        <span class="gap-rm-metric-val" data-ref="ramVal">--</span>
      </div>
      <div class="gap-rm-bar-bg"><div class="gap-rm-bar-fill" data-ref="ramBar" style="width:0%"></div></div>
    </div>
    <div class="gap-rm-grid2">
      <div class="gap-rm-metric">
        <div class="gap-rm-metric-top"><span>GPU Load</span><span class="gap-rm-metric-val" data-ref="gpuVal">--</span></div>
        <div class="gap-rm-bar-bg"><div class="gap-rm-bar-fill" data-ref="gpuBar" style="width:0%"></div></div>
      </div>
      <div class="gap-rm-metric">
        <div class="gap-rm-metric-top"><span>CPU Load</span><span class="gap-rm-metric-val" data-ref="cpuVal">--</span></div>
        <div class="gap-rm-bar-bg"><div class="gap-rm-bar-fill" data-ref="cpuBar" style="width:0%"></div></div>
      </div>
    </div>
    <canvas class="gap-rm-spark" data-ref="spark"></canvas>
    <div class="gap-rm-foot">
      <span data-ref="peakTxt">Peak VRAM: --</span>
      <div class="gap-rm-btns">
        <button type="button" class="gap-rm-btn" data-ref="resetBtn" title="Reset Peak VRAM">↺ Peak</button>
        <button type="button" class="gap-rm-btn" data-ref="freeBtn" title="Unload models & free VRAM">🧹 Free VRAM</button>
      </div>
    </div>
  `;

  const refs = {};
  root.querySelectorAll("[data-ref]").forEach((el) => {
    refs[el.getAttribute("data-ref")] = el;
  });

  refs.resetBtn.addEventListener("click", async (e) => {
    e.stopPropagation();
    await api.fetchApi("/geekatplay/system_stats/reset_peak", { method: "POST" }).catch(() => {});
    pollOnce(true);
  });

  refs.freeBtn.addEventListener("click", async (e) => {
    e.stopPropagation();
    refs.freeBtn.textContent = "Freeing…";
    await api
      .fetchApi("/free", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ unload_models: true, free_memory: true }),
      })
      .catch((err) => console.warn("[Geekatplay ResourceMonitor] /free error:", err));
    setTimeout(() => {
      refs.freeBtn.textContent = "🧹 Free VRAM";
      pollOnce(true);
    }, 450);
  });

  const update = () => {
    const activeLabel = state.rendering
      ? `${state.activeNodeLabel}${state.stepText ? ` · ${state.stepText}` : ""}`
      : state.errorText || (state.lastDurationSec != null ? `Done (${formatElapsed(state.lastDurationSec)})` : "Idle · Ready");
    refs.activeNode.textContent = activeLabel;

    const s = state.stats;
    if (state.offline || !s) {
      refs.gpuName.textContent = state.offline ? "ComfyUI server offline" : "Detecting GPU…";
      refs.tempPower.textContent = "--";
      refs.timer.textContent = "";
      return;
    }

    refs.gpuName.textContent = s.gpu_name;
    const tp = [];
    if (s.gpu_temp_c != null) tp.push(`${Math.round(s.gpu_temp_c)}°C`);
    if (s.gpu_power_w != null) tp.push(`${Math.round(s.gpu_power_w)}W`);
    refs.tempPower.textContent = tp.join(" · ");

    if (state.rendering && state.renderStartMs) {
      refs.timer.textContent = formatElapsed((Date.now() - state.renderStartMs) / 1000);
    } else if (s.queue_remaining > 0) {
      refs.timer.textContent = `Queue: ${s.queue_remaining}`;
    } else {
      refs.timer.textContent = "";
    }

    const comfyPct = (s.comfy_vram_gb / Math.max(0.1, s.vram_total_gb)) * 100;
    refs.comfyVramVal.textContent = `${s.comfy_vram_gb.toFixed(2)} GB (Peak ${s.comfy_peak_gb.toFixed(2)}G)`;
    refs.activeSub.textContent = s.comfy_active_gb > 0 ? `(Active ${s.comfy_active_gb.toFixed(1)}G)` : "";
    setBar(refs.comfyVramBar, comfyPct, "#48c78e");

    refs.vramVal.textContent = `${s.vram_used_gb.toFixed(1)} / ${s.vram_total_gb.toFixed(1)} GB (${s.vram_pct.toFixed(0)}%)`;
    setBar(refs.vramBar, s.vram_pct, "#dbb778");

    refs.ramVal.textContent = `${s.ram_used_gb.toFixed(1)} / ${s.ram_total_gb.toFixed(1)} GB (${s.ram_pct.toFixed(0)}%)`;
    setBar(refs.ramBar, s.ram_pct, "#5da9e9");

    refs.gpuVal.textContent = s.gpu_util_pct != null ? `${Math.round(s.gpu_util_pct)}%` : "N/A";
    setBar(refs.gpuBar, s.gpu_util_pct ?? 0, "#53c9a8");

    refs.cpuVal.textContent = `${Math.round(s.cpu_pct)}%`;
    setBar(refs.cpuBar, s.cpu_pct, "#8e7be8");

    refs.peakTxt.textContent = `Peak Comfy: ${s.comfy_peak_gb.toFixed(1)}G · GPU: ${s.peak_vram_gb.toFixed(1)}G`;
    drawSparkline(refs.spark);
  };

  // DOM widgets are hidden (display: none) while their node is off-screen or collapsed.
  const isVisible = () => root.isConnected && root.offsetParent !== null;
  return { root, view: { update, isVisible } };
}

function notifyAll() {
  for (const view of views) view.update();
}

function anyViewVisible() {
  for (const view of views) if (view.isVisible()) return true;
  return false;
}

async function pollOnce(fresh) {
  try {
    const resp = await api.fetchApi(`/geekatplay/system_stats${fresh ? "?fresh=1" : ""}`, { cache: "no-store" });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    state.offline = false;
    state.stats = data;
    state.vramHistory.push(data.vram_pct);
    state.gpuHistory.push(data.gpu_util_pct ?? 0);
    if (state.vramHistory.length > HISTORY_LEN) state.vramHistory.shift();
    if (state.gpuHistory.length > HISTORY_LEN) state.gpuHistory.shift();
    // Execution events only reach the tab that queued the prompt; an empty queue means nothing runs.
    if (data.queue_remaining === 0 && state.rendering) {
      state.rendering = false;
      state.stepText = "";
    }
  } catch {
    state.offline = true;
  }
  notifyAll();
}

// Chained timer: the next request is scheduled only after the previous one finished.
async function pollLoop() {
  const active = !document.hidden && anyViewVisible();
  if (active) await pollOnce(false);
  setTimeout(pollLoop, active ? POLL_MS : IDLE_CHECK_MS);
}

function makeDraggable(box, handle) {
  let startX = 0;
  let startY = 0;
  let origLeft = 0;
  let origTop = 0;

  const onMove = (e) => {
    const nx = Math.max(8, Math.min(window.innerWidth - box.offsetWidth - 8, origLeft + (e.clientX - startX)));
    const ny = Math.max(8, Math.min(window.innerHeight - box.offsetHeight - 8, origTop + (e.clientY - startY)));
    box.style.left = `${nx}px`;
    box.style.top = `${ny}px`;
  };
  const onUp = () => {
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", onUp);
  };

  handle.addEventListener("mousedown", (e) => {
    if (e.target.closest("button")) return;
    const rect = box.getBoundingClientRect();
    box.style.right = "auto";
    box.style.left = `${rect.left}px`;
    box.style.top = `${rect.top}px`;
    startX = e.clientX;
    startY = e.clientY;
    origLeft = rect.left;
    origTop = rect.top;
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    e.preventDefault();
  });
}

let hudView = null;

function toggleResourceHUD(forceState) {
  injectStyles();
  const existing = document.getElementById(HUD_ID);
  const shouldOpen = forceState !== undefined ? Boolean(forceState) : !existing;

  if (!shouldOpen) {
    existing?.remove();
    views.delete(hudView);
    hudView = null;
    localStorage.setItem(STORAGE_HUD_OPEN, "0");
    return;
  }
  if (existing) return;

  const box = document.createElement("div");
  box.id = HUD_ID;
  const hdr = document.createElement("div");
  hdr.className = "gap-rm-hud-hdr";
  hdr.innerHTML = `<span class="gap-rm-hud-title"><span class="gap-rm-dot"></span> Geekatplay Live Monitor</span>`;
  const closeBtn = document.createElement("button");
  closeBtn.className = "gap-rm-hud-close";
  closeBtn.textContent = "×";
  closeBtn.title = "Hide Floating Monitor";
  closeBtn.addEventListener("click", () => toggleResourceHUD(false));
  hdr.appendChild(closeBtn);

  const panel = createMonitorPanel(false);
  box.append(hdr, panel.root);
  document.body.appendChild(box);
  makeDraggable(box, hdr);

  hudView = panel.view;
  views.add(hudView);
  localStorage.setItem(STORAGE_HUD_OPEN, "1");
  pollOnce(true);
}

function hookExecutionEvents() {
  api.addEventListener("execution_start", () => {
    state.rendering = true;
    state.renderStartMs = Date.now();
    state.errorText = "";
    state.activeNodeLabel = "Starting render…";
    state.stepText = "";
    api.fetchApi("/geekatplay/system_stats/reset_peak", { method: "POST" }).catch(() => {});
    notifyAll();
  });

  api.addEventListener("executing", (event) => {
    const nodeId = event.detail;
    if (!nodeId) {
      if (state.rendering && state.renderStartMs) {
        state.lastDurationSec = (Date.now() - state.renderStartMs) / 1000;
      }
      state.rendering = false;
      state.activeNodeLabel = "Idle";
      state.stepText = "";
    } else {
      state.rendering = true;
      state.renderStartMs = state.renderStartMs || Date.now();
      state.activeNodeLabel = resolveNodeTitle(nodeId);
    }
    notifyAll();
  });

  api.addEventListener("progress", (event) => {
    const d = event.detail;
    if (d && d.max > 0) {
      state.stepText = `Step ${d.value}/${d.max}`;
      notifyAll();
    }
  });

  api.addEventListener("execution_error", () => {
    state.rendering = false;
    state.errorText = "Render error";
    state.stepText = "";
    notifyAll();
  });

  api.addEventListener("execution_interrupted", () => {
    state.rendering = false;
    state.errorText = "Cancelled";
    state.stepText = "";
    notifyAll();
  });
}

app.registerExtension({
  name: EXTENSION_NAME,

  actionBarButtons: [
    {
      icon: "icon-[lucide--activity] size-4",
      label: "Monitor",
      tooltip: "Toggle the Geekatplay live GPU / VRAM / RAM monitor",
      onClick: () => toggleResourceHUD(),
    },
  ],

  async setup() {
    injectStyles();
    hookExecutionEvents();
    if (localStorage.getItem(STORAGE_HUD_OPEN) === "1") toggleResourceHUD(true);
    pollLoop();
  },

  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== NODE_TYPE) return;

    const origCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const res = origCreated?.apply(this, arguments);
      injectStyles();
      const panel = createMonitorPanel(true);
      const widget = this.addDOMWidget("resource_monitor_hud", "geekatplay_resource_monitor", panel.root, {
        getValue: () => undefined,
        setValue: () => {},
        serialize: false,
      });
      widget.serialize = false;
      widget.computeSize = (width) => [Math.max(320, width), 282];

      this.__gapResMonView = panel.view;
      views.add(panel.view);
      panel.view.update();
      this.setSize([Math.max(this.size?.[0] ?? 0, 360), Math.max(this.size?.[1] ?? 0, 395)]);
      return res;
    };

    const origRemoved = nodeType.prototype.onRemoved;
    nodeType.prototype.onRemoved = function () {
      views.delete(this.__gapResMonView);
      return origRemoved?.apply(this, arguments);
    };
  },
});
