/*
 * Geekatplay Studio · Live Resource Monitor (Top-Bar Pill, Floating HUD & Canvas Node Widget)
 * Vladimir Chopine | https://www.geekatplay.com
 *
 * Polls GET /geekatplay/system_stats (~1s) and listens to ComfyUI WebSocket execution events
 * so you see real-time VRAM, System RAM, GPU Load %, CPU %, Temp/Power, Peak VRAM, active
 * node/step, and a 60-second sparkline live while videos render.
 */

import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const EXTENSION_NAME = "Geekatplay.VideoSuite.ResourceMonitor";
const NODE_TYPE = "GeekatplayResourceMonitor";
const STYLE_ID = "geekatplay-resmon-styles";
const PILL_ID = "geekatplay-resource-pill";
const HUD_ID = "geekatplay-resource-hud";
const STORAGE_HUD_OPEN = "geekatplay.resmon.hudOpen";
const HISTORY_LEN = 60;

const state = {
  stats: null,
  vramHistory: [],
  gpuHistory: [],
  ramHistory: [],
  rendering: false,
  renderStartMs: null,
  lastDurationSec: null,
  activeNodeLabel: "Idle",
  stepText: "",
  errorText: "",
};

const subscribers = new Set();
let pollTimer = null;

function injectStyles() {
  if (document.getElementById(STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = `
    #${PILL_ID} {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 5px 10px;
      border-radius: 7px;
      border: 1px solid #2b3f4f;
      background: #101822;
      color: #d8e5f2;
      font: 600 11px/1 system-ui, -apple-system, "Segoe UI", sans-serif;
      cursor: pointer;
      white-space: nowrap;
      margin: 0 4px;
      transition: border-color 0.14s ease, background 0.14s ease;
    }
    #${PILL_ID}:hover {
      border-color: #dbb778;
      background: #162231;
    }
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
  if (sec == null || Number.isNaN(sec)) return "";
  const s = Math.max(0, sec);
  if (s < 60) return `${s.toFixed(1)}s`;
  const m = Math.floor(s / 60);
  const rem = Math.floor(s % 60).toString().padStart(2, "0");
  return `${m}:${rem}`;
}

function resolveNodeTitle(nodeId) {
  if (!nodeId) return "Idle";
  try {
    const idNum = Number(nodeId);
    const node = app.graph?.getNodeById?.(Number.isNaN(idNum) ? nodeId : idNum);
    if (node) return node.title || node.type || `Node #${nodeId}`;
  } catch {
    /* ignore */
  }
  return `Node #${nodeId}`;
}

function drawSparkline(canvas) {
  if (!canvas) return;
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

  // Subtle horizontal grid lines (25%, 50%, 75%)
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

    if (fill) {
      ctx.lineTo(offset + (series.length - 1) * step, h);
      ctx.lineTo(offset, h);
      ctx.closePath();
      ctx.fillStyle = fill;
      ctx.fill();
    }
  };

  drawSeries(state.gpuHistory, "#53c9a8", "rgba(83, 201, 168, 0.12)");
  drawSeries(state.vramHistory, "#dbb778", "rgba(219, 183, 120, 0.16)");

  // Tiny legend
  ctx.font = "600 9px system-ui, sans-serif";
  ctx.fillStyle = "#dbb778";
  ctx.fillText("VRAM%", 6, 11);
  ctx.fillStyle = "#53c9a8";
  ctx.fillText("GPU%", 48, 11);
}

function createMonitorPanel(compact = false) {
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
        <span>ComfyUI VRAM <span style="color:#48c78e;font-weight:700" data-ref="budgetBadge"></span></span>
        <span class="gap-rm-metric-val" data-ref="comfyVramVal">--</span>
      </div>
      <div class="gap-rm-bar-bg"><div class="gap-rm-bar-fill" data-ref="comfyVramBar" style="width:0%"></div></div>
    </div>
    <div class="gap-rm-metric">
      <div class="gap-rm-metric-top">
        <span>Total GPU VRAM <span style="color:#7e93a8" data-ref="vramSub"></span></span>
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
    const prev = refs.freeBtn.textContent;
    refs.freeBtn.textContent = "Freeing…";
    try {
      await api.fetchApi("/free", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ unload_models: true, free_memory: true }),
      });
    } catch (err) {
      console.warn("[Geekatplay ResourceMonitor] /free error:", err);
    } finally {
      setTimeout(() => {
        refs.freeBtn.textContent = prev;
        pollOnce(true);
      }, 450);
    }
  });

  const update = () => {
    const s = state.stats;
    if (!s) return;

    refs.gpuName.textContent = s.gpu_name || "GPU";
    const tp = [];
    if (s.gpu_temp_c != null) tp.push(`${Math.round(s.gpu_temp_c)}°C`);
    if (s.gpu_power_w != null) tp.push(`${Math.round(s.gpu_power_w)}W`);
    refs.tempPower.textContent = tp.join(" · ") || "Telemetry Live";

    const activeLabel = state.rendering
      ? `${state.activeNodeLabel}${state.stepText ? ` · ${state.stepText}` : ""}`
      : state.errorText || (state.lastDurationSec != null ? `Done (${formatElapsed(state.lastDurationSec)})` : "Idle · Ready");
    refs.activeNode.textContent = activeLabel;

    if (state.rendering && state.renderStartMs) {
      refs.timer.textContent = formatElapsed((Date.now() - state.renderStartMs) / 1000);
    } else if (s.queue_pending > 0) {
      refs.timer.textContent = `Queue: ${s.queue_pending}`;
    } else {
      refs.timer.textContent = "";
    }

    const budgetGb = Number(s.vram_budget_gb || 0);
    const comfyVramGb = Number(s.comfy_vram_gb ?? s.torch_reserved_gb ?? 0);
    const comfyPeakGb = Number(s.comfy_peak_gb ?? 0);
    const comfyDenom = budgetGb > 0 ? budgetGb : Number(s.vram_total_gb || 1);
    const comfyPct = Math.min(100, (comfyVramGb / Math.max(0.1, comfyDenom)) * 100);
    refs.budgetBadge.textContent = budgetGb > 0 ? `[${budgetGb.toFixed(0)}GB CAP]` : "";
    refs.comfyVramVal.textContent = budgetGb > 0
      ? `${comfyVramGb.toFixed(2)} / ${budgetGb.toFixed(0)} GB (Peak ${comfyPeakGb.toFixed(2)}G)`
      : `${comfyVramGb.toFixed(2)} GB (Peak ${comfyPeakGb.toFixed(2)}G)`;
    refs.comfyVramBar.style.width = `${comfyPct}%`;
    refs.comfyVramBar.style.backgroundColor = pctColor(comfyPct, "#48c78e");

    const vramPct = Number(s.vram_pct || 0);
    refs.vramVal.textContent = `${s.vram_used_gb.toFixed(1)} / ${s.vram_total_gb.toFixed(1)} GB (${vramPct.toFixed(0)}%)`;
    refs.vramSub.textContent = s.torch_alloc_gb > 0 ? `(Active ${s.torch_alloc_gb.toFixed(1)}G)` : "";
    refs.vramBar.style.width = `${Math.min(100, vramPct)}%`;
    refs.vramBar.style.backgroundColor = pctColor(vramPct, "#dbb778");

    const ramPct = Number(s.ram_pct || 0);
    refs.ramVal.textContent = `${s.ram_used_gb.toFixed(1)} / ${s.ram_total_gb.toFixed(1)} GB (${ramPct.toFixed(0)}%)`;
    refs.ramBar.style.width = `${Math.min(100, ramPct)}%`;
    refs.ramBar.style.backgroundColor = pctColor(ramPct, "#5da9e9");

    const gpuPct = s.gpu_util_pct != null ? Number(s.gpu_util_pct) : 0;
    refs.gpuVal.textContent = s.gpu_util_pct != null ? `${Math.round(gpuPct)}%` : "N/A";
    refs.gpuBar.style.width = `${Math.min(100, gpuPct)}%`;
    refs.gpuBar.style.backgroundColor = pctColor(gpuPct, "#53c9a8");

    const cpuPct = Number(s.cpu_pct || 0);
    refs.cpuVal.textContent = `${Math.round(cpuPct)}%`;
    refs.cpuBar.style.width = `${Math.min(100, cpuPct)}%`;
    refs.cpuBar.style.backgroundColor = pctColor(cpuPct, "#8e7be8");

    refs.peakTxt.textContent = budgetGb > 0
      ? `ComfyUI Peak: ${comfyPeakGb.toFixed(2)} / ${budgetGb.toFixed(0)} GB`
      : `Peak Comfy: ${comfyPeakGb.toFixed(1)}G · GPU: ${Number(s.peak_vram_gb || 0).toFixed(1)}G`;
    drawSparkline(refs.spark);
  };

  return { root, update };
}

function updateTopPill() {
  const pill = document.getElementById(PILL_ID);
  if (!pill || !state.stats) return;
  const s = state.stats;
  const dot = pill.querySelector(".gap-rm-dot");
  const txt = pill.querySelector("[data-ref='pillTxt']");
  if (dot) {
    dot.className = `gap-rm-dot${s.vram_pct >= 90 ? " hot" : state.rendering || (s.gpu_util_pct || 0) >= 60 ? " busy" : ""}`;
  }
  if (txt) {
    const budgetGb = Number(s.vram_budget_gb || 0);
    const comfyGb = Number(s.comfy_vram_gb ?? s.torch_reserved_gb ?? 0);
    const vramLabel = budgetGb > 0
      ? `Comfy ${comfyGb.toFixed(1)}/${budgetGb.toFixed(0)}G [${budgetGb.toFixed(0)}G CAP]`
      : `Comfy ${comfyGb.toFixed(1)}G · GPU ${s.vram_used_gb.toFixed(1)}/${s.vram_total_gb.toFixed(0)}G`;
    const gpuStr = s.gpu_util_pct != null ? ` · ${Math.round(s.gpu_util_pct)}%` : "";
    const stepStr = state.rendering && state.stepText ? ` · ${state.stepText}` : "";
    txt.textContent = `${vramLabel} · RAM ${Math.round(s.ram_used_gb)}/${Math.round(s.ram_total_gb)}G${gpuStr}${stepStr}`;
  }
}

function notifyAll() {
  updateTopPill();
  for (const fn of subscribers) {
    try {
      fn();
    } catch {
      /* ignore detached views */
    }
  }
}

async function pollOnce(fresh = false) {
  if (document.hidden && !fresh) return;
  try {
    const resp = await api.fetchApi(`/geekatplay/system_stats${fresh ? "?fresh=1" : ""}`, { cache: "no-store" });
    if (!resp.ok) return;
    const data = await resp.json();
    state.stats = data;
    state.vramHistory.push(Number(data.vram_pct || 0));
    state.gpuHistory.push(Number(data.gpu_util_pct || 0));
    state.ramHistory.push(Number(data.ram_pct || 0));
    if (state.vramHistory.length > HISTORY_LEN) state.vramHistory.shift();
    if (state.gpuHistory.length > HISTORY_LEN) state.gpuHistory.shift();
    if (state.ramHistory.length > HISTORY_LEN) state.ramHistory.shift();
    if (!state.rendering && data.queue_running > 0) {
      state.rendering = true;
      state.renderStartMs = state.renderStartMs || Date.now();
    }
    notifyAll();
  } catch {
    /* ignore transient network hiccups */
  }
}

function startPolling() {
  if (pollTimer) return;
  pollOnce(true);
  pollTimer = setInterval(() => pollOnce(false), 1000);
}

function makeDraggable(box, handle) {
  let dragging = false;
  let startX = 0;
  let startY = 0;
  let origLeft = 0;
  let origTop = 0;

  handle.addEventListener("mousedown", (e) => {
    if (e.target.closest("button")) return;
    dragging = true;
    const rect = box.getBoundingClientRect();
    box.style.right = "auto";
    box.style.left = `${rect.left}px`;
    box.style.top = `${rect.top}px`;
    startX = e.clientX;
    startY = e.clientY;
    origLeft = rect.left;
    origTop = rect.top;
    e.preventDefault();
  });

  window.addEventListener("mousemove", (e) => {
    if (!dragging) return;
    const nx = Math.max(8, Math.min(window.innerWidth - box.offsetWidth - 8, origLeft + (e.clientX - startX)));
    const ny = Math.max(8, Math.min(window.innerHeight - box.offsetHeight - 8, origTop + (e.clientY - startY)));
    box.style.left = `${nx}px`;
    box.style.top = `${ny}px`;
  });

  window.addEventListener("mouseup", () => {
    dragging = false;
  });
}

let hudUnsub = null;

export function toggleResourceHUD(forceState) {
  injectStyles();
  const existing = document.getElementById(HUD_ID);
  const shouldOpen = forceState !== undefined ? Boolean(forceState) : !existing;

  if (!shouldOpen) {
    if (existing) existing.remove();
    if (hudUnsub) {
      subscribers.delete(hudUnsub);
      hudUnsub = null;
    }
    try {
      localStorage.setItem(STORAGE_HUD_OPEN, "0");
    } catch {}
    return;
  }

  if (existing) return;
  const box = document.createElement("div");
  box.id = HUD_ID;

  const hdr = document.createElement("div");
  hdr.className = "gap-rm-hud-hdr";
  hdr.innerHTML = `
    <span class="gap-rm-hud-title"><span class="gap-rm-dot"></span> Geekatplay Live Monitor</span>
  `;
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

  hudUnsub = panel.update;
  subscribers.add(hudUnsub);
  panel.update();
  try {
    localStorage.setItem(STORAGE_HUD_OPEN, "1");
  } catch {}
}

function attachTopPill() {
  injectStyles();
  if (document.getElementById(PILL_ID)) return;

  const pill = document.createElement("button");
  pill.id = PILL_ID;
  pill.type = "button";
  pill.title = "Toggle Geekatplay Live GPU / VRAM / RAM Resource Monitor HUD";
  pill.innerHTML = `<span class="gap-rm-dot"></span><span data-ref="pillTxt">VRAM -- · RAM --</span>`;
  pill.addEventListener("click", () => toggleResourceHUD());

  const tryMount = () => {
    if (document.getElementById(PILL_ID)) return true;
    const templatesBtn = document.getElementById("geekatplay-templates-top-btn");
    if (templatesBtn && templatesBtn.parentElement) {
      templatesBtn.insertAdjacentElement("afterend", pill);
      return true;
    }
    const menuGroup =
      app.menu?.settingsGroup?.element ||
      document.querySelector(".comfyui-menu-right") ||
      document.querySelector(".actionbar-container") ||
      document.querySelector(".comfyui-menu .flex") ||
      document.querySelector(".comfy-menu");
    if (menuGroup) {
      menuGroup.prepend(pill);
      return true;
    }
    return false;
  };

  if (!tryMount()) {
    let tries = 0;
    const t = setInterval(() => {
      tries += 1;
      if (tryMount() || tries >= 25) clearInterval(t);
    }, 500);
  }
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
    const nodeId = event?.detail;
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
    const d = event?.detail;
    if (d && typeof d.value === "number" && typeof d.max === "number" && d.max > 0) {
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

  async setup() {
    injectStyles();
    attachTopPill();
    hookExecutionEvents();
    startPolling();

    try {
      if (localStorage.getItem(STORAGE_HUD_OPEN) === "1") {
        toggleResourceHUD(true);
      }
    } catch {}
  },

  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== NODE_TYPE) return;

    const origCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const res = origCreated?.apply(this, arguments);
      injectStyles();
      startPolling();

      const panel = createMonitorPanel(true);
      const widget = this.addDOMWidget("resource_monitor_hud", "geekatplay_resource_monitor", panel.root, {
        getValue: () => undefined,
        setValue: () => {},
        serialize: false,
      });
      widget.serialize = false;
      widget.options = { ...(widget.options || {}), serialize: false };
      widget.computeSize = (width) => [Math.max(320, width), 282];

      this.__gapResMonUpdate = panel.update;
      subscribers.add(panel.update);
      panel.update();
      this.setSize([Math.max(this.size?.[0] ?? 0, 360), Math.max(this.size?.[1] ?? 0, 395)]);
      return res;
    };

    const origRemoved = nodeType.prototype.onRemoved;
    nodeType.prototype.onRemoved = function () {
      if (this.__gapResMonUpdate) {
        subscribers.delete(this.__gapResMonUpdate);
        this.__gapResMonUpdate = null;
      }
      return origRemoved?.apply(this, arguments);
    };
  },
});
