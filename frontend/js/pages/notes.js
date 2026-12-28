import { apiRequest } from "../api.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";
import { formatUtcForUi } from "../utils/jalali.js";

const localNotesState = {
  notes: [],
  categories: [],
  tasks: [],
  projects: [],
  goals: [],
  events: [],
  search: "",
  showForm: false,
  previewData: null,
};

export function renderNotesPage(state) {
  const lang = state.ui.language;
  const host = el("div", { className: "stack-md" });
  const formHost = el("div");
  const listHost = el("div", { className: "stack-sm" });

  async function refresh() {
    try {
      const qs = new URLSearchParams();
      if (localNotesState.search) qs.set("search", localNotesState.search);
      const [notes, cats, tasks, projects, goals, events] = await Promise.all([
        apiRequest(`/api/notes?${qs.toString()}`),
        apiRequest("/api/categories"),
        apiRequest("/api/tasks"),
        apiRequest("/api/projects"),
        apiRequest("/api/goals"),
        apiRequest("/api/calendar/events"),
      ]);
      localNotesState.notes = notes;
      localNotesState.categories = cats;
      localNotesState.tasks = tasks;
      localNotesState.projects = projects;
      localNotesState.goals = goals;
      localNotesState.events = events;
      paintForm();
      paintList();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function paintForm() {
    clear(formHost);
    if (localNotesState.showForm) {
      formHost.appendChild(renderNewNoteForm(lang, refresh));
    }
  }

  function paintList() {
    clear(listHost);
    if (localNotesState.notes.length === 0) {
      listHost.appendChild(el("div", { className: "card muted", text: t(lang, "notes.noItems") }));
      return;
    }
    for (const note of localNotesState.notes) {
      listHost.appendChild(renderNoteCard(note, state, refresh));
    }
  }

  const searchIn = el("input", {
    className: "input",
    type: "search",
    placeholder: t(lang, "notes.searchPlaceholder"),
    value: localNotesState.search,
  });
  let searchTimer = null;
  searchIn.addEventListener("input", () => {
    localNotesState.search = searchIn.value;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(refresh, 250);
  });

  host.appendChild(
    el("div", { className: "card-header", style: "margin-bottom:0;" }, [
      el("h1", { style: "margin:0; font-size:1.3rem;", text: t(lang, "notes.title") }),
      el("button", {
        type: "button",
        className: "btn btn-primary",
        text: t(lang, "notes.newBtn"),
        onClick: () => {
          localNotesState.showForm = !localNotesState.showForm;
          paintForm();
        },
      }),
    ])
  );
  host.appendChild(formHost);
  host.appendChild(el("section", { className: "card" }, searchIn));
  host.appendChild(listHost);

  refresh();
  return host;
}

function renderNewNoteForm(lang, refresh) {
  const titleIn = el("input", { className: "input", type: "text", required: true });
  const contentIn = el("textarea", { className: "textarea" });
  const tagsIn = el("input", { className: "input", type: "text", placeholder: "idea, meeting" });
  const catSel = selectFromList([["", "—"], ...localNotesState.categories.map((c) => [c.id, c.name])], "");
  const taskSel = selectFromList([["", "—"], ...localNotesState.tasks.map((x) => [x.id, x.title])], "");
  const projSel = selectFromList([["", "—"], ...localNotesState.projects.map((x) => [x.id, x.name])], "");
  const goalSel = selectFromList([["", "—"], ...localNotesState.goals.map((x) => [x.id, x.title])], "");
  const eventSel = selectFromList([["", "—"], ...localNotesState.events.map((x) => [x.id, x.title])], "");
  const pinChk = el("input", { type: "checkbox" });

  return el("section", { className: "card" }, [
    el(
      "form",
      {
        className: "stack-md",
        onSubmit: async (ev) => {
          ev.preventDefault();
          try {
            await apiRequest("/api/notes", {
              method: "POST",
              body: {
                title: titleIn.value,
                content: contentIn.value,
                category_id: catSel.value || null,
                tags: tagsIn.value.split(",").map((s) => s.trim()).filter(Boolean),
                linked_task_id: taskSel.value || null,
                linked_project_id: projSel.value || null,
                linked_goal_id: goalSel.value || null,
                linked_event_id: eventSel.value || null,
                is_pinned: pinChk.checked,
              },
            });
            localNotesState.showForm = false;
            await refresh();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      },
      [
        el("div", { className: "form-grid" }, [
          field(t(lang, "notes.fields.title"), titleIn),
          field(t(lang, "notes.fields.category"), catSel),
          field(t(lang, "notes.fields.tags"), tagsIn),
          field(t(lang, "notes.fields.linkTask"), taskSel),
          field(t(lang, "notes.fields.linkProject"), projSel),
          field(t(lang, "notes.fields.linkGoal"), goalSel),
          field(t(lang, "notes.fields.linkEvent"), eventSel),
        ]),
        field(t(lang, "notes.fields.content"), contentIn),
        el("label", { className: "row-wrap" }, [pinChk, el("span", { text: t(lang, "notes.fields.pin") })]),
        el("div", {}, [
          el("button", { type: "submit", className: "btn btn-primary", text: t(lang, "notes.labels.create") }),
        ]),
      ]
    ),
  ]);
}

function renderNoteCard(note, state, refresh) {
  const lang = state.ui.language;
  const fileInput = el("input", { type: "file", style: "max-width:220px;" });
  const previewContainer = el("div");

  const links = [
    note.linked_task_title ? `Task: ${note.linked_task_title}` : null,
    note.linked_project_name ? `Project: ${note.linked_project_name}` : null,
    note.linked_goal_title ? `Goal: ${note.linked_goal_title}` : null,
    note.linked_event_title ? `Event: ${note.linked_event_title}` : null,
  ].filter(Boolean);

  const attRows = note.attachments.map((att) =>
    el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
      el("span", { className: "muted", text: `${att.original_filename} (${Math.round(att.file_size_bytes / 1024)} KB)` }),
      el("div", { className: "row-wrap" }, [
        el("button", {
          type: "button",
          className: "btn btn-sm",
          text: t(lang, "notes.labels.preview"),
          onClick: async () => {
            try {
              const p = await apiRequest(`/api/attachments/${att.id}/preview`);
              clear(previewContainer);
              const box = el("div", { className: "preview-box" });
              if (p.preview_kind === "text") {
                box.appendChild(el("pre", { style: "margin:0; white-space:pre-wrap;", text: p.text_content }));
              } else if (p.preview_kind === "image") {
                box.appendChild(el("img", { src: p.file_url, alt: p.filename, style: "max-width:100%;" }));
              } else if (p.preview_kind === "pdf") {
                box.appendChild(el("iframe", { src: p.file_url, style: "width:100%; height:300px; border:none;" }));
              } else {
                box.appendChild(el("a", { href: p.file_url, text: t(lang, "notes.labels.download") }));
              }
              previewContainer.appendChild(box);
            } catch (err) {
              showToast(err.message, "error");
            }
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-sm btn-danger",
          text: "×",
          onClick: async () => {
            await apiRequest(`/api/attachments/${att.id}`, { method: "DELETE" });
            await refresh();
          },
        }),
      ]),
    ])
  );

  return el("section", { className: "card stack-sm" }, [
    el("div", { className: "card-header", style: "margin-bottom:0;" }, [
      el("div", {}, [
        el("h3", { className: "card-title", text: `${note.is_pinned ? "📌 " : ""}${note.title}` }),
        el("div", { className: "muted", text: formatUtcForUi(note.updated_at, state.ui) }),
      ]),
      el("button", {
        type: "button",
        className: "btn btn-sm btn-danger",
        text: t(lang, "notes.labels.delete"),
        onClick: async () => {
          await apiRequest(`/api/notes/${note.id}`, { method: "DELETE" });
          await refresh();
        },
      }),
    ]),
    note.content ? el("p", { style: "margin:0; white-space:pre-wrap;", text: note.content }) : null,
    el("div", { className: "row-wrap" }, [
      ...note.tags.map((tg) => el("span", { className: "pill", text: `#${tg}` })),
      ...links.map((lk) => el("span", { className: "pill pill-accent", text: lk })),
    ]),
    el("div", { className: "subpanel" }, [
      el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
        el("span", { className: "subpanel-title", text: t(lang, "notes.labels.attachments") }),
        el("div", { className: "row-wrap" }, [
          fileInput,
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "notes.labels.uploadFile"),
            onClick: async () => {
              if (!fileInput.files || fileInput.files.length === 0) return;
              const fd = new FormData();
              fd.append("entity_type", "note");
              fd.append("entity_id", note.id);
              fd.append("file", fileInput.files[0]);
              try {
                await apiRequest("/api/attachments/upload", { method: "POST", body: fd });
                await refresh();
              } catch (err) {
                showToast(err.message, "error");
              }
            },
          }),
        ]),
      ]),
      ...attRows,
      previewContainer,
    ]),
  ].filter(Boolean));
}

function selectFromList(options, currentValue) {
  const node = el("select", { className: "select" });
  for (const [val, label] of options) {
    const opt = el("option", { value: val, text: label });
    if (val === currentValue) opt.selected = true;
    node.appendChild(opt);
  }
  return node;
}

function field(labelText, control) {
  return el("div", { className: "field" }, [el("label", { text: labelText }), control]);
}
