// Usage panel: read-only totals from the local SQLite telemetry log.
import { getUsage } from "./api.js?v=19";

const $ = (id) => document.getElementById(id);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

function row(label, value) {
  const entry = el("div", "usage-row");
  entry.append(el("span", "usage-key", label));
  entry.append(el("span", "usage-value", value));
  return entry;
}

function money(value) {
  return `$${Number(value || 0).toFixed(4)}`;
}

function render(data) {
  const totals = $("usage-totals");
  const list = $("usage-list");
  const status = $("usage-status");
  if (!totals || !list || !status) return;

  totals.replaceChildren(
    row("Requests", String(data.total_requests || 0)),
    row("Input tokens", String(data.total_input_tokens || 0)),
    row("Output tokens", String(data.total_output_tokens || 0)),
    row("Estimated cost", money(data.total_cost_usd)),
    row("Average latency", `${Math.round(Number(data.avg_latency_ms) || 0)} ms`),
    row("Errors", String(data.error_count || 0)),
    row("Fallbacks", String(data.fallback_count || 0)),
    row("Cache hits", String(data.cache_hits || 0))
  );

  list.replaceChildren();
  const providers = data.providers || [];
  for (const provider of providers) {
    const card = el("div", "agent-action");
    card.append(el("strong", "agent-action-tool", provider.provider || "unknown"));
    card.append(el("span", "agent-action-risk", `${provider.requests || 0} requests`));
    card.append(
      el(
        "p",
        "agent-action-summary",
        `${provider.tokens || 0} tokens · ${money(provider.cost_usd)}`
      )
    );
    list.append(card);
  }
  if (!providers.length) {
    list.append(el("p", "agent-empty", "No usage recorded yet."));
  }

  status.textContent = data.budget_allowed === false
    ? `Budget limit: ${data.budget_message || "reached"}`
    : "Local estimates only. No paid limits are set.";
}

export async function loadUsage() {
  const status = $("usage-status");
  if (status) status.textContent = "Loading usage…";
  try {
    render(await getUsage());
  } catch (err) {
    if (status) status.textContent = err.message;
  }
}
