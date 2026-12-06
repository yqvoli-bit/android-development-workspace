import {
  getHealth,
  sendChat,
  getConversations,
  getConversation,
  renameConversation,
  deleteConversation,
  getDocuments,
  uploadDocument,
  deleteDocument
} from "./api.js?v=19";

import {
  addMessage,
  showTyping,
  hideTyping,
  clearChat,
  loadMessages,
  initChat
} from "./chat.js?v=18";

import { getSelection, initSelectors } from "./selectors.js";

import { loadMemories } from "./memories.js";
import { loadUsage } from "./usage.js?v=1";
import { initImages, loadImages } from "./images.js?v=1";
import { loadAcademy } from "./academy.js?v=17";
const $ = (id) => document.getElementById(id);

const sidebar = $("sidebar");
const scrim = $("scrim");
const menuBtn = $("menu-btn");
const composer = $("composer");
const input = $("input");
const sendBtn = $("send-btn");
const statusEl = $("status");
const statusText = $("status-text");
const historyEl = document.querySelector(".history");

let busy = false;
let currentConversationId = null;
const memoryNavBtn = $("memory-nav-btn");
const memoryView = $("memory-view");
const academyNavBtn = $("academy-nav-btn");
const academyView = $("academy-view");
const messagesView = $("messages");
const selectorBar = document.querySelector(".selector-bar");
const personaBar = $("persona-bar");
const workflowSelect = $("workflow-select");
const usageView = $("usage-view");
const usageNavBtn = $("usage-nav-btn");
const imageView = $("image-view");
const imageNavBtn = $("image-nav-btn");
let activePersona = localStorage.getItem("lailu_persona") || "companion";
const sourcesBar = $("sources-bar");
const docFileInput = $("doc-file-input");
const sourcesStatus = $("sources-status");
const sourcesList = $("sources-list");
let uploadedDocs = [];
let activeDocIds = new Set();
let chatDocIds = new Set();

function showChatView() {
  memoryView.hidden = true;
  academyView.hidden = true;
  usageView.hidden = true;
  imageView.hidden = true;
  messagesView.hidden = false;
  selectorBar.hidden = false;
  if (personaBar) personaBar.hidden = false;
  sourcesBar.hidden = !uploadedDocs.length;
  composer.hidden = false;
}

async function showMemoryView() {
  memoryView.hidden = false;
  academyView.hidden = true;
  usageView.hidden = true;
  imageView.hidden = true;
  messagesView.hidden = true;
  selectorBar.hidden = true;
  if (personaBar) personaBar.hidden = true;
  sourcesBar.hidden = true;
  composer.hidden = true;

  try {
    await loadMemories();
  } catch (error) {
    console.error("Could not load memories:", error);
  }

  setSidebar(false);
}

memoryNavBtn.addEventListener("click", showMemoryView);

async function showAcademyView() {
  academyView.hidden = false;
  memoryView.hidden = true;
  usageView.hidden = true;
  imageView.hidden = true;
  messagesView.hidden = true;
  selectorBar.hidden = true;
  if (personaBar) personaBar.hidden = true;
  sourcesBar.hidden = true;
  composer.hidden = true;

  try {
    await loadAcademy();
  } catch (error) {
    console.error("Could not load academy:", error);
  }

  setSidebar(false);
}

academyNavBtn.addEventListener("click", showAcademyView);

async function showUsageView() {
  usageView.hidden = false;
  academyView.hidden = true;
  memoryView.hidden = true;
  imageView.hidden = true;
  messagesView.hidden = true;
  selectorBar.hidden = true;
  if (personaBar) personaBar.hidden = true;
  sourcesBar.hidden = true;
  composer.hidden = true;

  try {
    await loadUsage();
  } catch (error) {
    console.error("Could not load usage:", error);
  }

  setSidebar(false);
}

usageNavBtn.addEventListener("click", showUsageView);

async function showImageView() {
  imageView.hidden = false;
  usageView.hidden = true;
  academyView.hidden = true;
  memoryView.hidden = true;
  messagesView.hidden = true;
  selectorBar.hidden = true;
  if (personaBar) personaBar.hidden = true;
  sourcesBar.hidden = true;
  composer.hidden = true;

  try {
    await loadImages();
  } catch (error) {
    console.error("Could not load images:", error);
  }

  setSidebar(false);
}

imageNavBtn.addEventListener("click", showImageView);

$("new-chat-btn").addEventListener("click", showChatView);
historyEl.addEventListener("click", showChatView);

// ---------- Sidebar ----------

function setSidebar(open) {
  sidebar.classList.toggle("open", open);
  scrim.hidden = !open;
  menuBtn.setAttribute("aria-expanded", String(open));
}

menuBtn.addEventListener("click", () => setSidebar(true));
$("sidebar-close").addEventListener("click", () => setSidebar(false));
scrim.addEventListener("click", () => setSidebar(false));

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") setSidebar(false);
});

// ---------- Conversation history ----------

async function refreshConversations() {
  const data = await getConversations();
  const conversations = data.conversations || [];

  historyEl.replaceChildren();

  if (!conversations.length) {
    const empty = document.createElement("p");
    empty.className = "history-empty";
    empty.textContent = "No saved conversations yet.";
    historyEl.appendChild(empty);
    return;
  }

  const list = document.createElement("div");
  list.className = "history-list";

  for (const conversation of conversations) {
    const item = document.createElement("div");
    item.className = "history-item";

    if (conversation.id === currentConversationId) {
      item.classList.add("active");
    }

    const openButton = document.createElement("button");
    openButton.type = "button";
    openButton.className = "history-title";
    openButton.textContent = conversation.title;
    openButton.title = conversation.title;

    openButton.addEventListener("click", () => {
      openConversation(conversation.id);
    });

    const renameButton = document.createElement("button");
    renameButton.type = "button";
    renameButton.className = "history-action";
    renameButton.textContent = "✎";
    renameButton.title = "Rename conversation";
    renameButton.setAttribute("aria-label", "Rename conversation");

    renameButton.addEventListener("click", async () => {
      const title = window.prompt(
        "Enter a new conversation title:",
        conversation.title
      );

      if (title === null || !title.trim()) return;

      try {
        await renameConversation(conversation.id, title.trim());
        await refreshConversations();
      } catch (err) {
        window.alert("Could not rename conversation: " + err.message);
      }
    });

    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.className = "history-action";
    deleteButton.textContent = "×";
    deleteButton.title = "Delete conversation";
    deleteButton.setAttribute("aria-label", "Delete conversation");

    deleteButton.addEventListener("click", async () => {
      if (!window.confirm("Delete this conversation permanently?")) return;

      try {
        await deleteConversation(conversation.id);

        if (currentConversationId === conversation.id) {
          currentConversationId = null;
          clearChat();
        }

        await refreshConversations();
      } catch (err) {
        window.alert("Could not delete conversation: " + err.message);
      }
    });

    item.append(openButton, renameButton, deleteButton);
    list.appendChild(item);
  }

  historyEl.appendChild(list);
}

async function openConversation(id) {
  if (busy) return;

  try {
    const conversation = await getConversation(id);

    currentConversationId = conversation.id;
    loadMessages(conversation.messages || []);

    await refreshConversations();
    setSidebar(false);
  } catch (err) {
    window.alert("Could not open conversation: " + err.message);
  }
}

// ---------- New conversation ----------

function newConversation() {
  if (busy) return;

  currentConversationId = null;
  clearChat();
  input.value = "";
  resizeInput();
  input.focus();

  refreshConversations().catch(() => {});
  setSidebar(false);
}

$("new-chat-btn").addEventListener("click", newConversation);
$("new-chat-top").addEventListener("click", newConversation);


// ---------- Uploaded documents ----------
function renderDocuments() {
  sourcesList.replaceChildren();
  if (!uploadedDocs.length) {
    sourcesStatus.textContent = "";
    sourcesBar.hidden = true;
    return;
  }
  if (!composer.hidden) sourcesBar.hidden = false;
  const activeCount = uploadedDocs.filter((d) => activeDocIds.has(d.id)).length;
  sourcesStatus.textContent = `${activeCount} of ${uploadedDocs.length} doc(s) active`;

  for (const doc of uploadedDocs) {
    const chip = document.createElement("div");
    chip.className = "source-chip" + (activeDocIds.has(doc.id) ? " active" : "");

    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.className = "source-chip-toggle";
    const meta = doc.page_count > 1 ? ` (${doc.page_count}p)` : "";
    toggleBtn.textContent = `${doc.filename}${meta}`;
    toggleBtn.title = activeDocIds.has(doc.id)
      ? "Included in chat search (tap to mute)"
      : "Muted (tap to include in chat search)";
    toggleBtn.addEventListener("click", () => {
      if (activeDocIds.has(doc.id)) {
        activeDocIds.delete(doc.id);
      } else {
        activeDocIds.add(doc.id);
      }
      renderDocuments();
    });

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "source-chip-remove";
    delBtn.textContent = "×";
    delBtn.title = `Delete ${doc.filename}`;
    delBtn.setAttribute("aria-label", `Delete ${doc.filename}`);
    delBtn.addEventListener("click", async () => {
      if (!window.confirm(`Remove "${doc.filename}" from Lailu?`)) return;
      try {
        await deleteDocument(doc.id);
        activeDocIds.delete(doc.id);
        await refreshDocuments();
      } catch (err) {
        sourcesStatus.textContent = err.message;
      }
    });

    chip.append(toggleBtn, delBtn);
    sourcesList.appendChild(chip);
  }
}

async function refreshDocuments(selectNewest = false) {
  try {
    const data = await getDocuments();
    const prevIds = new Set(uploadedDocs.map((d) => d.id));
    const allDocs = data.documents || [];
  uploadedDocs = allDocs.filter((d) => chatDocIds.has(d.id));
    for (const doc of uploadedDocs) {
      if (!prevIds.has(doc.id) || selectNewest) {
        activeDocIds.add(doc.id);
      }
    }
    renderDocuments();
  } catch (err) {
    console.error("Could not load documents:", err);
  }
}

docFileInput.addEventListener("change", async () => {
  const files = Array.from(docFileInput.files || []);
  if (!files.length) return;
  sourcesBar.hidden = false;
  for (let i = 0; i < files.length; i++) {
    const file = files[i];
    sourcesStatus.textContent = `Uploading ${file.name} (${i + 1}/${files.length})…`;
    try {
      const res = await uploadDocument(file);
      if (res && res.document && res.document.id) {
        chatDocIds.add(res.document.id);
        activeDocIds.add(res.document.id);
      }
    } catch (err) {
      sourcesStatus.textContent = `${file.name}: ${err.message}`;
    }
  }
  await refreshDocuments();
  docFileInput.value = "";
});

// ---------- Composer ----------

function resizeInput() {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 160) + "px";
}

input.addEventListener("input", resizeInput);

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    composer.requestSubmit();
  }
});

function setBusy(state) {
  busy = state;
  sendBtn.disabled = state;
  input.disabled = state;
}

composer.addEventListener("submit", async (e) => {
  e.preventDefault();

  const text = input.value.trim();
  if (!text || busy) return;

  const selection = getSelection();

  addMessage("user", text);
  if (tryAssistantAction(text)) return;
  input.value = "";
  resizeInput();

  setBusy(true);
  showTyping(activeDocIds.size ? "Lailu is reading your notes…" : "Lailu is thinking…");

  try {
    const data = await sendChat({
      message: text,
      mode: selection.mode,
      provider: selection.provider,
      model: selection.model,
      conversationId: currentConversationId,
      documentIds: uploadedDocs.length ? Array.from(activeDocIds) : null,
      persona: activePersona,
      collabMode: workflowSelect ? workflowSelect.value : "normal"
    });

    if (data.conversation_id) {
      currentConversationId = data.conversation_id;
    }

    hideTyping();

    addMessage("assistant", data.reply, {
      isDemo: data.is_demo,
      isOffline: data.is_offline,
      provider: data.provider,
      model: data.model,
      mode: data.mode,
      taskCategory: data.task_category,
      taskConfidence: data.task_confidence,
      selectionReason: data.selection_reason,
      notices: Array.isArray(data.notices) ? data.notices : [],
      capabilityScore: data.capability_score,
      sourcesUsed: data.sources_used || []
    });
    if (voiceReplyEnabled && data.reply) speakText(data.reply);

    await refreshConversations();
  } catch (err) {
    hideTyping();

    const prefix = err.status === undefined
      ? "Sorry, I couldn't reach the Lailu backend."
      : "Sorry, that didn't work.";

    addMessage("assistant", `${prefix} ${err.message}`, {
      isError: true
    });

    refreshConversations().catch(() => {});
  } finally {
    setBusy(false);
    input.focus();
  }
});

// ---------- Backend health ----------

async function checkHealth() {
  try {
    const health = await getHealth();
    statusEl.className = "status ok";
    statusText.textContent = `Backend online · v${health.version}`;
  } catch (_) {
    statusEl.className = "status err";
    statusText.textContent = "Backend offline";
  }
}


// ---------- Theme toggle & Tap-to-Pet Easter Egg ----------
const themeToggleBtn = $("theme-toggle-btn");

function applyTheme(theme) {
  if (theme === "royal") {
    document.documentElement.dataset.theme = "royal";
    if (themeToggleBtn) themeToggleBtn.textContent = "Theme: Royal Velvet ✦";
  } else {
    delete document.documentElement.dataset.theme;
    if (themeToggleBtn) themeToggleBtn.textContent = "Theme: Dark Slate";
  }
  localStorage.setItem("lailu_theme", theme);
}

function initTheme() {
  const saved = localStorage.getItem("lailu_theme") || "royal";
  applyTheme(saved);
  if (themeToggleBtn) {
    themeToggleBtn.addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "royal" ? "slate" : "royal";
      applyTheme(next);
    });
  }
}

const headerCat = $("header-cat");
if (headerCat) {
  const purrLines = [
    "Purr… ready when you are 🐾",
    "Head pats received ✦",
    "Lailu approves this session 🐾"
  ];
  let purrIdx = 0;
  headerCat.addEventListener("click", () => {
    if (navigator.vibrate) navigator.vibrate([20, 30, 20]);
    const existing = document.querySelector(".purr-toast");
    if (existing) existing.remove();
    const toast = document.createElement("div");
    toast.className = "purr-toast";
    toast.textContent = purrLines[purrIdx++ % purrLines.length];
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 1800);
  });
}


function initPersonas() {
  if (!personaBar) return;
  const pills = personaBar.querySelectorAll(".persona-pill");
  const sync = () => {
    pills.forEach((p) => p.classList.toggle("active", p.dataset.persona === activePersona));
  };
  pills.forEach((pill) => {
    pill.addEventListener("click", () => {
      activePersona = pill.dataset.persona;
      localStorage.setItem("lailu_persona", activePersona);
      sync();
    });
  });
  sync();
}


function initVoiceInput() {
  const micBtn = $("mic-btn");
  if (!micBtn) return;
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    micBtn.hidden = true;
    return;
  }
  const recognition = new SpeechRec();
  recognition.lang = "en-IN";
  recognition.interimResults = false;
  recognition.continuous = true;

  let wakeMode = false;

  function updateMicUi() {
    micBtn.classList.toggle("listening", wakeMode);
    micBtn.title = wakeMode ? "Listening for 'Hey Lailu' (tap to stop)" : "Tap for 'Hey Lailu' voice mode";
    micBtn.textContent = wakeMode ? "👂" : "🎤";
  }

  recognition.addEventListener("start", () => {
    updateMicUi();
  });

  recognition.addEventListener("end", () => {
    if (wakeMode) {
      try { recognition.start(); } catch (_) {}
    } else {
      updateMicUi();
    }
  });

  recognition.addEventListener("result", (event) => {
    const latest = event.results[event.results.length - 1];
    const spoken = (latest && latest[0] && latest[0].transcript || "").trim();
    if (!spoken) return;

    const wakeMatch = spoken.match(/^(?:hey|hi|ok|okay)\s+lailu[,\s:]*(.*)$/i);
    if (wakeMatch) {
      const command = (wakeMatch[1] || "").trim();
      if (command) {
        input.value = command;
        resizeInput();
        composer.requestSubmit();
      } else {
        speakText("Yes? I am listening.");
      }
      return;
    }

    input.value = input.value ? `${input.value} ${spoken}` : spoken;
    resizeInput();
    input.focus();
  });

  micBtn.addEventListener("click", () => {
    wakeMode = !wakeMode;
    updateMicUi();
    if (wakeMode) {
      try { recognition.start(); } catch (_) {}
    } else {
      try { recognition.stop(); } catch (_) {}
    }
  });
}


// ---------- Phase 13: Two-Way Voice & Assistant Actions ----------
let voiceReplyEnabled = localStorage.getItem("lailu_voice_reply") === "1";
const voiceReplyBtn = $("voice-reply-btn");

function syncVoiceBtn() {
  if (!voiceReplyBtn) return;
  voiceReplyBtn.textContent = voiceReplyEnabled ? "🔊" : "🔇";
  voiceReplyBtn.classList.toggle("active", voiceReplyEnabled);
}

if (voiceReplyBtn) {
  syncVoiceBtn();
  voiceReplyBtn.addEventListener("click", () => {
    voiceReplyEnabled = !voiceReplyEnabled;
    localStorage.setItem("lailu_voice_reply", voiceReplyEnabled ? "1" : "0");
    if (!voiceReplyEnabled) stopSpeaking();
    syncVoiceBtn();
  });
}

function playChime() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [0, 0.25, 0.5].forEach((delay) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = 880;
      gain.gain.value = 0.15;
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + delay);
      osc.stop(ctx.currentTime + delay + 0.18);
    });
  } catch (_) {}
}


const alarmsBar = $("alarms-bar");
const activeSchedules = [];

function renderSchedules() {
  if (!alarmsBar) return;
  alarmsBar.replaceChildren();
  if (!activeSchedules.length) {
    alarmsBar.hidden = true;
    return;
  }
  alarmsBar.hidden = false;
  activeSchedules.forEach((sched, idx) => {
    const chip = document.createElement("span");
    chip.className = "alarm-chip";

    const label = document.createElement("span");
    label.textContent = `${sched.type === "alarm" ? "⏰ Alarm" : "⏳ Timer"}: ${sched.label}`;

    const cancelBtn = document.createElement("button");
    cancelBtn.type = "button";
    cancelBtn.textContent = "×";
    cancelBtn.title = "Cancel";
    cancelBtn.addEventListener("click", () => {
      clearTimeout(sched.timeoutId);
      activeSchedules.splice(idx, 1);
      renderSchedules();
    });

    chip.append(label, cancelBtn);
    alarmsBar.appendChild(chip);
  });
}

function addSchedule(type, label, delayMs, onFireText) {
  const entry = { type, label, timeoutId: null };
  entry.timeoutId = setTimeout(() => {
    const pos = activeSchedules.indexOf(entry);
    if (pos !== -1) activeSchedules.splice(pos, 1);
    renderSchedules();
    playChime();
    addMessage("assistant", onFireText);
    speakText(onFireText);
  }, delayMs);
  activeSchedules.push(entry);
  renderSchedules();
}

function tryAssistantAction(text) {
  const lower = text.trim().toLowerCase();

  // Check active alarms & timers or other assistant capabilities
  if (/^(check|list|show|my)\s+(alarms?|timers?)$/i.test(lower) || /what\s+alarms?\s+do\s+i\s+have/i.test(lower)) {
    const summary = activeSchedules.length
      ? "Active right now: " + activeSchedules.map((s) => `${s.type} for ${s.label}`).join(", ") + "."
      : "No active alarms or timers set right now.";
    addMessage("assistant", summary);
    if (voiceReplyEnabled) speakText(summary);
    return true;
  }

  if (/^(cancel|clear|stop)\s+(all\s+)?(alarms?|timers?)$/i.test(lower)) {
    activeSchedules.forEach((s) => clearTimeout(s.timeoutId));
    activeSchedules.length = 0;
    renderSchedules();
    const msg = "Cleared all active alarms and timers.";
    addMessage("assistant", msg);
    if (voiceReplyEnabled) speakText(msg);
    return true;
  }

  if (/what\s+(can\s+you\s+do|features|works)/i.test(lower)) {
    const msg = "I can chat in Companion, MBBS, Lawyer, or Hobbies mode, read photos with Vision, summarize links or YouTube videos, generate Academy flashcards and MCQs, speak back with 🔊, set alarms and timers, dial numbers, and open Maps.";
    addMessage("assistant", msg);
    if (voiceReplyEnabled) speakText(msg);
    return true;
  }

  // 1. Call a phone number
  const callMatch = text.match(/^(?:call|dial)\s+([+\d][\d\s-]{4,})$/i);
  if (callMatch) {
    const num = callMatch[1].replace(/\s+/g, "");
    window.location.href = `tel:${num}`;
    const msg = `Opening your phone dialer to call ${num}.`;
    addMessage("assistant", msg);
    if (voiceReplyEnabled) speakText(msg);
    return true;
  }

  // 2. Set a countdown timer
  const timerMatch = lower.match(/set\s+(?:a\s+)?timer\s+(?:for\s+)?(\d+)\s*(sec|second|seconds|min|minute|minutes|hr|hour|hours)/i);
  if (timerMatch) {
    const val = parseInt(timerMatch[1], 10);
    const unit = timerMatch[2];
    const ms = unit.startsWith("h") ? val * 3600000 : unit.startsWith("m") ? val * 60000 : val * 1000;
    const label = `${val} ${unit}`;
    const msg = `Timer set for ${label}. Keep Lailu open and I'll chime when time is up.`;
    addMessage("assistant", msg);
    if (voiceReplyEnabled) speakText(msg);
    addSchedule("timer", label, ms, `⏰ Time's up! Your ${label} timer has finished.`);
    return true;
  }

  // 3. Set an alarm in Android's built-in Clock app
  const alarmMatch = lower.match(/set\s+(?:an\s+)?alarm\s+(?:for\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?/i);
  if (alarmMatch) {
    let hr = parseInt(alarmMatch[1], 10);
    const min = parseInt(alarmMatch[2] || "0", 10);
    const ampm = (alarmMatch[3] || "").toLowerCase();
    if (ampm === "pm" && hr < 12) hr += 12;
    if (ampm === "am" && hr === 12) hr = 0;

    const pad = (n) => String(n).padStart(2, "0");
    const label = `${pad(hr)}:${pad(min)}`;
    const intentUrl =
      `intent:#Intent;action=android.intent.action.SET_ALARM;` +
      `i.android.intent.extra.alarm.HOUR=${hr};` +
      `i.android.intent.extra.alarm.MINUTES=${min};` +
      `S.android.intent.extra.alarm.MESSAGE=Lailu;end`;

    window.location.href = intentUrl;
    const msg = `Opening your phone's Clock app to set an alarm for ${label}. Confirm it in the Clock app so it rings natively.`;
    addMessage("assistant", msg);
    if (voiceReplyEnabled) speakText(msg);
    return true;
  }

  // 4. Open Google Maps / Navigation
  const mapMatch = text.match(/^(?:open maps|navigate to|directions to)\s+(.+)$/i);
  if (mapMatch) {
    const place = mapMatch[1].trim();
    window.open(`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(place)}`, "_blank");
    const msg = `Opening Google Maps for ${place}.`;
    addMessage("assistant", msg);
    if (voiceReplyEnabled) speakText(msg);
    return true;
  }

  return false;
}

// ---------- Boot ----------

async function boot() {
  initTheme();
  initPersonas();
  initVoiceInput();
  initChat();
  initSelectors();
  initImages();

  await checkHealth();
  await refreshDocuments();

  try {
    const data = await getConversations();
    const conversations = data.conversations || [];

    await refreshConversations();

    if (conversations.length) {
      await openConversation(conversations[0].id);
    }
  } catch (err) {
    console.error("Could not restore conversation history:", err);
  }
}

boot();
setInterval(checkHealth, 30000);
