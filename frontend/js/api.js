// Thin wrapper around the Lailu backend.
const JSON_HEADERS = {
  "Content-Type": "application/json",
  Accept: "application/json"
};

async function request(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { ...JSON_HEADERS, ...(options.headers || {}) }
  });

  let data = null;
  try {
    data = await res.json();
  } catch (_) {}

  if (!res.ok) {
    const detail = data && data.detail
      ? (typeof data.detail === "string" ? data.detail : "Invalid request.")
      : `Request failed (${res.status}).`;
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }

  return data;
}

export function getHealth() {
  return request("/api/health", { method: "GET" });
}

export function getProviders() {
  return request("/api/ai/providers", { method: "GET" });
}

export function getUsage() {
  return request("/api/ai/usage", { method: "GET" });
}

export function getImageStatus() {
  return request("/api/images/status", { method: "GET" });
}

export function generateImage(prompt) {
  return request("/api/images/generate", {
    method: "POST",
    body: JSON.stringify({ prompt })
  });
}

export function sendChat({ message, mode, provider, model, conversationId, documentIds, persona, collabMode }) {
  const body = { message, mode };
  if (mode === "manual") {
    body.provider = provider;
    body.model = model;
  }
  if (conversationId) body.conversation_id = conversationId;
  if (Array.isArray(documentIds)) body.document_ids = documentIds;
  if (persona) body.persona = persona;
  if (collabMode) body.collab_mode = collabMode;

  return request("/api/chat", {
    method: "POST",
    body: JSON.stringify(body)
  });
}

export function getAgentTools() {
  return request("/api/agents/tools", { method: "GET" });
}

export function getAgentActions() {
  return request("/api/agents/actions", { method: "GET" });
}

export function proposeAgentAction({ tool, args = {}, summary } = {}) {
  const payload = { tool, arguments: args };
  if (summary) payload.summary = summary;
  return request("/api/agents/actions", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function approveAgentAction(id) {
  return request(`/api/agents/actions/${encodeURIComponent(id)}/approve`, { method: "POST" });
}

export function rejectAgentAction(id) {
  return request(`/api/agents/actions/${encodeURIComponent(id)}/reject`, { method: "POST" });
}

export function executeAgentAction(id) {
  return request(`/api/agents/actions/${encodeURIComponent(id)}/execute`, { method: "POST" });
}


// Conversation management
export function getConversations() {
  return request("/api/conversations", { method: "GET" });
}

export function getConversation(id) {
  return request(`/api/conversations/${encodeURIComponent(id)}`, {
    method: "GET"
  });
}

export function createConversation(title = "New conversation") {
  return request("/api/conversations", {
    method: "POST",
    body: JSON.stringify({ title })
  });
}

export function renameConversation(id, title) {
  return request(`/api/conversations/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify({ title })
  });
}

export function deleteConversation(id) {
  return request(`/api/conversations/${encodeURIComponent(id)}`, {
    method: "DELETE"
  });
}

// Long-term memory management
export function getMemories(category = null) {
  const query = category
    ? `?category=${encodeURIComponent(category)}`
    : "";
  return request(`/api/memories${query}`, { method: "GET" });
}

export function searchMemories(query) {
  return request(`/api/memories/search?q=${encodeURIComponent(query)}`, {
    method: "GET"
  });
}

export function createMemory(memory) {
  return request("/api/memories", {
    method: "POST",
    body: JSON.stringify(memory)
  });
}

export function createMemorySuggestion(category, content) {
  return request("/api/memories/suggestions", {
    method: "POST",
    body: JSON.stringify({ category, content })
  });
}

export function checkMemoryDuplicate(content) {
  return request("/api/memories/check-duplicate", {
    method: "POST",
    body: JSON.stringify({ content })
  });
}

export function updateMemory(id, updates) {
  return request(`/api/memories/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify(updates)
  });
}

export function deleteMemory(id) {
  return request(`/api/memories/${encodeURIComponent(id)}`, {
    method: "DELETE"
  });
}


// Document upload and retrieval
export function getDocuments() {
  return request("/api/documents", { method: "GET" });
}

export async function uploadDocument(file) {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch("/api/documents/upload", {
    method: "POST",
    body: form
  });
  let data = null;
  try {
    data = await res.json();
  } catch (_) {}
  if (!res.ok) {
    const detail = data && typeof data.detail === "string"
      ? data.detail
      : `Upload failed (${res.status}).`;
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }
  return data;
}

export function deleteDocument(id) {
  return request(`/api/documents/${encodeURIComponent(id)}`, {
    method: "DELETE"
  });
}


// Academy study workspace
export function getAcademyItems(kind = null) {
  const query = kind ? `?kind=${encodeURIComponent(kind)}` : "";
  return request(`/api/academy/items${query}`, { method: "GET" });
}

export function generateAcademyItem({ kind, documentIds, count, topic, mode, provider, model }) {
  const body = { kind, count, mode };
  if (Array.isArray(documentIds) && documentIds.length) body.document_ids = documentIds;
  if (topic) body.topic = topic;
  if (mode === "manual") {
    body.provider = provider;
    body.model = model;
  }
  return request("/api/academy/generate", {
    method: "POST",
    body: JSON.stringify(body)
  });
}

export function deleteAcademyItem(id) {
  return request(`/api/academy/items/${encodeURIComponent(id)}`, {
    method: "DELETE"
  });
}
