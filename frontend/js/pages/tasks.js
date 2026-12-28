import { apiRequest } from "../api.js";
import { createSmartDeadlinePicker } from "../components/deadline_picker.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";
import { formatUtcForUi, localInputToUtcIso } from "../utils/jalali.js";

const localState = {
  tasks: [],
  categories: [],
  loading: false,
  showNewTaskForm: false,
  showCategoryManager: false,
  expandedTaskId: null,
  filters: {
    search: "",
    status: "",
    priority: "",
    category_id: "",
  },
};

export function renderTasksPage(state) {
  const lang = state.ui.language;
  const host = el("div", { className: "stack-md" });
  const formsHost = el("div", { className: "stack-md" });
  const listHost = el("div", { className: "stack-sm" });

  function paintForms() {
    clear(formsHost);
    if (localState.showCategoryManager) {
      formsHost.appendChild(renderCategoryManager(lang, refreshData));
    }
    if (localState.showNewTaskForm) {
      formsHost.appendChild(renderNewTaskForm(lang, state, refreshData));
    }
  }

  function paintList() {
    clear(listHost);
    if (localState.loading) {
      listHost.appendChild(el("div", { className: "card muted", text: t(lang, "loading") }));
      return;
    }
    if (localState.tasks.length === 0) {
      listHost.appendChild(el("div", { className: "card muted", text: t(lang, "tasks.noTasks") }));
      return;
    }
    for (const task of localState.tasks) {
      listHost.appendChild(renderTaskCard(task, state, refreshData));
    }
  }

  const filterBarHost = el("div");

  async function refreshData({ reloadFilters = true } = {}) {
    localState.loading = true;
    paintList();
    try {
      const qs = new URLSearchParams();
      if (localState.filters.search) qs.set("search", localState.filters.search);
      if (localState.filters.status) qs.set("status", localState.filters.status);
      if (localState.filters.priority) qs.set("priority", localState.filters.priority);
      if (localState.filters.category_id) qs.set("category_id", localState.filters.category_id);

      const [cats, tasks] = await Promise.all([
        apiRequest("/api/categories"),
        apiRequest(`/api/tasks?${qs.toString()}`),
      ]);
      localState.categories = cats;
      localState.tasks = tasks;
      if (reloadFilters) {
        clear(filterBarHost);
        filterBarHost.appendChild(renderFilterBar(lang, () => refreshData({ reloadFilters: false })));
      }
      paintForms();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      localState.loading = false;
      paintList();
    }
  }

  host.appendChild(
    el("div", { className: "card-header", style: "margin-bottom:0;" }, [
      el("h1", { style: "margin:0; font-size:1.3rem;", text: t(lang, "tasks.title") }),
      el("div", { className: "row-wrap" }, [
        el("button", {
          type: "button",
          className: "btn",
          text: t(lang, "tasks.manageCategoriesBtn"),
          onClick: () => {
            localState.showCategoryManager = !localState.showCategoryManager;
            paintForms();
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-primary",
          text: t(lang, "tasks.newTaskBtn"),
          onClick: () => {
            localState.showNewTaskForm = !localState.showNewTaskForm;
            paintForms();
          },
        }),
      ]),
    ])
  );
  host.appendChild(formsHost);
  host.appendChild(filterBarHost);
  host.appendChild(listHost);

  refreshData({ reloadFilters: true });
  return host;
}

function renderCategoryManager(lang, refreshData) {
  const nameFaInput = el("input", { className: "input", type: "text", required: true });
  const nameEnInput = el("input", { className: "input", type: "text" });
  const colorInput = el("input", { className: "input", type: "color", value: "#0ea5e9", style: "height:40px; padding:0.2rem;" });
  const descInput = el("input", { className: "input", type: "text" });

  const form = el(
    "form",
    {
      className: "form-grid",
      onSubmit: async (ev) => {
        ev.preventDefault();
        try {
          await apiRequest("/api/categories", {
            method: "POST",
            body: {
              name: nameFaInput.value,
              name_en: nameEnInput.value,
              color: colorInput.value,
              description: descInput.value,
            },
          });
          showToast(t(lang, "tasks.messages.categoryCreated"), "success");
          await refreshData();
        } catch (err) {
          showToast(err.message, "error");
        }
      },
    },
    [
      field(t(lang, "tasks.categories.nameFa"), nameFaInput),
      field(t(lang, "tasks.categories.nameEn"), nameEnInput),
      field(t(lang, "tasks.categories.color"), colorInput),
      field(t(lang, "tasks.categories.description"), descInput),
      el("div", { style: "display:flex; align-items:flex-end;" }, [
        el("button", { type: "submit", className: "btn btn-primary", text: t(lang, "tasks.actions.addCategory") }),
      ]),
    ]
  );

  const catList = el(
    "div",
    { className: "row-wrap", style: "margin-bottom:0.85rem;" },
    localState.categories.map((cat) =>
      el("span", { className: "pill" }, [
        el("span", { className: "color-dot", style: `background:${cat.color};` }),
        el("span", { text: lang === "en" && cat.name_en ? cat.name_en : cat.name }),
        el("button", {
          type: "button",
          className: "btn btn-sm btn-danger",
          style: "padding:0.1rem 0.4rem;",
          text: "×",
          onClick: async () => {
            try {
              await apiRequest(`/api/categories/${cat.id}`, { method: "DELETE" });
              showToast(t(lang, "tasks.messages.categoryDeleted"), "success");
              await refreshData();
            } catch (err) {
              showToast(err.message, "error");
            }
          },
        }),
      ])
    )
  );

  return el("section", { className: "card" }, [
    el("h2", { className: "card-title", style: "margin-bottom:0.75rem;", text: t(lang, "tasks.categories.title") }),
    catList,
    form,
  ]);
}

function renderNewTaskForm(lang, state, refreshData) {
  const titleInput = el("input", { className: "input", type: "text", required: true });
  const descInput = el("textarea", { className: "textarea" });
  const catSelect = selectFromList(
    [["", "—"], ...localState.categories.map((c) => [c.id, lang === "en" && c.name_en ? c.name_en : c.name])],
    ""
  );
  const prioritySelect = selectFromList(
    ["low", "medium", "high", "urgent"].map((p) => [p, t(lang, `tasks.priority.${p}`)]),
    "medium"
  );
  const energySelect = selectFromList(
    [["", "—"], ["low", "Low"], ["medium", "Medium"], ["high", "High"]],
    ""
  );
  const estInput = el("input", { className: "input", type: "number", min: "1", max: "10080", placeholder: "30" });
  const deadlinePicker = createSmartDeadlinePicker({ uiState: state.ui });
  const plannedStartInput = el("input", { className: "input", type: "datetime-local" });
  const plannedEndInput = el("input", { className: "input", type: "datetime-local" });
  const tagsInput = el("input", { className: "input", type: "text", placeholder: "work, focus" });

  let showSchedWindow = false;
  const schedGrid = el("div", { className: "form-grid", style: "display:none;" }, [
    field(t(lang, "tasks.fields.plannedStart"), plannedStartInput),
    field(t(lang, "tasks.fields.plannedEnd"), plannedEndInput),
  ]);

  return el("section", { className: "card" }, [
    el(
      "form",
      {
        className: "stack-md",
        onSubmit: async (ev) => {
          ev.preventDefault();
          try {
            const tagList = tagsInput.value
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean);

            await apiRequest("/api/tasks", {
              method: "POST",
              body: {
                title: titleInput.value,
                description: descInput.value,
                category_id: catSelect.value || null,
                priority: prioritySelect.value,
                energy_level: energySelect.value || null,
                estimated_minutes: estInput.value ? Number(estInput.value) : null,
                planned_start_utc: localInputToUtcIso(plannedStartInput.value),
                planned_end_utc: localInputToUtcIso(plannedEndInput.value),
                deadline_utc: deadlinePicker.getUtcIso(),
                tag_names: tagList,
              },
            });
            localState.showNewTaskForm = false;
            showToast(t(lang, "tasks.messages.created"), "success");
            await refreshData();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      },
      [
        el("div", { className: "form-grid" }, [
          field(t(lang, "tasks.fields.title"), titleInput),
          field(t(lang, "tasks.fields.category"), catSelect),
          field(t(lang, "tasks.fields.priority"), prioritySelect),
          field(t(lang, "tasks.fields.estimatedMinutes"), estInput),
          field(t(lang, "tasks.fields.energyLevel"), energySelect),
          field(t(lang, "tasks.fields.tags"), tagsInput),
        ]),
        field(t(lang, "tasks.fields.deadline"), deadlinePicker.el),
        el("div", {}, [
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: `+ ${t(lang, "tasks.actions.optionalScheduleToggle")}`,
            onClick: () => {
              showSchedWindow = !showSchedWindow;
              schedGrid.style.display = showSchedWindow ? "grid" : "none";
            },
          }),
        ]),
        schedGrid,
        field(t(lang, "tasks.fields.description"), descInput),
        el("div", { className: "row-wrap" }, [
          el("button", { type: "submit", className: "btn btn-primary", text: t(lang, "tasks.actions.create") }),
          el("button", {
            type: "button",
            className: "btn",
            text: t(lang, "tasks.actions.cancel"),
            onClick: () => {
              localState.showNewTaskForm = false;
              refreshData();
            },
          }),
        ]),
      ]
    ),
  ]);
}

function renderFilterBar(lang, refreshData) {
  const searchInput = el("input", {
    className: "input",
    type: "search",
    placeholder: t(lang, "tasks.searchPlaceholder"),
    value: localState.filters.search,
  });
  let searchTimer = null;
  searchInput.addEventListener("input", () => {
    localState.filters.search = searchInput.value;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(refreshData, 250);
  });

  const statusSel = selectFromList(
    [
      ["", t(lang, "tasks.allStatuses")],
      ["pending", t(lang, "tasks.status.pending")],
      ["in_progress", t(lang, "tasks.status.in_progress")],
      ["completed", t(lang, "tasks.status.completed")],
      ["overdue", t(lang, "tasks.status.overdue")],
    ],
    localState.filters.status
  );
  statusSel.addEventListener("change", () => {
    localState.filters.status = statusSel.value;
    refreshData();
  });

  const prioSel = selectFromList(
    [
      ["", t(lang, "tasks.allPriorities")],
      ["urgent", t(lang, "tasks.priority.urgent")],
      ["high", t(lang, "tasks.priority.high")],
      ["medium", t(lang, "tasks.priority.medium")],
      ["low", t(lang, "tasks.priority.low")],
    ],
    localState.filters.priority
  );
  prioSel.addEventListener("change", () => {
    localState.filters.priority = prioSel.value;
    refreshData();
  });

  const catSel = selectFromList(
    [
      ["", t(lang, "tasks.allCategories")],
      ...localState.categories.map((c) => [c.id, lang === "en" && c.name_en ? c.name_en : c.name]),
    ],
    localState.filters.category_id
  );
  catSel.addEventListener("change", () => {
    localState.filters.category_id = catSel.value;
    refreshData();
  });

  return el("section", { className: "card" }, [
    el("div", { className: "form-grid" }, [searchInput, statusSel, prioSel, catSel]),
  ]);
}

function renderTaskCard(task, state, refreshData) {
  const lang = state.ui.language;
  const isExpanded = localState.expandedTaskId === task.id;
  const isDone = task.status === "completed";
  const borderColor = task.category_color || "var(--accent)";

  const pills = [
    el("span", { className: "pill", text: t(lang, `tasks.priority.${task.priority}`) }),
    el("span", { className: "pill", text: t(lang, `tasks.status.${task.status}`) }),
  ];
  if (task.category_name) {
    pills.push(
      el("span", { className: "pill" }, [
        el("span", { className: "color-dot", style: `background:${borderColor};` }),
        el("span", { text: task.category_name }),
      ])
    );
  }
  if (task.is_overdue) {
    pills.push(el("span", { className: "pill pill-danger", text: t(lang, "tasks.badges.overdue") }));
  }
  if (task.is_blocked) {
    pills.push(el("span", { className: "pill pill-warning", text: t(lang, "tasks.badges.blocked") }));
  }
  if (task.recurrence_rule?.is_active) {
    pills.push(el("span", { className: "pill pill-accent", text: t(lang, "tasks.badges.recurring") }));
  }
  for (const tg of task.tags) {
    pills.push(el("span", { className: "pill", text: `#${tg.name}` }));
  }

  const metaParts = [];
  if (task.deadline_utc) {
    metaParts.push(
      `${t(lang, "tasks.fields.deadline")}: ${formatUtcForUi(task.deadline_utc, state.ui)}`
    );
  }
  if (task.estimated_minutes) {
    metaParts.push(
      `${t(lang, "tasks.badges.estimated")}: ${task.estimated_minutes} ${t(lang, "tasks.badges.minuteShort")}`
    );
  }
  metaParts.push(
    `${t(lang, "tasks.badges.actualTime")}: ${task.actual_minutes} ${t(lang, "tasks.badges.minuteShort")}`
  );
  if (task.subtask_summary.total > 0) {
    metaParts.push(
      `${t(lang, "tasks.panels.subtasks")}: ${task.subtask_summary.completed}/${task.subtask_summary.total}`
    );
  }

  const timerBtn = task.active_timer
    ? el("button", {
        type: "button",
        className: "btn btn-sm btn-danger",
        text: t(lang, "tasks.actions.stopTimer"),
        onClick: async () => {
          try {
            await apiRequest(`/api/tasks/${task.id}/timer/stop`, { method: "POST", body: { note: "" } });
            showToast(t(lang, "tasks.messages.timerStopped"), "success");
            await refreshData();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      })
    : el("button", {
        type: "button",
        className: "btn btn-sm",
        text: t(lang, "tasks.actions.startTimer"),
        onClick: async () => {
          try {
            await apiRequest(`/api/tasks/${task.id}/timer/start`, { method: "POST" });
            showToast(t(lang, "tasks.messages.timerStarted"), "success");
            await refreshData();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      });

  const completeBtn = el("button", {
    type: "button",
    className: isDone ? "btn btn-sm" : "btn btn-sm btn-primary",
    text: isDone ? t(lang, "tasks.actions.reopen") : t(lang, "tasks.actions.complete"),
    onClick: async () => {
      try {
        await apiRequest(`/api/tasks/${task.id}`, {
          method: "PATCH",
          body: { status: isDone ? "pending" : "completed" },
        });
        await refreshData();
      } catch (err) {
        showToast(err.message, "error");
      }
    },
  });

  const cardChildren = [
    el("div", { className: "card-header", style: "margin-bottom:0;" }, [
      el("div", {}, [
        el("div", {
          style: "font-weight:700; font-size:1rem;",
          className: isDone ? "task-title-done" : "",
          text: task.title,
        }),
        task.description ? el("div", { className: "muted", text: task.description }) : null,
      ]),
      el("div", { className: "row-wrap" }, [
        completeBtn,
        timerBtn,
        el("button", {
          type: "button",
          className: "btn btn-sm",
          text: t(lang, "tasks.actions.details"),
          onClick: () => {
            localState.expandedTaskId = isExpanded ? null : task.id;
            refreshData();
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-sm btn-danger",
          text: t(lang, "tasks.actions.delete"),
          onClick: async () => {
            try {
              await apiRequest(`/api/tasks/${task.id}`, { method: "DELETE" });
              showToast(t(lang, "tasks.messages.deleted"), "success");
              await refreshData();
            } catch (err) {
              showToast(err.message, "error");
            }
          },
        }),
      ]),
    ]),
    el("div", { className: "row-wrap" }, pills),
    el("div", { className: "muted", text: metaParts.join("  •  ") }),
  ];

  if (isExpanded) {
    cardChildren.push(renderTaskDetails(task, state, refreshData));
  }

  return el("article", {
    className: isDone ? "task-card completed" : "task-card",
    style: `border-inline-start-color:${borderColor};`,
  }, cardChildren);
}

function renderTaskDetails(task, state, refreshData) {
  const lang = state.ui.language;

  // 0. Core Edit & Smart Jalali/Gregorian Deadline Editor
  const editTitleIn = el("input", { className: "input", type: "text", value: task.title, required: true });
  const editCatSel = selectFromList(
    [["", "—"], ...localState.categories.map((c) => [c.id, lang === "en" && c.name_en ? c.name_en : c.name])],
    task.category_id || ""
  );
  const editPrioSel = selectFromList(
    ["low", "medium", "high", "urgent"].map((p) => [p, t(lang, `tasks.priority.${p}`)]),
    task.priority
  );
  const editEstIn = el("input", {
    className: "input",
    type: "number",
    min: "1",
    max: "10080",
    value: task.estimated_minutes ? String(task.estimated_minutes) : "",
  });
  const editDeadlinePicker = createSmartDeadlinePicker({
    initialUtc: task.deadline_utc || null,
    uiState: state.ui,
  });
  const editPanel = el("div", { className: "subpanel", style: "grid-column:1 / -1;" }, [
    el("h4", { className: "subpanel-title", text: t(lang, "tasks.panels.editTask") }),
    el("div", { className: "form-grid" }, [
      field(t(lang, "tasks.fields.title"), editTitleIn),
      field(t(lang, "tasks.fields.category"), editCatSel),
      field(t(lang, "tasks.fields.priority"), editPrioSel),
      field(t(lang, "tasks.fields.estimatedMinutes"), editEstIn),
    ]),
    field(t(lang, "tasks.fields.deadline"), editDeadlinePicker.el),
    el("div", { className: "row-wrap", style: "margin-top:0.4rem;" }, [
      el("button", {
        type: "button",
        className: "btn btn-sm btn-primary",
        text: t(lang, "tasks.actions.saveChanges"),
        onClick: async () => {
          try {
            await apiRequest(`/api/tasks/${task.id}`, {
              method: "PATCH",
              body: {
                title: editTitleIn.value,
                category_id: editCatSel.value || null,
                priority: editPrioSel.value,
                estimated_minutes: editEstIn.value ? Number(editEstIn.value) : null,
                deadline_utc: editDeadlinePicker.getUtcIso(),
              },
            });
            showToast(t(lang, "settings.savedToast"), "success");
            await refreshData();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      }),
    ]),
  ]);

  // 1. Subtasks subpanel
  const subInput = el("input", { className: "input", type: "text", placeholder: t(lang, "tasks.actions.addSubtask") });
  const subPanel = el("div", { className: "subpanel" }, [
    el("h4", { className: "subpanel-title", text: t(lang, "tasks.panels.subtasks") }),
    ...task.subtasks.map((sub) =>
      el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
        el("label", { className: "row-wrap", style: "cursor:pointer;" }, [
          el("input", {
            type: "checkbox",
            checked: sub.is_completed,
            onChange: async (ev) => {
              await apiRequest(`/api/tasks/${task.id}/subtasks/${sub.id}`, {
                method: "PATCH",
                body: { is_completed: ev.target.checked },
              });
              await refreshData();
            },
          }),
          el("span", { className: sub.is_completed ? "task-title-done" : "", text: sub.title }),
        ]),
        el("button", {
          type: "button",
          className: "btn btn-sm btn-danger",
          text: "×",
          onClick: async () => {
            await apiRequest(`/api/tasks/${task.id}/subtasks/${sub.id}`, { method: "DELETE" });
            await refreshData();
          },
        }),
      ])
    ),
    el("div", { className: "row-wrap" }, [
      subInput,
      el("button", {
        type: "button",
        className: "btn btn-sm btn-primary",
        text: "+",
        onClick: async () => {
          if (!subInput.value.trim()) return;
          await apiRequest(`/api/tasks/${task.id}/subtasks`, {
            method: "POST",
            body: { title: subInput.value.trim() },
          });
          await refreshData();
        },
      }),
    ]),
  ]);

  // 2. Dependencies subpanel
  const otherTasks = localState.tasks.filter((item) => item.id !== task.id);
  const depSelect = selectFromList(
    [["", "—"], ...otherTasks.map((o) => [o.id, o.title])],
    ""
  );
  const depPanel = el("div", { className: "subpanel" }, [
    el("h4", { className: "subpanel-title", text: t(lang, "tasks.panels.dependencies") }),
    ...task.blocked_by.map((dep) =>
      el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
        el("span", { text: `${dep.title} (${t(lang, `tasks.status.${dep.status}`)})` }),
        el("button", {
          type: "button",
          className: "btn btn-sm btn-danger",
          text: "×",
          onClick: async () => {
            await apiRequest(`/api/tasks/${task.id}/dependencies/${dep.depends_on_task_id}`, {
              method: "DELETE",
            });
            await refreshData();
          },
        }),
      ])
    ),
    el("div", { className: "row-wrap" }, [
      depSelect,
      el("button", {
        type: "button",
        className: "btn btn-sm",
        text: t(lang, "tasks.actions.addDependency"),
        onClick: async () => {
          if (!depSelect.value) return;
          try {
            await apiRequest(`/api/tasks/${task.id}/dependencies`, {
              method: "POST",
              body: { depends_on_task_id: depSelect.value },
            });
            await refreshData();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      }),
    ]),
  ]);

  // 3. Reminders subpanel
  const remPreset = selectFromList(
    [
      ["0", lang === "fa" ? "هنگام موعد" : "At due time"],
      ["-60", lang === "fa" ? "۱ ساعت قبل" : "1 hour before"],
      ["-1440", lang === "fa" ? "۱ روز قبل" : "1 day before"],
    ],
    "-60"
  );
  const remPanel = el("div", { className: "subpanel" }, [
    el("h4", { className: "subpanel-title", text: t(lang, "tasks.panels.reminders") }),
    ...task.reminders.map((rem) =>
      el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
        el("span", { className: "muted", text: formatUtcForUi(rem.remind_at_utc, state.ui) }),
        el("button", {
          type: "button",
          className: "btn btn-sm btn-danger",
          text: "×",
          onClick: async () => {
            await apiRequest(`/api/tasks/${task.id}/reminders/${rem.id}`, { method: "DELETE" });
            await refreshData();
          },
        }),
      ])
    ),
    el("div", { className: "row-wrap" }, [
      remPreset,
      el("button", {
        type: "button",
        className: "btn btn-sm",
        text: t(lang, "tasks.actions.addReminder"),
        onClick: async () => {
          try {
            await apiRequest(`/api/tasks/${task.id}/reminders`, {
              method: "POST",
              body: { offset_minutes: Number(remPreset.value), channel: "both" },
            });
            await refreshData();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      }),
    ]),
  ]);

  // 4. Recurrence + Manual Time + History subpanel
  const freqSel = selectFromList(
    ["daily", "weekly", "monthly", "yearly", "interval_days"].map((f) => [f, f]),
    task.recurrence_rule?.frequency || "daily"
  );
  const intervalInput = el("input", {
    className: "input",
    type: "number",
    min: "1",
    value: String(task.recurrence_rule?.interval_value || 1),
    style: "max-width:90px;",
  });
  const manualMinInput = el("input", {
    className: "input",
    type: "number",
    min: "1",
    placeholder: "15",
    style: "max-width:90px;",
  });
  const historyList = el("div", { className: "stack-sm muted", text: t(lang, "loading") });
  apiRequest(`/api/tasks/${task.id}/history`)
    .then((entries) => {
      clear(historyList);
      for (const h of entries.slice(0, 5)) {
        historyList.appendChild(
          el("div", {
            text: `${h.field_name}: ${h.old_value ?? "—"} → ${h.new_value ?? "—"}`,
          })
        );
      }
      if (entries.length === 0) {
        historyList.textContent = "—";
      }
    })
    .catch(() => {
      historyList.textContent = "—";
    });

  const recAndTimePanel = el("div", { className: "subpanel" }, [
    el("h4", { className: "subpanel-title", text: t(lang, "tasks.panels.recurrence") }),
    el("div", { className: "row-wrap" }, [
      freqSel,
      intervalInput,
      el("button", {
        type: "button",
        className: "btn btn-sm",
        text: t(lang, "tasks.actions.saveRecurrence"),
        onClick: async () => {
          await apiRequest(`/api/tasks/${task.id}/recurrence`, {
            method: "PUT",
            body: { frequency: freqSel.value, interval_value: Number(intervalInput.value) || 1 },
          });
          await refreshData();
        },
      }),
      task.recurrence_rule
        ? el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "tasks.actions.skipOccurrence"),
            onClick: async () => {
              await apiRequest(`/api/tasks/${task.id}/recurrence/skip`, { method: "POST" });
              await refreshData();
            },
          })
        : null,
    ].filter(Boolean)),
    el("h4", { className: "subpanel-title", style: "margin-top:0.5rem;", text: t(lang, "tasks.panels.timeLogs") }),
    el("div", { className: "row-wrap" }, [
      manualMinInput,
      el("button", {
        type: "button",
        className: "btn btn-sm",
        text: t(lang, "tasks.actions.addManualTime"),
        onClick: async () => {
          const mins = Number(manualMinInput.value);
          if (!mins || mins < 1) return;
          await apiRequest(`/api/tasks/${task.id}/time-logs`, {
            method: "POST",
            body: { duration_minutes: mins },
          });
          await refreshData();
        },
      }),
    ]),
    el("h4", { className: "subpanel-title", style: "margin-top:0.5rem;", text: t(lang, "tasks.panels.history") }),
    historyList,
  ]);

  return el("div", { className: "task-details-panel" }, [
    editPanel,
    subPanel,
    depPanel,
    remPanel,
    recAndTimePanel,
  ]);
}

function selectFromList(options, currentValue) {
  const node = el("select", { className: "select" });
  for (const [val, label] of options) {
    const opt = el("option", { value: val, text: label });
    if (val === currentValue) {
      opt.selected = true;
    }
    node.appendChild(opt);
  }
  return node;
}

function field(labelText, control) {
  return el("div", { className: "field" }, [el("label", { text: labelText }), control]);
}
