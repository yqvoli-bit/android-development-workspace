
function pickSoftVoice() {
  if (!("speechSynthesis" in window)) return null;
  const voices = window.speechSynthesis.getVoices() || [];
  const preferred = voices.find((v) =>
    /female|zira|aria|samantha|ava|priya|veena|natural|neural/i.test(v.name)
  );
  return preferred || voices.find((v) => /en/i.test(v.lang)) || voices[0] || null;
}

export function speakText(text) {
  if (!("speechSynthesis" in window) || !text) return;
  window.speechSynthesis.cancel();
  const clean = text.replace(/[🐾🩺⚖️🎨🔊🔇⏰]/g, "").trim();
  if (!clean) return;
  const utter = new SpeechSynthesisUtterance(clean);
  const voice = pickSoftVoice();
  if (voice) utter.voice = voice;
  utter.lang = (voice && voice.lang) || "en-IN";
  utter.rate = 1.22;
  utter.pitch = 1.24;
  utter.volume = 0.72;
  window.speechSynthesis.speak(utter);
}

export function stopSpeaking() {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}

// Chat view: rendering messages, paw-print typing loader, greetings, and copy actions.
const CAT_SVG = `<svg class="cat-avatar" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="30" fill="#232838"/><path d="M16 26 L13 10 L26 19 Z" fill="#f7f8fc"/><path d="M48 26 L51 10 L38 19 Z" fill="#f7f8fc"/><path d="M17 23 L16 14 L23 19 Z" fill="#f2b8c6"/><path d="M47 23 L48 14 L41 19 Z" fill="#f2b8c6"/><ellipse cx="32" cy="37" rx="20" ry="17" fill="#ffffff"/><ellipse cx="18" cy="40" rx="7" ry="6" fill="#ffffff"/><ellipse cx="46" cy="40" rx="7" ry="6" fill="#ffffff"/><ellipse cx="32" cy="47" rx="13" ry="8" fill="#f4f6fb"/><circle cx="24" cy="34" r="3.2" fill="#2b3142"/><circle cx="40" cy="34" r="3.2" fill="#2b3142"/><circle cx="25" cy="33" r="1.1" fill="#ffffff"/><circle cx="41" cy="33" r="1.1" fill="#ffffff"/><path d="M29.5 39.5 Q32 42 34.5 39.5 Z" fill="#f09ab0"/><path d="M32 41 L32 43.5 M28.5 43.5 Q32 46 35.5 43.5" stroke="#c89aa6" stroke-width="1.4" fill="none" stroke-linecap="round"/><path d="M13 38 L21 39 M12 42 L21 41.5 M51 38 L43 39 M52 42 L43 41.5" stroke="#d5dbe8" stroke-width="1.2" stroke-linecap="round"/></svg>`;

const messagesEl = document.getElementById("messages");
let messages = [];
let emptyEl = null;

function createCatAvatar(extraClass = "") {
  const wrap = document.createElement("span");
  wrap.className = `msg-cat-avatar ${extraClass}`.trim();

  const img = document.createElement("img");
  img.className = "cat-avatar cat-photo";
  img.src = "/assets/lailu.jpg?v=9";
  img.alt = "Lailu";
  img.onerror = () => {
    wrap.innerHTML = CAT_SVG;
  };
  wrap.appendChild(img);
  return wrap;
}

function getTimeGreeting() {
  const hour = new Date().getHours();
  if (hour >= 5 && hour < 12) return "Good morning — coffee first, or straight to work?";
  if (hour >= 12 && hour < 17) return "Good afternoon — what are we tackling today?";
  if (hour >= 17 && hour < 22) return "Good evening — ready to wrap things up or study?";
  return "Late-night session? I'm awake.";
}

function showEmpty() {
  emptyEl = document.createElement("div");
  emptyEl.className = "empty-state";

  const portrait = document.createElement("div");
  portrait.className = "welcome-cat";
  portrait.appendChild(createCatAvatar("welcome-avatar"));

  const heading = document.createElement("h2");
  heading.textContent = "Hi, I'm Lailu";

  const sub = document.createElement("p");
  sub.textContent = getTimeGreeting();

  emptyEl.append(portrait, heading, sub);
  messagesEl.appendChild(emptyEl);
}

function hideEmpty() {
  if (emptyEl) {
    emptyEl.remove();
    emptyEl = null;
  }
}

function buildMessage(role, text, {
  isDemo = false,
  isOffline = false,
  isError = false,
  provider = "",
  model = "",
  mode = "",
  taskCategory = "",
  taskConfidence = 0,
  selectionReason = "",
  capabilityScore = null,
  sourcesUsed = [],
  notices = []
} = {}) {
  const row = document.createElement("div");
  row.className = `msg ${role}${isError ? " error" : ""}`;

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;

  if (isOffline) {
    const tag = document.createElement("span");
    tag.className = "demo-tag";
    tag.textContent = "Offline assistant · local data only";
    bubble.appendChild(document.createElement("br"));
    bubble.appendChild(tag);
  } else if (isDemo) {
    const tag = document.createElement("span");
    tag.className = "demo-tag";
    tag.textContent = "Demo response";
    bubble.appendChild(document.createElement("br"));
    bubble.appendChild(tag);
  } else if (role === "assistant" && provider && model && !isError) {
    const meta = document.createElement("div");
    meta.className = "reply-meta";
    meta.textContent = `${provider} · ${model}${mode ? ` · ${mode}` : ""}`;
    bubble.appendChild(meta);

    if (taskCategory) {
      const routing = document.createElement("div");
      routing.className = "reply-meta";
      const confidence = Number.isFinite(taskConfidence)
        ? ` · task detection ${Math.round(taskConfidence * 100)}%`
        : "";
      const score = typeof capabilityScore === "number"
        ? ` · configured capability ${capabilityScore.toFixed(2)}`
        : "";
      routing.textContent = `Task: ${taskCategory}${confidence}${score}`;
      bubble.appendChild(routing);
    }

    if (selectionReason) {
      const reason = document.createElement("div");
      reason.className = "reply-meta";
      reason.textContent = selectionReason;
      bubble.appendChild(reason);
    }

    if (Array.isArray(notices) && notices.length) {
      for (const notice of notices) {
        const note = document.createElement("div");
        note.className = "reply-notice";
        note.setAttribute("role", "status");
        note.textContent = notice;
        bubble.appendChild(note);
      }
    }

    if (Array.isArray(sourcesUsed) && sourcesUsed.length) {
      const details = document.createElement("details");
      details.className = "memory-used reply-sources";
      const summary = document.createElement("summary");
      summary.textContent = `Sources cited (${sourcesUsed.length})`;
      details.appendChild(summary);

      const list = document.createElement("ul");
      for (const src of sourcesUsed) {
        const li = document.createElement("li");
        const title = document.createElement("strong");
        title.textContent = src.citation || src.filename || "Document";
        li.appendChild(title);
        if (src.excerpt) {
          const snippet = document.createElement("span");
          snippet.textContent = ` — "${src.excerpt.trim()}"`;
          li.appendChild(snippet);
        }
        list.appendChild(li);
      }
      details.appendChild(list);
      bubble.appendChild(details);
    }
  }

  if (role === "assistant" && !isError) {
    const actions = document.createElement("div");
    actions.className = "reply-actions";

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "reply-action-btn";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(text);
        copyBtn.textContent = "Copied ✓";
        setTimeout(() => { copyBtn.textContent = "Copy"; }, 1600);
      } catch (_) {
        copyBtn.textContent = "Copy failed";
        setTimeout(() => { copyBtn.textContent = "Copy"; }, 1600);
      }
    });

    const speakBtn = document.createElement("button");
    speakBtn.type = "button";
    speakBtn.className = "reply-action-btn";
    speakBtn.textContent = "🔊 Speak";
    speakBtn.addEventListener("click", () => speakText(text));
    actions.append(speakBtn, copyBtn);
    bubble.appendChild(actions);
    row.appendChild(createCatAvatar());
  }

  row.appendChild(bubble);
  return row;
}

export function addMessage(role, text, opts) {
  hideEmpty();
  const row = buildMessage(role, text, opts);
  messagesEl.appendChild(row);
  messages.push({ role, text });
  scrollToBottom();
  return row;
}

export function showTyping(statusText = "Lailu is thinking…") {
  hideEmpty();
  const row = document.createElement("div");
  row.className = "msg assistant";
  row.id = "typing-row";
  row.setAttribute("aria-label", statusText);

  const avatar = createCatAvatar("thinking-avatar");

  const bubble = document.createElement("div");
  bubble.className = "bubble paw-bubble";

  const paws = document.createElement("div");
  paws.className = "paw-loader";
  paws.innerHTML = "<span>🐾</span><span>🐾</span><span>🐾</span>";

  const caption = document.createElement("div");
  caption.className = "paw-status";
  caption.textContent = statusText;

  bubble.append(paws, caption);
  row.append(avatar, bubble);
  messagesEl.appendChild(row);
  scrollToBottom();
}

export function hideTyping() {
  const el = document.getElementById("typing-row");
  if (el) el.remove();
}

export function clearChat() {
  messages = [];
  messagesEl.replaceChildren();
  showEmpty();
}

export function scrollToBottom() {
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

export function initChat() {
  clearChat();
}

export function loadMessages(savedMessages = []) {
  clearChat();
  for (const message of savedMessages) {
    addMessage(message.role, message.content, {
      provider: message.provider || "",
      model: message.model || ""
    });
  }
}
