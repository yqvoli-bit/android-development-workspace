// Academy study workspace: grounded summaries, study guides, flip flashcards, and MCQ quizzes.
import {
  deleteAcademyItem,
  generateAcademyItem,
  getAcademyItems,
  getDocuments,
  uploadDocument
} from "./api.js?v=17";
import { getSelection } from "./selectors.js";

const $ = (id) => document.getElementById(id);

let initialized = false;
let docs = [];
let selectedDocIds = new Set();
let items = [];
let activeFilter = "all";
let currentItemId = null;

function renderDocPicker() {
  const container = $("academy-docs");
  container.replaceChildren();

  if (!docs.length) {
    const empty = document.createElement("p");
    empty.className = "academy-hint";
    empty.textContent = "No documents uploaded yet. Upload a .txt, .md, .pdf, or .docx in Chat first.";
    container.appendChild(empty);
    return;
  }

  for (const doc of docs) {
    const label = document.createElement("label");
    label.className = "academy-doc-pill" + (selectedDocIds.has(doc.id) ? " selected" : "");

    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = selectedDocIds.has(doc.id);
    cb.addEventListener("change", () => {
      if (cb.checked) selectedDocIds.add(doc.id);
      else selectedDocIds.delete(doc.id);
      label.classList.toggle("selected", cb.checked);
    });

    const span = document.createElement("span");
    span.textContent = doc.filename;

    label.append(cb, span);
    container.appendChild(label);
  }
}

function renderViewer(item) {
  const viewer = $("academy-viewer");
  viewer.replaceChildren();

  if (!item) {
    viewer.hidden = true;
    return;
  }

  viewer.hidden = false;

  const header = document.createElement("div");
  header.className = "academy-viewer-head";

  const title = document.createElement("h3");
  title.textContent = item.title;

  const meta = document.createElement("div");
  meta.className = "academy-meta";
  meta.textContent = `${item.source_names.join(", ")}${item.model ? ` · ${item.model}` : ""}`;

  header.append(title, meta);
  viewer.appendChild(header);

  if (item.kind === "flashcards") {
    const cards = item.content && Array.isArray(item.content.items) ? item.content.items : [];
    if (!cards.length) {
      const raw = document.createElement("div");
      raw.className = "academy-text";
      raw.textContent = (item.content && item.content.raw) || "Could not format flashcards—try generating again.";
      viewer.appendChild(raw);
      return;
    }

    const hint = document.createElement("p");
    hint.className = "academy-hint";
    hint.textContent = "Tap any card to flip between question and answer.";
    viewer.appendChild(hint);

    const grid = document.createElement("div");
    grid.className = "flashcard-grid";

    cards.forEach((card, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "flashcard";
      let flipped = false;

      const renderFace = () => {
        btn.replaceChildren();
        btn.classList.toggle("flipped", flipped);

        const badge = document.createElement("span");
        badge.className = "flashcard-badge";
        badge.textContent = flipped ? `Answer ${idx + 1}/${cards.length}` : `Card ${idx + 1}/${cards.length}`;

        const body = document.createElement("div");
        body.className = "flashcard-body";
        body.textContent = flipped ? (card.back || "") : (card.front || "");

        btn.append(badge, body);

        if (flipped && card.source) {
          const src = document.createElement("div");
          src.className = "flashcard-source";
          src.textContent = `Source: ${card.source}`;
          btn.appendChild(src);
        }
      };

      btn.addEventListener("click", () => {
        flipped = !flipped;
        renderFace();
      });

      renderFace();
      grid.appendChild(btn);
    });

    viewer.appendChild(grid);
    return;
  }

  if (item.kind === "mcq") {
    const questions = item.content && Array.isArray(item.content.items) ? item.content.items : [];
    if (!questions.length) {
      const raw = document.createElement("div");
      raw.className = "academy-text";
      raw.textContent = (item.content && item.content.raw) || "Could not format MCQs—try generating again.";
      viewer.appendChild(raw);
      return;
    }

    function escapeHtml(str) {
      return String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function openPrintablePdf(mode) {
      const isKey = mode === "key";
      const docTitle = isKey ? `${item.title} — Answer Key` : `${item.title} — Question Paper`;
      let bodyHtml = `<h1>${escapeHtml(docTitle)}</h1><p class="meta">Sources: ${escapeHtml(item.source_names.join(", "))}</p>`;

      if (isKey) {
        bodyHtml += '<ol class="key-list">';
        questions.forEach((q, idx) => {
          const opts = Array.isArray(q.options) ? q.options : [];
          const ci = typeof q.answer_index === "number" ? q.answer_index : 0;
          const letter = String.fromCharCode(65 + ci);
          const ansText = opts[ci] ? ` — ${escapeHtml(opts[ci])}` : "";
          bodyHtml += `<li><strong>Q${idx + 1}: ${letter}</strong>${ansText}</li>`;
        });
        bodyHtml += "</ol>";
      } else {
        questions.forEach((q, idx) => {
          const opts = Array.isArray(q.options) ? q.options : [];
          bodyHtml += `<div class="q-block"><div class="q-title">${idx + 1}. ${escapeHtml(q.question)}</div><div class="q-opts">`;
          opts.forEach((o, i) => {
            bodyHtml += `<div>${String.fromCharCode(65 + i)}. ${escapeHtml(o)}</div>`;
          });
          bodyHtml += "</div></div>";
        });
      }

      const win = window.open("", "_blank");
      if (!win) {
        $("academy-status").textContent = "Allow pop-ups in Chrome to save PDFs.";
        return;
      }
      win.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>${escapeHtml(docTitle)}</title>
        <style>
          body { font-family: Georgia, serif; color: #111; max-width: 760px; margin: 24px auto; padding: 0 16px; line-height: 1.5; }
          h1 { font-size: 1.25rem; margin-bottom: 4px; border-bottom: 1px solid #ccc; padding-bottom: 6px; }
          .meta { font-size: 0.85rem; color: #555; margin-top: 0; margin-bottom: 18px; }
          .q-block { margin-bottom: 16px; page-break-inside: avoid; }
          .q-title { font-weight: bold; margin-bottom: 6px; }
          .q-opts { padding-left: 18px; }
          .q-opts div { margin-bottom: 3px; }
          .key-list { padding-left: 20px; }
          .key-list li { margin-bottom: 6px; }
        </style></head><body>${bodyHtml}</body></html>`);
      win.document.close();
      win.focus();
      setTimeout(() => win.print(), 250);
    }

    let examMode = false;
    let timerId = null;

    function stopTimer() {
      if (timerId) {
        clearInterval(timerId);
        timerId = null;
      }
    }

    const toolbar = document.createElement("div");
    toolbar.className = "mcq-toolbar";

    const practiceBtn = document.createElement("button");
    practiceBtn.type = "button";
    practiceBtn.className = "mcq-mode-btn active";
    practiceBtn.textContent = "Practice";

    const examBtn = document.createElement("button");
    examBtn.type = "button";
    examBtn.className = "mcq-mode-btn";
    examBtn.textContent = "Timed Exam";

    const qPdfBtn = document.createElement("button");
    qPdfBtn.type = "button";
    qPdfBtn.className = "mcq-export-btn";
    qPdfBtn.textContent = "Question Paper PDF";
    qPdfBtn.addEventListener("click", () => openPrintablePdf("questions"));

    const keyPdfBtn = document.createElement("button");
    keyPdfBtn.type = "button";
    keyPdfBtn.className = "mcq-export-btn";
    keyPdfBtn.textContent = "Answer Key PDF";
    keyPdfBtn.addEventListener("click", () => openPrintablePdf("key"));

    toolbar.append(practiceBtn, examBtn, qPdfBtn, keyPdfBtn);
    viewer.appendChild(toolbar);

    const statusRow = document.createElement("div");
    statusRow.className = "mcq-status-row";
    const scoreBar = document.createElement("div");
    scoreBar.className = "mcq-score";
    const timerEl = document.createElement("div");
    timerEl.className = "mcq-timer";
    statusRow.append(scoreBar, timerEl);
    viewer.appendChild(statusRow);

    const quizContainer = document.createElement("div");
    viewer.appendChild(quizContainer);

    function formatTime(sec) {
      const m = Math.floor(sec / 60);
      const s = sec % 60;
      return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    }

    function renderQuiz() {
      stopTimer();
      quizContainer.replaceChildren();
      practiceBtn.classList.toggle("active", !examMode);
      examBtn.classList.toggle("active", examMode);

      let correctCount = 0;
      let answeredCount = 0;
      let submitted = false;
      const selections = new Array(questions.length).fill(null);

      const list = document.createElement("div");
      list.className = "mcq-list";
      const cardRefs = [];

      if (examMode) {
        let remaining = questions.length * 60;
        scoreBar.textContent = `Exam Mode · 0 / ${questions.length} answered`;
        timerEl.textContent = `⏱ ${formatTime(remaining)}`;
        timerEl.hidden = false;

        timerId = setInterval(() => {
          remaining -= 1;
          timerEl.textContent = `⏱ ${formatTime(Math.max(0, remaining))}`;
          if (remaining <= 0) {
            stopTimer();
            submitExam(true);
          }
        }, 1000);
      } else {
        scoreBar.textContent = `Score: 0 / ${questions.length}`;
        timerEl.hidden = true;
      }

      function submitExam(auto = false) {
        if (submitted) return;
        submitted = true;
        stopTimer();
        correctCount = 0;

        cardRefs.forEach(({ q, optionsWrap, feedback, correctIdx }, qIdx) => {
          const chosen = selections[qIdx];
          const allBtns = optionsWrap.querySelectorAll(".mcq-option");
          allBtns.forEach((b, i) => {
            b.disabled = true;
            b.classList.remove("selected");
            if (i === correctIdx) b.classList.add("correct");
            if (chosen === i && i !== correctIdx) b.classList.add("wrong");
          });
          if (chosen === correctIdx) correctCount += 1;

          const parts = [];
          if (q.explanation) parts.push(q.explanation);
          if (q.source) parts.push(`Source: ${q.source}`);
          if (parts.length) {
            feedback.textContent = parts.join(" · ");
            feedback.hidden = false;
          }
        });

        const pct = Math.round((correctCount / questions.length) * 100);
        scoreBar.textContent = `${auto ? "Time's up! " : ""}Final Score: ${correctCount} / ${questions.length} (${pct}%)`;
        if (submitBtn) submitBtn.disabled = true;
      }

      questions.forEach((q, qIdx) => {
        const card = document.createElement("div");
        card.className = "mcq-card";

        const qText = document.createElement("div");
        qText.className = "mcq-question";
        qText.textContent = `${qIdx + 1}. ${q.question || ""}`;
        card.appendChild(qText);

        const optionsWrap = document.createElement("div");
        optionsWrap.className = "mcq-options";

        const feedback = document.createElement("div");
        feedback.className = "mcq-feedback";
        feedback.hidden = true;

        let answered = false;
        const options = Array.isArray(q.options) ? q.options : [];
        const correctIdx = typeof q.answer_index === "number" ? q.answer_index : 0;

        options.forEach((optText, optIdx) => {
          const optBtn = document.createElement("button");
          optBtn.type = "button";
          optBtn.className = "mcq-option";
          optBtn.textContent = `${String.fromCharCode(65 + optIdx)}. ${optText}`;

          optBtn.addEventListener("click", () => {
            if (examMode) {
              if (submitted) return;
              if (selections[qIdx] === null) answeredCount += 1;
              selections[qIdx] = optIdx;
              optionsWrap.querySelectorAll(".mcq-option").forEach((b, i) => {
                b.classList.toggle("selected", i === optIdx);
              });
              scoreBar.textContent = `Exam Mode · ${answeredCount} / ${questions.length} answered`;
              return;
            }

            if (answered) return;
            answered = true;
            answeredCount += 1;

            const allBtns = optionsWrap.querySelectorAll(".mcq-option");
            allBtns.forEach((b, i) => {
              b.disabled = true;
              if (i === correctIdx) b.classList.add("correct");
            });

            if (optIdx === correctIdx) correctCount += 1;
            else optBtn.classList.add("wrong");

            scoreBar.textContent = `Score: ${correctCount} / ${questions.length} (${answeredCount} answered)`;

            const parts = [];
            if (q.explanation) parts.push(q.explanation);
            if (q.source) parts.push(`Source: ${q.source}`);
            if (parts.length) {
              feedback.textContent = parts.join(" · ");
              feedback.hidden = false;
            }
          });

          optionsWrap.appendChild(optBtn);
        });

        card.append(optionsWrap, feedback);
        list.appendChild(card);
        cardRefs.push({ q, optionsWrap, feedback, correctIdx });
      });

      quizContainer.appendChild(list);

      let submitBtn = null;
      if (examMode) {
        submitBtn = document.createElement("button");
        submitBtn.type = "button";
        submitBtn.className = "mcq-submit-btn";
        submitBtn.textContent = "Submit Exam & View Score";
        submitBtn.addEventListener("click", () => submitExam(false));
        quizContainer.appendChild(submitBtn);
      }
    }

    practiceBtn.addEventListener("click", () => {
      examMode = false;
      renderQuiz();
    });
    examBtn.addEventListener("click", () => {
      examMode = true;
      renderQuiz();
    });

    renderQuiz();
    return;
  }

  // Summary or Study Guide
  const textBody = document.createElement("div");
  textBody.className = "academy-text";
  textBody.textContent = (item.content && item.content.text) || "";

  const actions = document.createElement("div");
  actions.className = "reply-actions";
  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "reply-action-btn";
  copyBtn.textContent = "Copy";
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(textBody.textContent);
      copyBtn.textContent = "Copied ✓";
      setTimeout(() => { copyBtn.textContent = "Copy"; }, 1600);
    } catch (_) {}
  });
  actions.appendChild(copyBtn);

  viewer.append(textBody, actions);
}

function renderLibrary() {
  const list = $("academy-list");
  list.replaceChildren();

  const filtered = activeFilter === "all"
    ? items
    : items.filter((item) => item.kind === activeFilter);

  if (!filtered.length) {
    const empty = document.createElement("p");
    empty.className = "academy-hint";
    empty.textContent = "No saved study sets yet. Pick a document above and generate one!";
    list.appendChild(empty);
    return;
  }

  for (const item of filtered) {
    const row = document.createElement("div");
    row.className = "academy-item" + (item.id === currentItemId ? " active" : "");

    const openBtn = document.createElement("button");
    openBtn.type = "button";
    openBtn.className = "academy-item-open";
    openBtn.textContent = item.title;
    openBtn.addEventListener("click", () => {
      currentItemId = item.id;
      renderViewer(item);
      renderLibrary();
      $("academy-viewer").scrollIntoView({ behavior: "smooth", block: "start" });
    });

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "academy-item-del";
    delBtn.textContent = "×";
    delBtn.title = "Delete study set";
    delBtn.addEventListener("click", async () => {
      if (!window.confirm(`Delete "${item.title}"?`)) return;
      try {
        await deleteAcademyItem(item.id);
        if (currentItemId === item.id) {
          currentItemId = null;
          renderViewer(null);
        }
        await refreshLibrary();
      } catch (err) {
        $("academy-status").textContent = err.message;
      }
    });

    row.append(openBtn, delBtn);
    list.appendChild(row);
  }
}

async function refreshLibrary() {
  const data = await getAcademyItems();
  items = data.items || [];
  renderLibrary();
}

async function handleGenerate(kind) {
  const status = $("academy-status");
  const buttons = document.querySelectorAll(".academy-gen-btn");
  const topic = ($("academy-topic").value || "").trim() || null;
  const count = Number($("academy-count").value) || 5;
  const selection = getSelection();

  if (!docs.length) {
    status.textContent = "Upload a document in Chat first.";
    return;
  }

  const docIds = selectedDocIds.size ? Array.from(selectedDocIds) : null;
  buttons.forEach((b) => { b.disabled = true; });
  const labels = { summary: "summary", study_guide: "study guide", flashcards: "flashcards", mcq: "MCQ quiz" };
  status.textContent = `🐾 Lailu is preparing your ${labels[kind] || kind}…`;

  try {
    const res = await generateAcademyItem({
      kind,
      documentIds: docIds,
      count,
      topic,
      mode: selection.mode,
      provider: selection.provider,
      model: selection.model
    });
    const created = res.item;
    currentItemId = created.id;
    status.textContent = `Ready: ${created.title}`;
    await refreshLibrary();
    renderViewer(created);
  } catch (err) {
    status.textContent = err.message;
  } finally {
    buttons.forEach((b) => { b.disabled = false; });
  }
}

export function initAcademy() {
  if (initialized) return;
  initialized = true;


  const fileInput = $("academy-file-input");
  if (fileInput) {
    fileInput.addEventListener("change", async () => {
      const files = Array.from(fileInput.files || []);
      if (!files.length) return;
      const status = $("academy-status");
      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        status.textContent = `Uploading ${file.name} (${i + 1}/${files.length})…`;
        try {
          const res = await uploadDocument(file);
          if (res && res.document && res.document.id) {
            selectedDocIds.add(res.document.id);
          }
        } catch (err) {
          status.textContent = `${file.name}: ${err.message}`;
        }
      }
      fileInput.value = "";
      await loadAcademy();
      status.textContent = `Uploaded ${files.length} file(s). Ready to study!`;
    });
  }

  document.querySelectorAll(".academy-gen-btn").forEach((btn) => {
    btn.addEventListener("click", () => handleGenerate(btn.dataset.kind));
  });

  document.querySelectorAll(".academy-filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeFilter = btn.dataset.filter;
      document.querySelectorAll(".academy-filter-btn").forEach((b) => {
        b.classList.toggle("active", b === btn);
      });
      renderLibrary();
    });
  });
}

export async function loadAcademy() {
  initAcademy();
  const docData = await getDocuments();
  const prevIds = new Set(docs.map((d) => d.id));
  docs = docData.documents || [];
  for (const d of docs) {
    if (!prevIds.has(d.id)) selectedDocIds.add(d.id);
  }
  renderDocPicker();
  await refreshLibrary();
}
