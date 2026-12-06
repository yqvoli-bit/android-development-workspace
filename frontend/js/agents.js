// Approval-gated agent panel: review pending actions and run safe read tools.
import {
  approveAgentAction,
  executeAgentAction,
  getAgentActions,
  getAgentTools,
  proposeAgentAction,
  rejectAgentAction
} from "./api.js";

const panel = document.getElementById("agent-panel");
const statusEl = document.getElementById("agent-panel-status");
const toolsEl = document.getElementById("agent-tools");
const actionsEl = document.getElementById("agent-actions");
const navBtn = document.getElementById("agent-nav-btn");

function setStatus(text) {
  if (statusEl) statusEl.textContent = text;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

// Persistent "last run" block: refresh() rewrites the pending count, so results need their own place.
const lastRunEl = el("div", "agent-last-run", "");
lastRunEl.setAttribute("role", "status");
if (statusEl && statusEl.parentNode) {
  statusEl.parentNode.insertBefore(lastRunEl, statusEl.nextSibling);
}

function parseJsonObject(text) {
  if (typeof text !== "string") return text;
  const trimmed = text.trim();
  if (trimmed[0] !== "{" && trimmed[0] !== "[") return null;
  try {
    return JSON.parse(trimmed);
  } catch {
    return null;
  }
}

function renderValue(value) {
  if (value == null) return "—";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function setLastRun(title, output) {
  lastRunEl.replaceChildren(el("p", "agent-last-run-title", title));
  const data = parseJsonObject(output);
  if (data && typeof data === "object" && !Array.isArray(data)) {
    const fields = el("dl", "agent-last-run-fields");
    for (const [key, value] of Object.entries(data)) {
      const row = el("div", "agent-last-run-row");
      row.append(el("dt", "agent-last-run-key", key));
      row.append(el("dd", "agent-last-run-value", renderValue(value)));
      fields.append(row);
    }
    lastRunEl.append(fields);
    return;
  }
  lastRunEl.append(el("pre", "agent-last-run-raw", output == null ? "done" : renderValue(output)));
}

function setLastRunError(text) {
  lastRunEl.replaceChildren(el("p", "agent-last-run-title", text));
}

async function runAction(id) {
  try {
    const action = await executeAgentAction(id);
    const result = action ? action.result : null;
    const output = result && Object.prototype.hasOwnProperty.call(result, "output")
      ? result.output
      : result;
    const name = (action && (action.tool_name || action.tool)) || "action";
    setLastRun(`Executed ${name}`, output);
  } catch (err) {
    setLastRunError(`Execution failed: ${err.message}`);
  }
  await refresh();
}

function renderActions(actions) {
  if (!actionsEl) return;
  actionsEl.replaceChildren();
  if (!actions.length) {
    actionsEl.append(el("p", "agent-empty", "No actions waiting for approval."));
    return;
  }
  for (const action of actions) {
    const toolName = action.tool_name || action.tool || "unknown tool";
    const summary = action.action_summary || action.summary;
    const row = el("div", "agent-action");
    row.append(el("strong", "agent-action-tool", toolName));
    row.append(el("span", "agent-action-risk", action.risk_level));
    if (summary) row.append(el("p", "agent-action-summary", summary));

    const approve = el("button", "agent-action-btn", "Approve");
    approve.type = "button";
    approve.addEventListener("click", async () => {
      try {
        await approveAgentAction(action.id);
        await runAction(action.id);
      } catch (err) {
        setLastRunError(err.message);
      }
    });

    const reject = el("button", "agent-action-btn", "Reject");
    reject.type = "button";
    reject.addEventListener("click", async () => {
      try {
        await rejectAgentAction(action.id);
        await refresh();
      } catch (err) {
        setLastRunError(err.message);
      }
    });

    row.append(approve, reject);
    actionsEl.append(row);
  }
}

function renderTools(tools) {
  if (!toolsEl) return;
  toolsEl.replaceChildren();
  for (const tool of tools) {
    const row = el("div", "agent-tool");
    row.append(el("strong", "agent-tool-name", tool.name));
    row.append(el("span", "agent-tool-risk", tool.risk_level));
    if (tool.description) row.append(el("p", "agent-tool-desc", tool.description));

    if (tool.risk_level === "read") {
      const run = el("button", "agent-tool-btn", "Run");
      run.type = "button";
      run.addEventListener("click", async () => {
        try {
          const action = await proposeAgentAction({ tool: tool.name, args: {} });
          await runAction(action.id);
        } catch (err) {
          setLastRunError(err.message);
        }
      });
      row.append(run);
    }
    toolsEl.append(row);
  }
}

async function refresh() {
  try {
    const [tools, actions] = await Promise.all([getAgentTools(), getAgentActions()]);
    renderTools(tools.tools || []);
    renderActions(actions.actions || []);
    setStatus(`${(actions.actions || []).length} pending`);
  } catch (err) {
    setStatus(err.message);
  }
}

if (navBtn && panel) {
  navBtn.addEventListener("click", () => {
    panel.hidden = !panel.hidden;
    if (!panel.hidden) refresh();
  });
  refresh();
}
