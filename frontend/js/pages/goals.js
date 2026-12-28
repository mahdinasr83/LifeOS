import { apiRequest } from "../api.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";
import { formatUtcForUi, localInputToUtcIso } from "../utils/jalali.js";

const localGoalsState = {
  goals: [],
  categories: [],
  horizonFilter: "",
  showForm: false,
  expandedId: null,
};

export function renderGoalsPage(state) {
  const lang = state.ui.language;
  const host = el("div", { className: "stack-md" });

  async function refresh() {
    try {
      const qs = new URLSearchParams();
      if (localGoalsState.horizonFilter) qs.set("horizon", localGoalsState.horizonFilter);
      const [goals, cats] = await Promise.all([
        apiRequest(`/api/goals?${qs.toString()}`),
        apiRequest("/api/categories"),
      ]);
      localGoalsState.goals = goals;
      localGoalsState.categories = cats;
      paint();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function paint() {
    clear(host);

    const horizonSel = selectFromList(
      [
        ["", t(lang, "goals.allHorizons")],
        ["short_term", t(lang, "goals.horizon.short_term")],
        ["mid_term", t(lang, "goals.horizon.mid_term")],
        ["long_term", t(lang, "goals.horizon.long_term")],
      ],
      localGoalsState.horizonFilter
    );
    horizonSel.addEventListener("change", () => {
      localGoalsState.horizonFilter = horizonSel.value;
      refresh();
    });

    host.appendChild(
      el("div", { className: "card-header", style: "margin-bottom:0; flex-wrap:wrap;" }, [
        el("h1", { style: "margin:0; font-size:1.3rem;", text: t(lang, "goals.title") }),
        el("div", { className: "row-wrap" }, [
          horizonSel,
          el("button", {
            type: "button",
            className: "btn btn-primary",
            text: t(lang, "goals.newBtn"),
            onClick: () => {
              localGoalsState.showForm = !localGoalsState.showForm;
              paint();
            },
          }),
        ]),
      ])
    );

    if (localGoalsState.showForm) {
      host.appendChild(renderNewGoalForm(lang, refresh));
    }

    if (localGoalsState.goals.length === 0) {
      host.appendChild(el("div", { className: "card muted", text: t(lang, "goals.noItems") }));
      return;
    }

    for (const goal of localGoalsState.goals) {
      host.appendChild(renderGoalCard(goal, state, refresh));
    }
  }

  refresh();
  return host;
}

function renderNewGoalForm(lang, refresh) {
  const titleIn = el("input", { className: "input", type: "text", required: true });
  const descIn = el("textarea", { className: "textarea" });
  const horizonSel = selectFromList(
    ["short_term", "mid_term", "long_term"].map((h) => [h, t(lang, `goals.horizon.${h}`)]),
    "short_term"
  );
  const catSel = selectFromList(
    [["", "—"], ...localGoalsState.categories.map((c) => [c.id, lang === "en" && c.name_en ? c.name_en : c.name])],
    ""
  );
  const parentSel = selectFromList(
    [["", "—"], ...localGoalsState.goals.map((g) => [g.id, g.title])],
    ""
  );
  const deadlineIn = el("input", { className: "input", type: "datetime-local" });
  const impIn = el("input", { className: "input", type: "number", min: "1", max: "5", value: "3" });
  const wManual = el("input", { className: "input", type: "number", step: "0.1", min: "0", value: "0.2" });
  const wTasks = el("input", { className: "input", type: "number", step: "0.1", min: "0", value: "0.4" });
  const wMs = el("input", { className: "input", type: "number", step: "0.1", min: "0", value: "0.4" });

  return el("section", { className: "card" }, [
    el(
      "form",
      {
        className: "stack-md",
        onSubmit: async (ev) => {
          ev.preventDefault();
          try {
            await apiRequest("/api/goals", {
              method: "POST",
              body: {
                title: titleIn.value,
                description: descIn.value,
                horizon: horizonSel.value,
                category_id: catSel.value || null,
                parent_goal_id: parentSel.value || null,
                deadline_utc: localInputToUtcIso(deadlineIn.value),
                importance_weight: Number(impIn.value) || 3,
                weight_manual: Number(wManual.value) || 0,
                weight_tasks: Number(wTasks.value) || 0,
                weight_milestones: Number(wMs.value) || 0,
              },
            });
            localGoalsState.showForm = false;
            showToast(t(lang, "goals.messages.created"), "success");
            await refresh();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      },
      [
        el("div", { className: "form-grid" }, [
          field(t(lang, "goals.fields.title"), titleIn),
          field(t(lang, "goals.fields.horizon"), horizonSel),
          field(t(lang, "goals.fields.category"), catSel),
          field(t(lang, "goals.fields.parentGoal"), parentSel),
          field(t(lang, "goals.fields.deadline"), deadlineIn),
          field(t(lang, "goals.fields.importance"), impIn),
          field(t(lang, "goals.fields.wManual"), wManual),
          field(t(lang, "goals.fields.wTasks"), wTasks),
          field(t(lang, "goals.fields.wMilestones"), wMs),
        ]),
        field(t(lang, "goals.fields.description"), descIn),
        el("div", { className: "row-wrap" }, [
          el("button", { type: "submit", className: "btn btn-primary", text: t(lang, "goals.labels.create") }),
        ]),
      ]
    ),
  ]);
}

function renderGoalCard(goal, state, refresh) {
  const lang = state.ui.language;
  const bd = goal.progress_breakdown;
  const pct = Math.round(goal.computed_progress);
  const isExpanded = localGoalsState.expandedId === goal.id;

  const manualInput = el("input", {
    className: "input",
    type: "number",
    min: "0",
    max: "100",
    value: String(goal.manual_progress),
    style: "max-width:95px;",
  });

  const msTitleIn = el("input", { className: "input", type: "text", placeholder: t(lang, "goals.labels.addMilestone") });
  const msWeightIn = el("input", {
    className: "input",
    type: "number",
    min: "0.5",
    step: "0.5",
    value: "1",
    style: "max-width:85px;",
  });

  const children = [
    el("div", { className: "card-header", style: "margin-bottom:0.5rem;" }, [
      el("div", {}, [
        el("h3", { className: "card-title", text: goal.title }),
        goal.description ? el("div", { className: "muted", text: goal.description }) : null,
      ]),
      el("div", { className: "row-wrap" }, [
        el("span", { className: "pill pill-accent", text: t(lang, `goals.horizon.${goal.horizon}`) }),
        el("span", { className: "pill", text: t(lang, `goals.status.${goal.status}`) }),
        el("span", { className: "pill pill-success", text: `${pct}%` }),
        el("button", {
          type: "button",
          className: "btn btn-sm",
          text: isExpanded ? "▲" : "▼",
          onClick: () => {
            localGoalsState.expandedId = isExpanded ? null : goal.id;
            refresh();
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-sm btn-danger",
          text: t(lang, "goals.labels.delete"),
          onClick: async () => {
            await apiRequest(`/api/goals/${goal.id}`, { method: "DELETE" });
            showToast(t(lang, "goals.messages.deleted"), "success");
            await refresh();
          },
        }),
      ]),
    ]),
    el("div", { className: "progress-track" }, el("div", { className: "progress-fill", style: `width:${pct}%;` })),
    el("div", {
      className: "muted",
      style: "margin-top:0.4rem;",
      text: `${t(lang, "goals.fields.manualProgress")}: ${bd.manual_progress}%  •  ${t(lang, "goals.labels.linkedTasks")}: ${bd.tasks_completed}/${bd.tasks_total}  •  ${t(lang, "goals.labels.milestones")}: ${bd.milestones_completed}/${bd.milestones_total}${goal.deadline_utc ? `  •  ${formatUtcForUi(goal.deadline_utc, state.ui)}` : ""}`,
    }),
  ];

  if (isExpanded) {
    children.push(
      el("div", { className: "task-details-panel" }, [
        el("div", { className: "subpanel" }, [
          el("h4", { className: "subpanel-title", text: t(lang, "goals.labels.milestones") }),
          ...goal.milestones.map((m) =>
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
                el("span", { className: m.is_completed ? "task-title-done" : "", text: `${m.title} (×${m.weight})` }),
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
            msTitleIn,
            msWeightIn,
            el("button", {
              type: "button",
              className: "btn btn-sm btn-primary",
              text: "+",
              onClick: async () => {
                if (!msTitleIn.value.trim()) return;
                await apiRequest(`/api/goals/${goal.id}/milestones`, {
                  method: "POST",
                  body: { title: msTitleIn.value.trim(), weight: Number(msWeightIn.value) || 1 },
                });
                await refresh();
              },
            }),
          ]),
        ]),
        el("div", { className: "subpanel" }, [
          el("h4", { className: "subpanel-title", text: t(lang, "goals.fields.manualProgress") }),
          el("div", { className: "row-wrap" }, [
            manualInput,
            el("button", {
              type: "button",
              className: "btn btn-sm",
              text: t(lang, "goals.labels.saveManual"),
              onClick: async () => {
                await apiRequest(`/api/goals/${goal.id}`, {
                  method: "PATCH",
                  body: { manual_progress: Number(manualInput.value) || 0 },
                });
                showToast(t(lang, "goals.messages.updated"), "success");
                await refresh();
              },
            }),
          ]),
          el("div", { className: "muted", text: `${t(lang, "goals.labels.subGoals")}: ${goal.sub_goals.length}  •  ${t(lang, "goals.labels.linkedProjects")}: ${goal.linked_projects.length}` }),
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
