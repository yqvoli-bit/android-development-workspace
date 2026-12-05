// Provider and model selection: populates the selectors from the backend and
// tracks the current choice. The backend is the only source of truth, so
// unconfigured providers are disabled here rather than trusted blindly.
import { getProviders } from "./api.js";

const $ = (id) => document.getElementById(id);
const modeSel = $("mode-select");
const providerSel = $("provider-select");
const modelSel = $("model-select");
const selectorBar = $("selector-bar");
const availabilityEl = $("availability");
const guidanceEl = $("routing-guidance");

let providers = [];
let loaded = false;

export function getSelection() {
  return {
    mode: modeSel.value,
    provider: providerSel.value || null,
    model: modelSel.value || null,
  };
}

export function isManual() {
  return modeSel.value === "manual";
}

function fillModels(providerId) {
  modelSel.replaceChildren();
  const p = providers.find((x) => x.id === providerId);
  const models = p && p.available ? p.models : [];
  if (!models.length) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = p ? "No models available" : "Select a provider";
    modelSel.appendChild(opt);
    modelSel.disabled = true;
    return;
  }
  for (const m of models) {
    const opt = document.createElement("option");
    opt.value = m;
    opt.textContent = m;
    modelSel.appendChild(opt);
  }
  modelSel.disabled = false;
}

function fillProviders() {
  providerSel.replaceChildren();
  for (const p of providers) {
    const opt = document.createElement("option");
    opt.value = p.id;
    opt.textContent = p.available ? p.name : `${p.name} (not configured)`;
    opt.disabled = !p.available;
    providerSel.appendChild(opt);
  }
  const firstAvailable = providers.find((p) => p.available);
  if (firstAvailable) providerSel.value = firstAvailable.id;
  fillModels(providerSel.value);
}

function updateAvailability() {
  const usable = providers.filter((p) => p.available).length;
  availabilityEl.className = "availability " + (usable ? "ok" : "err");
  if (!loaded) {
    availabilityEl.textContent = "Checking providers…";
  } else if (!usable) {
    availabilityEl.textContent = "No AI provider configured. Replies are demo responses.";
  } else {
    availabilityEl.textContent = `${usable} of ${providers.length} provider${providers.length === 1 ? "" : "s"} ready`;
  }
}

function updateRoutingGuidance() {
  if (isManual()) {
    guidanceEl.textContent =
      "Manual mode: your selected provider and model will be used. Automatic fallback is disabled.";
  } else {
    guidanceEl.textContent =
      "Automatic mode: Lailu detects the task and selects from configured models. Configured capability profiles guide ranking; unknown scores use provider priority and model order.";
  }
}

function applyMode() {
  const manual = isManual();
  selectorBar.classList.toggle("manual", manual);
  providerSel.disabled = !manual;
  modelSel.disabled = !manual || modelSel.options.length === 0 || modelSel.options[0].value === "";
  updateRoutingGuidance();
}

export async function refreshProviders() {
  try {
    const data = await getProviders();
    providers = data.providers || [];
    loaded = true;
  } catch (_) {
    providers = [];
    loaded = true;
    availabilityEl.className = "availability err";
    availabilityEl.textContent = "Could not load providers.";
    fillProviders();
    applyMode();
    return;
  }
  fillProviders();
  applyMode();
  updateAvailability();
}

export function initSelectors() {
  modeSel.addEventListener("change", applyMode);
  providerSel.addEventListener("change", () => {
    fillModels(providerSel.value);
    applyMode();
  });
  refreshProviders();
}
