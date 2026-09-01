"use strict";

const BANKS = {
  performance: {
    label: "演出音效",
    mappings: [
      ["P", "向前出拳", "PUNCH FORWARD", "Snare / Impact", "snare_impact"],
      ["↑", "向上甩动", "FLICK UP", "Air Horn", "air_horn"],
      ["↔", "横向划动", "SWIPE SIDE", "Beat Stutter", "beat_stutter"],
      ["↻", "手腕旋转", "WRIST ROLL", "Bass Drop", "bass_drop"],
    ],
  },
  dj: {
    label: "DJ 音效",
    mappings: [
      ["P", "向前出拳", "PUNCH FORWARD", "Bass Drop", "bass_drop"],
      ["↑", "向上甩动", "FLICK UP", "Whoosh", "whoosh"],
      ["↔", "横向划动", "SWIPE SIDE", "Scratch", "scratch"],
      ["↻", "手腕旋转", "WRIST ROLL", "Spinback / Vinyl Stop", "spinback"],
    ],
  },
};

const GESTURES = {
  punch_forward: ["P", "向前出拳"],
  flick_up: ["↑", "向上甩动"],
  swipe_side: ["↔", "横向划动"],
  wrist_roll: ["↻", "手腕旋转"],
};

const dom = Object.fromEntries(
  [
    "connection-pill", "connection-label", "error-banner", "error-title", "error-detail",
    "retry-button", "paired-badge", "battery-ring", "battery-value", "device-id",
    "device-summary", "transport-tag", "audio-tag", "firmware-version", "profile-version",
    "audio-ready", "pair-state", "save-state", "mapping-list", "event-time", "gesture-icon",
    "gesture-name", "audio-key", "last-updated", "toast",
  ].map((id) => [id, document.getElementById(id)])
);

const bankButtons = [...document.querySelectorAll(".bank-option")];
let serverBank = "performance";
let saving = false;
let pollTimer = null;
let toastTimer = null;

async function requestJSON(url, options = {}) {
  const response = await fetch(url, {
    cache: "no-store",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  let data = {};
  try { data = await response.json(); } catch (_) { /* handled below */ }
  if (!response.ok) {
    const error = new Error(data.detail || `HTTP ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return data;
}

function setText(id, value, fallback = "--") {
  dom[id].textContent = value === null || value === undefined || value === "" ? fallback : String(value);
}

function humanError(error) {
  const code = typeof error === "string" ? error : error?.message;
  const messages = {
    edge_agent_unreachable: "Edge Agent 暂时无法连接",
    ring_gateway_unavailable: "Ring Gateway 暂时无法连接",
    audio_not_ready: "音频引擎尚未就绪",
    audio_missing: "音效素材不完整",
    invalid_bank: "音效库设置无效",
    gateway_error: "Ring Gateway 内部错误",
  };
  return messages[code] || code || "未知错误";
}

function renderMappings(bank) {
  const selected = BANKS[bank] || BANKS.performance;
  dom["mapping-list"].innerHTML = selected.mappings.map(([icon, gesture, gestureKey, effect, effectKey]) => `
    <div class="mapping-row">
      <span class="mapping-gesture-icon">${icon}</span>
      <span class="mapping-label"><strong>${gesture}</strong><small>${gestureKey}</small></span>
      <span class="mapping-arrow">›</span>
      <span class="mapping-effect"><strong>${effect}</strong><small>${effectKey}</small></span>
    </div>`).join("");
}

function selectBank(bank) {
  const safeBank = BANKS[bank] ? bank : "performance";
  bankButtons.forEach((button) => {
    const active = button.dataset.bank === safeBank;
    button.classList.toggle("is-selected", active);
    button.setAttribute("aria-checked", String(active));
  });
  renderMappings(safeBank);
}

function setSaveState(text, kind = "") {
  dom["save-state"].textContent = text;
  dom["save-state"].className = `save-state${kind ? ` is-${kind}` : ""}`;
}

function showToast(message, isError = false) {
  clearTimeout(toastTimer);
  dom.toast.textContent = message;
  dom.toast.className = `toast is-visible${isError ? " is-error" : ""}`;
  toastTimer = setTimeout(() => { dom.toast.className = "toast"; }, 2800);
}

function setError(title, detail, visible = true) {
  dom["error-title"].textContent = title;
  dom["error-detail"].textContent = detail;
  dom["error-banner"].hidden = !visible;
}

function setConnection(connected) {
  dom["connection-pill"].classList.toggle("is-offline", !connected);
  dom["connection-label"].textContent = connected ? "戒指已连接" : "戒指未连接";
}

function formatEventTime(timestamp) {
  if (!timestamp) return "暂无记录";
  const date = new Date(Number(timestamp));
  if (Number.isNaN(date.getTime())) return "暂无记录";
  return date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function renderStatus(status) {
  const connected = Boolean(status.connected);
  const paired = Boolean(status.paired);
  const audioReady = Boolean(status.ring_audio_ready);
  const battery = Number.isFinite(Number(status.battery_pct)) ? Math.max(0, Math.min(100, Number(status.battery_pct))) : 0;
  serverBank = BANKS[status.bank] ? status.bank : "performance";

  setConnection(connected);
  dom["paired-badge"].textContent = paired ? "已安全配对" : "未配对";
  dom["paired-badge"].classList.toggle("is-good", paired);
  dom["battery-ring"].style.setProperty("--battery", battery);
  setText("battery-value", status.battery_pct === null || status.battery_pct === undefined ? "--" : `${battery}%`);
  setText("device-id", status.device_id, connected ? "Flow Ring" : "等待设备");
  dom["device-summary"].textContent = connected ? "实时链路已建立，可以进行动作触发" : "请保持戒指开机并靠近 RK3588";
  setText("transport-tag", (status.transport || "BLE").toUpperCase());
  dom["audio-tag"].textContent = audioReady ? "音频已就绪" : "音频未就绪";
  dom["audio-tag"].className = `tag ${audioReady ? "is-good" : "is-bad"}`;
  setText("firmware-version", status.firmware_version);
  setText("profile-version", status.gesture_profile_version === null || status.gesture_profile_version === undefined ? null : `v${status.gesture_profile_version}`);
  dom["audio-ready"].textContent = audioReady ? "可以演出" : "不可演出";
  dom["pair-state"].textContent = connected && paired ? "BLE 正常" : paired ? "等待重连" : "等待配对";

  if (!saving) {
    selectBank(serverBank);
    setSaveState("已同步");
  }

  const gesture = GESTURES[status.last_gesture];
  dom["gesture-icon"].textContent = gesture?.[0] || "—";
  dom["gesture-name"].textContent = gesture?.[1] || "等待动作";
  dom["audio-key"].textContent = status.last_audio_key || "触发后将在此显示音效";
  dom["event-time"].textContent = formatEventTime(status.last_event_at_ms);
  dom["last-updated"].textContent = `最后同步 ${new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`;

  const missing = Array.isArray(status.missing_effects) ? status.missing_effects : [];
  if (missing.length) {
    setError("音效素材不完整", `缺少：${missing.join("、")}`);
  } else if (status.last_error && !(connected && status.last_error === "disconnected")) {
    setError("Ring 系统报告错误", humanError(status.last_error));
  } else if (!audioReady) {
    setError("暂时不可演出", "Audio Engine 尚未加载完整音效");
  } else if (!connected) {
    setError("戒指未连接", paired ? "已配对，正在等待蓝牙自动重连" : "请打开戒指并完成首次配对");
  } else {
    setError("", "", false);
  }
}

function renderOffline(error) {
  setConnection(false);
  dom["connection-label"].textContent = "RK 服务离线";
  setError("无法读取戒指状态", humanError(error));
  dom["last-updated"].textContent = "同步失败";
}

async function refreshStatus() {
  try {
    const status = await requestJSON("/api/ring/status");
    renderStatus(status);
    return status;
  } catch (error) {
    renderOffline(error);
    throw error;
  }
}

async function changeBank(bank) {
  if (saving || !BANKS[bank] || bank === serverBank) return;
  saving = true;
  bankButtons.forEach((button) => { button.disabled = true; });
  selectBank(bank);
  setSaveState("保存中…", "saving");

  try {
    const result = await requestJSON("/api/ring/bank", {
      method: "PUT",
      body: JSON.stringify({ bank }),
    });
    serverBank = BANKS[result.bank] ? result.bank : bank;
    selectBank(serverBank);
    setSaveState("保存成功");
    showToast(`已切换为${BANKS[serverBank].label}`);
  } catch (error) {
    setSaveState("保存失败", "error");
    showToast(`保存失败：${humanError(error)}`, true);
    try {
      const actual = await requestJSON("/api/ring/status");
      serverBank = BANKS[actual.bank] ? actual.bank : serverBank;
      selectBank(serverBank);
      renderStatus(actual);
    } catch (refreshError) {
      selectBank(serverBank);
      renderOffline(refreshError);
    }
  } finally {
    saving = false;
    bankButtons.forEach((button) => { button.disabled = false; });
  }
}

bankButtons.forEach((button) => button.addEventListener("click", () => changeBank(button.dataset.bank)));
dom["retry-button"].addEventListener("click", () => refreshStatus().catch(() => {}));

selectBank(serverBank);
refreshStatus().catch(() => {});
pollTimer = setInterval(() => { if (!saving) refreshStatus().catch(() => {}); }, 2000);
window.addEventListener("beforeunload", () => clearInterval(pollTimer));
