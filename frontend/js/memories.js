import {
  getMemories,
  createMemory,
  checkMemoryDuplicate,
  updateMemory,
  deleteMemory
} from "./api.js";

const $ = (id) => document.getElementById(id);

let memories = [];
let activeCategory = "all";
let searchQuery = "";
let controlsInitialized = false;

const categories = [
  "all", "personal", "preference", "goal", "project", "other"
];

function makeButton(label, action, className = "") {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  if (className) button.className = className;
  button.addEventListener("click", action);
  return button;
}

function isExpired(memory) {
  return Boolean(
    memory.expires_at &&
    new Date(memory.expires_at).getTime() <= Date.now()
  );
}

function initMemoryControls() {
  if (controlsInitialized) return;
  controlsInitialized = true;

  const filters = $("memory-filters");
  const search = $("memory-search");

  if (filters) {
    for (const category of categories) {
      const button = makeButton(
        category.charAt(0).toUpperCase() + category.slice(1),
        () => {
          activeCategory = category;
          renderMemories();
        }
      );
      button.dataset.category = category;
      filters.appendChild(button);
    }
  }

  if (search) {
    search.addEventListener("input", () => {
      searchQuery = search.value.trim().toLocaleLowerCase();
      renderMemories();
    });
  }

  initAddMemoryForm();
}

export async function loadMemories() {
  initMemoryControls();

  try {
    const data = await getMemories();
    memories = data.memories || [];
    renderMemories();
  } catch (error) {
    console.error("Memory loading failed:", error);
    const container = $("memory-list");
    if (container) {
      container.textContent = "Could not load memories. Please try again.";
    }
  }
}

function initAddMemoryForm() {
  const button = $("add-memory-btn");
  if (!button || button.dataset.ready) return;

  button.dataset.ready = "true";

  button.addEventListener("click", async () => {
    const content = window.prompt("What should Lailu remember?");
    if (!content || !content.trim()) return;

    const category = window.prompt(
      "Category: personal, preference, goal, project, other",
      "personal"
    );

    const allowed = ["personal", "preference", "goal", "project", "other"];
    const selected = (category || "personal").toLowerCase().trim();

    if (!allowed.includes(selected)) {
      window.alert("Please enter a valid category.");
      return;
    }

    try {
      const duplicateResult = await checkMemoryDuplicate(content.trim());
      const duplicate = duplicateResult.duplicate;

      if (duplicate) {
        const proceed = window.confirm(
          `This looks similar to an existing memory:\n\n"${duplicate.content}"\n\nSimilarity: ${Math.round(duplicate.similarity * 100)}%\n\nSave it anyway?`
        );
        if (!proceed) return;
      }

      const approved = window.confirm(
        "Save this as an approved long-term memory? Only approved memories can be used in AI responses."
      );
      if (!approved) return;

      const expiryInput = window.prompt(
        "Optional expiry date (YYYY-MM-DD). Leave blank for no expiry:",
        ""
      );

      let expiresAt = null;
      if (expiryInput && expiryInput.trim()) {
        if (!/^\d{4}-\d{2}-\d{2}$/.test(expiryInput.trim())) {
          window.alert("Please use YYYY-MM-DD, or leave it blank.");
          return;
        }

        const parsed = new Date(`${expiryInput.trim()}T23:59:59Z`);
        if (Number.isNaN(parsed.getTime()) ||
            parsed.toISOString().slice(0, 10) !== expiryInput.trim()) {
          window.alert("That date is not valid.");
          return;
        }
        expiresAt = parsed.toISOString();
      }

      await createMemory({
        category: selected,
        content: content.trim(),
        source: "user",
        is_confirmed: true,
        expires_at: expiresAt
      });

      await loadMemories();
    } catch (error) {
      window.alert("Could not save memory: " + error.message);
    }
  });
}

function renderMemories() {
  const container = $("memory-list");
  if (!container) return;

  container.replaceChildren();

  const visible = memories.filter((memory) => {
    const categoryMatch =
      activeCategory === "all" || memory.category === activeCategory;

    const searchMatch =
      !searchQuery ||
      memory.content.toLocaleLowerCase().includes(searchQuery) ||
      memory.category.toLocaleLowerCase().includes(searchQuery);

    return categoryMatch && searchMatch;
  });

  const pending = visible.filter((memory) => !memory.is_confirmed);
  const approved = visible.filter((memory) => Boolean(memory.is_confirmed));

  const filters = $("memory-filters");
  if (filters) {
    for (const button of filters.querySelectorAll("button")) {
      button.classList.toggle(
        "active",
        button.dataset.category === activeCategory
      );
    }
  }

  const summary = document.createElement("p");
  summary.className = "memory-summary";
  summary.textContent =
    `${approved.length} approved · ${pending.length} awaiting approval`;
  container.appendChild(summary);

  if (!visible.length) {
    const empty = document.createElement("p");
    empty.className = "memory-empty";
    empty.textContent = "No memories found.";
    container.appendChild(empty);
    return;
  }

  if (pending.length) {
    const heading = document.createElement("h3");
    heading.textContent = "Awaiting your approval";
    container.appendChild(heading);

    for (const memory of pending) {
      container.appendChild(renderMemoryCard(memory));
    }
  }

  if (approved.length) {
    const heading = document.createElement("h3");
    heading.textContent = "Approved memories";
    container.appendChild(heading);

    for (const memory of approved) {
      container.appendChild(renderMemoryCard(memory));
    }
  }
}

function renderMemoryCard(memory) {
  const card = document.createElement("article");
  card.className = "memory-card";

  const meta = document.createElement("small");
  meta.className = "memory-meta";
  meta.textContent = `${memory.category} · ${
    memory.is_confirmed ? "Approved" : "Pending approval"
  }`;

  const content = document.createElement("p");
  content.className = "memory-content";
  content.textContent = memory.content;

  card.append(meta, content);

  if (memory.expires_at) {
    const expiry = document.createElement("small");
    expiry.className = "memory-expiry";
    expiry.textContent = isExpired(memory)
      ? `Expired · ${new Date(memory.expires_at).toLocaleDateString()}`
      : `Expires · ${new Date(memory.expires_at).toLocaleDateString()}`;
    card.appendChild(expiry);
  } else {
    const expiry = document.createElement("small");
    expiry.className = "memory-expiry";
    expiry.textContent = "No expiry";
    card.appendChild(expiry);
  }

  const actions = document.createElement("div");
  actions.className = "memory-actions";

  if (!memory.is_confirmed) {
    actions.appendChild(makeButton("Approve", async () => {
      if (!window.confirm("Approve this memory for use in AI responses?")) {
        return;
      }
      try {
        await updateMemory(memory.id, { is_confirmed: true });
        await loadMemories();
      } catch (error) {
        window.alert("Could not approve memory: " + error.message);
      }
    }, "memory-approve"));
  }

  actions.appendChild(makeButton(
    memory.is_pinned ? "Unpin" : "Pin",
    async () => {
      try {
        await updateMemory(memory.id, {
          is_pinned: !Boolean(memory.is_pinned)
        });
        await loadMemories();
      } catch (error) {
        window.alert("Could not update memory: " + error.message);
      }
    }
  ));

  actions.appendChild(makeButton("Edit", async () => {
    const updated = window.prompt("Edit memory:", memory.content);
    if (updated === null || !updated.trim()) return;

    try {
      await updateMemory(memory.id, { content: updated.trim() });
      await loadMemories();
    } catch (error) {
      window.alert("Could not edit memory: " + error.message);
    }
  }));

  actions.appendChild(makeButton("Expiry", async () => {
    const date = window.prompt(
      "Set expiry date (YYYY-MM-DD), or leave blank to remove expiry:",
      memory.expires_at ? memory.expires_at.slice(0, 10) : ""
    );
    if (date === null) return;

    let expiresAt = null;
    if (date.trim()) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(date.trim())) {
        window.alert("Please use YYYY-MM-DD.");
        return;
      }

      const parsed = new Date(`${date.trim()}T23:59:59Z`);
      if (Number.isNaN(parsed.getTime()) ||
          parsed.toISOString().slice(0, 10) !== date.trim()) {
        window.alert("That date is not valid.");
        return;
      }
      expiresAt = parsed.toISOString();
    }

    try {
      await updateMemory(memory.id, { expires_at: expiresAt });
      await loadMemories();
    } catch (error) {
      window.alert("Could not update expiry: " + error.message);
    }
  }));

  actions.appendChild(makeButton("Delete", async () => {
    if (!window.confirm("Delete this memory permanently?")) return;

    try {
      await deleteMemory(memory.id);
      await loadMemories();
    } catch (error) {
      window.alert("Could not delete memory: " + error.message);
    }
  }, "memory-delete"));

  card.appendChild(actions);
  return card;
}
