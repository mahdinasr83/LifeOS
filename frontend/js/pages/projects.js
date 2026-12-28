import { apiRequest } from "../api.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";
import { formatUtcForUi, localInputToUtcIso } from "../utils/jalali.js";

const localProjState = {
  projects: [],
  categories: [],
  goals: [],
  modeFilter: "",
  formMode: null, // 'simple' | 'advanced' | null
  expandedId: null,
};

export function renderProjectsPage(state) {
  const lang = state.ui.language;
  const host = el("div", { className: "stack-md" });

  async function refresh() {
    try {
      const qs = new URLSearchParams();
      if (localProjState.modeFilter) qs.set("mode", localProjState.modeFilter);
      const [projects, cats, goals] = await Promise.all([
        apiRequest(`/api/projects?${qs.toString()}`),
        apiRequest("/api/categories"),
        apiRequest("/api/goals"),
      ]);
      localProjState.projects = projects;
      localProjState.categories = cats;
      localProjState.goals = goals;
      paint();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function paint() {
    clear(host);

    const modeSel = selectFromList(
      [
        ["", t(lang, "projects.allModes")],
        ["simple", t(lang, "projects.mode.simple")],
        ["advanced", t(lang, "projects.mode.advanced")],
      ],
      localProjState.modeFilter
    );
    modeSel.addEventListener("change", () => {
      localProjState.modeFilter = modeSel.value;
      refresh();
    });

    host.appendChild(
      el("div", { className: "card-header", style: "margin-bottom:0; flex-wrap:wrap;" }, [
        el("h1", { style: "margin:0; font-size:1.3rem;", text: t(lang, "projects.title") }),
        el("div", { className: "row-wrap" }, [
          modeSel,
          el("button", {
            type: "button",
            className: "btn",
            text: t(lang, "projects.newSimpleBtn"),
            onClick: () => {
              localProjState.formMode = localProjState.formMode === "simple" ? null : "simple";
              paint();
            },
          }),
          el("button", {
            type: "button",
            className: "btn btn-primary",
            text: t(lang, "projects.newAdvancedBtn"),
            onClick: () => {
              localProjState.formMode = localProjState.formMode === "advanced" ? null : "advanced";
              paint();
            },
          }),
        ]),
      ])
    );

    if (localProjState.formMode) {
      host.appendChild(renderNewProjectForm(lang, localProjState.formMode, refresh));
    }

    if (localProjState.projects.length === 0) {
      host.appendChild(el("div", { className: "card muted", text: t(lang, "projects.noItems") }));
      return;
    }

    for (const proj of localProjState.projects) {
      host.appendChild(renderProjectCard(proj, state, refresh));
    }
  }

  refresh();
  return host;
}

function renderNewProjectForm(lang, mode, refresh) {
  const nameIn = el("input", { className: "input", type: "text", required: true });
  const descIn = el("textarea", { className: "textarea" });
  const catSel = selectFromList(
    [["", "—"], ...localProjState.categories.map((c) => [c.id, lang === "en" && c.name_en ? c.name_en : c.name])],
    ""
  );
  const goalSel = selectFromList(
    [["", "—"], ...localProjState.goals.map((g) => [g.id, g.title])],
    ""
  );
  const prioSel = selectFromList(
    ["low", "medium", "high", "urgent"].map((p) => [p, t(lang, `tasks.priority.${p}`)]),
    "medium"
  );
  const startIn = el("input", { className: "input", type: "datetime-local" });
  const endIn = el("input", { className: "input", type: "datetime-local" });

  const fields = [
    field(t(lang, "projects.fields.name"), nameIn),
    field(t(lang, "projects.fields.category"), catSel),
  ];
  if (mode === "advanced") {
    fields.push(
      field(t(lang, "projects.fields.goal"), goalSel),
      field(t(lang, "projects.fields.priority"), prioSel),
      field(t(lang, "projects.fields.startDate"), startIn),
      field(t(lang, "projects.fields.endDate"), endIn)
    );
  }

  return el("section", { className: "card" }, [
    el(
      "form",
      {
        className: "stack-md",
        onSubmit: async (ev) => {
          ev.preventDefault();
          try {
            await apiRequest("/api/projects", {
              method: "POST",
              body: {
                name: nameIn.value,
                description: descIn.value,
                category_id: catSel.value || null,
                goal_id: mode === "advanced" ? goalSel.value || null : null,
                mode,
                priority: mode === "advanced" ? prioSel.value : "medium",
                start_date_utc: mode === "advanced" ? localInputToUtcIso(startIn.value) : null,
                end_date_utc: mode === "advanced" ? localInputToUtcIso(endIn.value) : null,
              },
            });
            localProjState.formMode = null;
            showToast(t(lang, "projects.messages.created"), "success");
            await refresh();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      },
      [
        el("div", { className: "form-grid" }, fields),
        field(t(lang, "projects.fields.description"), descIn),
        el("div", {}, [
          el("button", { type: "submit", className: "btn btn-primary", text: t(lang, "projects.labels.create") }),
        ]),
      ]
    ),
  ]);
}

function renderProjectCard(proj, state, refresh) {
  const lang = state.ui.language;
  const pct = Math.round(proj.progress);
  const isExpanded = localProjState.expandedId === proj.id;

  const msIn = el("input", { className: "input", type: "text", placeholder: t(lang, "projects.labels.addMilestone") });
  const quickTaskIn = el("input", { className: "input", type: "text", placeholder: t(lang, "projects.labels.quickTask") });

  const children = [
    el("div", { className: "card-header", style: "margin-bottom:0.5rem;" }, [
      el("div", {}, [
        el("h3", { className: "card-title", text: proj.name }),
        proj.description ? el("div", { className: "muted", text: proj.description }) : null,
      ]),
      el("div", { className: "row-wrap" }, [
        el("span", { className: "pill", text: t(lang, `projects.mode.${proj.mode}`) }),
        el("span", { className: "pill", text: t(lang, `projects.status.${proj.status}`) }),
        proj.goal_title ? el("span", { className: "pill pill-accent", text: proj.goal_title }) : null,
        el("span", { className: "pill pill-success", text: `${pct}%` }),
        el("button", {
          type: "button",
          className: "btn btn-sm",
          text: isExpanded ? "▲" : "▼",
          onClick: () => {
            localProjState.expandedId = isExpanded ? null : proj.id;
            refresh();
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-sm btn-danger",
          text: t(lang, "projects.labels.delete"),
          onClick: async () => {
            await apiRequest(`/api/projects/${proj.id}`, { method: "DELETE" });
            showToast(t(lang, "projects.messages.deleted"), "success");
            await refresh();
          },
        }),
      ].filter(Boolean)),
    ]),
    el("div", { className: "progress-track" }, el("div", { className: "progress-fill", style: `width:${pct}%;` })),
    el("div", {
      className: "muted",
      style: "margin-top:0.4rem;",
      text: `${t(lang, "projects.labels.linkedTasks")}: ${proj.task_summary.completed}/${proj.task_summary.total}  •  ${t(lang, "projects.labels.milestones")}: ${proj.milestones.filter((m) => m.is_completed).length}/${proj.milestones.length}${proj.end_date_utc ? `  •  ${formatUtcForUi(proj.end_date_utc, state.ui)}` : ""}`,
    }),
  ];

  if (isExpanded) {
    children.push(
      el("div", { className: "task-details-panel" }, [
        el("div", { className: "subpanel" }, [
          el("h4", { className: "subpanel-title", text: t(lang, "projects.labels.milestones") }),
          ...proj.milestones.map((m) =>
            el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
              el("label", { className: "row-wrap", style: "cursor:pointer;" }, [
                el("input", {
                  type: "checkbox",
                  checked: m.is_completed,
                  onChange: async (ev) => {
                    await apiRequest(`/api/milestones/${m.id}`, {
                      method: "PATCH",
                      body: { is_completed: ev.target.checked },
                    });
                    await refresh();
                  },
                }),
                el("span", { className: m.is_completed ? "task-title-done" : "", text: m.title }),
              ]),
              el("button", {
                type: "button",
                className: "btn btn-sm btn-danger",
                text: "×",
                onClick: async () => {
                  await apiRequest(`/api/milestones/${m.id}`, { method: "DELETE" });
                  await refresh();
                },
              }),
            ])
          ),
          el("div", { className: "row-wrap" }, [
            msIn,
            el("button", {
              type: "button",
              className: "btn btn-sm btn-primary",
              text: "+",
              onClick: async () => {
                if (!msIn.value.trim()) return;
                await apiRequest(`/api/projects/${proj.id}/milestones`, {
                  method: "POST",
                  body: { title: msIn.value.trim() },
                });
                await refresh();
              },
            }),
          ]),
        ]),
        el("div", { className: "subpanel" }, [
          el("h4", { className: "subpanel-title", text: t(lang, "projects.labels.linkedTasks") }),
          ...proj.linked_tasks.map((tk) =>
            el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
              el("span", {
                className: tk.status === "completed" ? "task-title-done" : "",
                text: tk.title,
              }),
              el("span", { className: "pill", text: t(lang, `tasks.status.${tk.status}`) }),
            ])
          ),
          el("div", { className: "row-wrap" }, [
            quickTaskIn,
            el("button", {
              type: "button",
              className: "btn btn-sm btn-primary",
              text: "+",
              onClick: async () => {
                if (!quickTaskIn.value.trim()) return;
                await apiRequest("/api/tasks", {
                  method: "POST",
                  body: {
                    title: quickTaskIn.value.trim(),
                    project_id: proj.id,
                    goal_id: proj.goal_id || null,
                    category_id: proj.category_id || null,
                  },
                });
                await refresh();
              },
            }),
          ]),
        ]),
      ])
    );
  }

  return el("section", { className: "card" }, children);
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
