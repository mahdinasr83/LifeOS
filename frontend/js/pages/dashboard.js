import { apiRequest } from "../api.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";
import { formatUtcForUi, localInputToUtcIso } from "../utils/jalali.js";

const dashState = {
  targetDate: null,
  summary: null,
  showCustomizer: false,
  quickKind: "task",
};

export function renderDashboardPage(state, actions) {
  const lang = state.ui.language;
  const host = el("div", { className: "stack-md" });

  async function refresh() {
    try {
      const qs = dashState.targetDate ? `?date=${encodeURIComponent(dashState.targetDate)}` : "";
      const data = await apiRequest(`/api/dashboard/summary${qs}`);
      dashState.summary = data;
      dashState.targetDate = data.target_date_local;
      paint();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function shiftDate(days) {
    const base = new Date(`${dashState.targetDate}T00:00:00Z`);
    base.setUTCDate(base.getUTCDate() + days);
    dashState.targetDate = base.toISOString().slice(0, 10);
    refresh();
  }

  function paint() {
    clear(host);
    const data = dashState.summary;
    if (!data) {
      host.appendChild(el("div", { className: "card muted", text: t(lang, "loading") }));
      return;
    }

    const d = data.date_info;
    const jalaliText = `${lang === "fa" ? d.weekday.fa : d.weekday.en} — ${lang === "fa" ? d.jalali.formatted_fa : d.jalali.formatted_en}`;
    const gregorianText = `${d.weekday.en} — ${d.gregorian.formatted}`;

    // Top Welcome + Date Navigator
    host.appendChild(
      el("section", { className: "card" }, [
        el("div", { className: "card-header", style: "flex-wrap:wrap; margin-bottom:0.65rem;" }, [
          el("div", {}, [
            el("h1", {
              style: "margin:0; font-size:1.25rem;",
              text: `${t(lang, "dashboard.welcome")}، ${state.auth.display_name || state.auth.username || ""}`,
            }),
            el("div", { className: "muted", text: `${jalaliText}  |  ${gregorianText}${d.local_time ? `  •  ${d.local_time}` : ""}` }),
          ]),
          el("div", { className: "row-wrap" }, [
            el("button", { type: "button", className: "btn btn-sm", text: t(lang, "dashboard.prevDay"), onClick: () => shiftDate(-1) }),
            el("button", {
              type: "button",
              className: "btn btn-sm",
              text: t(lang, "dashboard.today"),
              onClick: () => {
                dashState.targetDate = null;
                refresh();
              },
            }),
            el("button", { type: "button", className: "btn btn-sm", text: t(lang, "dashboard.nextDay"), onClick: () => shiftDate(1) }),
            el("button", {
              type: "button",
              className: "btn btn-sm",
              text: t(lang, "dashboard.customizeWidgets"),
              onClick: () => {
                dashState.showCustomizer = !dashState.showCustomizer;
                paint();
              },
            }),
          ]),
        ]),
        data.active_timer
          ? el("div", { className: "session-row", style: "background:var(--accent-soft);" }, [
              el("strong", { text: `⏱ ${t(lang, "dashboard.activeTimer")}: ${data.active_timer.task_title}` }),
              el("button", {
                type: "button",
                className: "btn btn-sm btn-danger",
                text: t(lang, "dashboard.stopTimer"),
                onClick: async () => {
                  await apiRequest(`/api/tasks/${data.active_timer.task_id}/timer/stop`, { method: "POST", body: { note: "" } });
                  await refresh();
                },
              }),
            ])
          : null,
      ].filter(Boolean))
    );

    if (dashState.showCustomizer) {
      host.appendChild(renderWidgetCustomizer(data.widgets, lang, refresh));
    }

    const visibleWidgets = (data.widgets || [])
      .filter((w) => w.visible)
      .slice()
      .sort((a, b) => a.order - b.order);

    const widgetGrid = el("div", { className: "grid-cards" });
    for (const w of visibleWidgets) {
      const node = renderWidget(w.id, data, state, actions, refresh);
      if (w.id === "day_summary" || w.id === "quick_add") {
        host.appendChild(node);
      } else {
        widgetGrid.appendChild(node);
      }
    }
    if (widgetGrid.children.length > 0) {
      host.appendChild(widgetGrid);
    }
  }

  refresh();
  return host;
}

function renderWidgetCustomizer(widgets, lang, refresh) {
  const working = widgets.map((w) => ({ ...w }));
  const box = el("section", { className: "card stack-sm" });

  function redraw() {
    clear(box);
    box.appendChild(
      el("div", { className: "card-header", style: "margin-bottom:0.25rem;" }, [
        el("h2", { className: "card-title", text: t(lang, "dashboard.customizeWidgets") }),
        el("button", {
          type: "button",
          className: "btn btn-primary btn-sm",
          text: t(lang, "dashboard.saveWidgets"),
          onClick: async () => {
            await apiRequest("/api/dashboard/widgets", { method: "PUT", body: { widgets: working } });
            dashState.showCustomizer = false;
            await refresh();
          },
        }),
      ])
    );
    working.forEach((w, idx) => {
      box.appendChild(
        el("div", { className: "menu-editor-row" }, [
          el("span", { text: t(lang, `dashboard.widgets.${w.id}`) }),
          el("div", { className: "row-wrap" }, [
            el("input", {
              type: "checkbox",
              checked: w.visible,
              onChange: (ev) => {
                w.visible = ev.target.checked;
              },
            }),
            el("button", {
              type: "button",
              className: "btn btn-sm",
              disabled: idx === 0,
              text: "↑",
              onClick: () => {
                [working[idx - 1], working[idx]] = [working[idx], working[idx - 1]];
                working.forEach((item, i) => (item.order = i + 1));
                redraw();
              },
            }),
            el("button", {
              type: "button",
              className: "btn btn-sm",
              disabled: idx === working.length - 1,
              text: "↓",
              onClick: () => {
                [working[idx + 1], working[idx]] = [working[idx], working[idx + 1]];
                working.forEach((item, i) => (item.order = i + 1));
                redraw();
              },
            }),
          ]),
        ])
      );
    });
  }
  redraw();
  return box;
}

function renderWidget(widgetId, data, state, actions, refresh) {
  const lang = state.ui.language;

  if (widgetId === "day_summary") {
    const s = data.day_summary;
    return el("section", { className: "grid-cards" }, [
      statTile(t(lang, "dashboard.widgets.today_tasks"), `${s.today_tasks_completed}/${s.today_tasks_total} (${s.today_completion_pct}%)`),
      statTile(t(lang, "dashboard.widgets.overdue_tasks"), String(s.overdue_count)),
      statTile(t(lang, "dashboard.widgets.daily_habits"), `${s.habits_completed}/${s.habits_total}`),
      statTile(t(lang, "dashboard.loggedToday"), `${s.logged_minutes_today} ${t(lang, "tasks.badges.minuteShort")}`),
    ]);
  }

  if (widgetId === "quick_add") {
    const kindSel = el("select", { className: "select", style: "max-width:160px;" }, [
      el("option", { value: "task", text: t(lang, "dashboard.quickAddTask") }),
      el("option", { value: "note", text: t(lang, "dashboard.quickAddNote") }),
      el("option", { value: "event", text: t(lang, "dashboard.quickAddEvent") }),
    ]);
    kindSel.value = dashState.quickKind;
    const titleIn = el("input", { className: "input", type: "text", required: true, placeholder: t(lang, "dashboard.quickAddPlaceholder") });
    const startIn = el("input", { className: "input", type: "datetime-local", style: "display:none; max-width:210px;" });
    const endIn = el("input", { className: "input", type: "datetime-local", style: "display:none; max-width:210px;" });

    function toggleEventTimes() {
      const isEv = kindSel.value === "event";
      startIn.style.display = isEv ? "block" : "none";
      endIn.style.display = isEv ? "block" : "none";
    }
    toggleEventTimes();
    kindSel.addEventListener("change", () => {
      dashState.quickKind = kindSel.value;
      toggleEventTimes();
    });

    return el("section", { className: "card" }, [
      el(
        "form",
        {
          className: "row-wrap",
          onSubmit: async (ev) => {
            ev.preventDefault();
            try {
              const body = { kind: kindSel.value, title: titleIn.value };
              if (kindSel.value === "task") {
                body.deadline_utc = `${data.target_date_local}T18:30:00Z`;
              } else if (kindSel.value === "event") {
                body.start_at_utc = localInputToUtcIso(startIn.value);
                body.end_at_utc = localInputToUtcIso(endIn.value);
              }
              await apiRequest("/api/dashboard/quick-add", { method: "POST", body });
              titleIn.value = "";
              await refresh();
            } catch (err) {
              showToast(err.message, "error");
            }
          },
        },
        [
          el("strong", { text: t(lang, "dashboard.quickAddTitle") }),
          kindSel,
          el("div", { style: "flex:1; min-width:200px;" }, titleIn),
          startIn,
          endIn,
          el("button", { type: "submit", className: "btn btn-primary", text: t(lang, "dashboard.quickAddBtn") }),
        ]
      ),
    ]);
  }

  if (widgetId === "today_tasks") {
    return cardList(
      t(lang, "dashboard.widgets.today_tasks"),
      data.today_tasks.map((tk) =>
        el("div", { className: "session-row" }, [
          el("span", { className: tk.status === "completed" ? "task-title-done" : "", text: tk.title }),
          el("div", { className: "row-wrap" }, [
            el("button", {
              type: "button",
              className: "btn btn-sm",
              text: "⏱",
              onClick: async () => {
                try {
                  await apiRequest(`/api/tasks/${tk.id}/timer/start`, { method: "POST" });
                  await refresh();
                } catch (err) {
                  showToast(err.message, "error");
                }
              },
            }),
            el("button", {
              type: "button",
              className: tk.status === "completed" ? "btn btn-sm" : "btn btn-sm btn-primary",
              text: tk.status === "completed" ? "↺" : "✓",
              onClick: async () => {
                await apiRequest(`/api/tasks/${tk.id}`, {
                  method: "PATCH",
                  body: { status: tk.status === "completed" ? "pending" : "completed" },
                });
                await refresh();
              },
            }),
          ]),
        ])
      ),
      lang
    );
  }

  if (widgetId === "today_schedule") {
    return cardList(
      t(lang, "dashboard.widgets.today_schedule"),
      data.today_schedule.map((item) =>
        el("div", { className: "session-row" }, [
          el("strong", { text: item.title }),
          el("span", { className: "muted", text: formatUtcForUi(item.start_at_utc, state.ui) }),
        ])
      ),
      lang
    );
  }

  if (widgetId === "overdue_tasks") {
    return cardList(
      t(lang, "dashboard.widgets.overdue_tasks"),
      data.overdue_tasks.map((tk) =>
        el("div", { className: "session-row" }, [
          el("span", { text: tk.title }),
          el("span", { className: "pill pill-danger", text: t(lang, `tasks.priority.${tk.priority}`) }),
        ])
      ),
      lang
    );
  }

  if (widgetId === "active_goals") {
    return cardList(
      t(lang, "dashboard.widgets.active_goals"),
      data.active_goals.map((g) =>
        el("div", { className: "stack-sm" }, [
          el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
            el("span", { text: g.title }),
            el("strong", { text: `${Math.round(g.computed_progress)}%` }),
          ]),
          el("div", { className: "progress-track" }, el("div", { className: "progress-fill", style: `width:${Math.round(g.computed_progress)}%;` })),
        ])
      ),
      lang
    );
  }

  if (widgetId === "active_projects") {
    return cardList(
      t(lang, "dashboard.widgets.active_projects"),
      data.active_projects.map((p) =>
        el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
          el("span", { text: p.name }),
          el("span", { className: "pill pill-accent", text: `${Math.round(p.progress)}%` }),
        ])
      ),
      lang
    );
  }

  if (widgetId === "daily_habits") {
    return cardList(
      t(lang, "dashboard.widgets.daily_habits"),
      data.daily_habits.map((h) =>
        el("div", { className: "session-row" }, [
          el("span", { text: `${h.title} (${h.current_streak}d)` }),
          el("button", {
            type: "button",
            className: h.completed_on_date ? "btn btn-sm" : "btn btn-sm btn-primary",
            text: h.completed_on_date ? "✓" : "+",
            onClick: async () => {
              await apiRequest("/api/habit-logs", {
                method: "POST",
                body: {
                  habit_id: h.id,
                  log_date_local: data.target_date_local,
                  completed: !h.completed_on_date,
                  value: h.completed_on_date ? 0 : h.target_value,
                },
              });
              await refresh();
            },
          }),
        ])
      ),
      lang
    );
  }

  if (widgetId === "upcoming_events") {
    return cardList(
      t(lang, "dashboard.widgets.upcoming_events"),
      data.upcoming_events.map((ev) =>
        el("div", { className: "session-row" }, [
          el("span", { text: ev.title }),
          el("span", { className: "muted", text: formatUtcForUi(ev.start_at_utc, state.ui) }),
        ])
      ),
      lang
    );
  }

  // ai_suggestions
  return el("section", { className: "card stack-sm" }, [
    el("div", { className: "card-header", style: "margin-bottom:0;" }, [
      el("h3", { className: "card-title", text: t(lang, "dashboard.widgets.ai_suggestions") }),
      el("button", {
        type: "button",
        className: "btn btn-sm",
        text: t(lang, "dashboard.openAiBtn"),
        onClick: () => actions?.navigate("ai"),
      }),
    ]),
    data.ai_suggestions.length === 0
      ? el("div", { className: "muted", text: t(lang, "dashboard.emptyItem") })
      : el(
          "div",
          { className: "stack-sm" },
          data.ai_suggestions.map((s) =>
            el("div", { className: "session-row" }, [
              el("span", { text: s.title }),
              el("div", { className: "row-wrap" }, [
                el("button", {
                  type: "button",
                  className: "btn btn-sm btn-primary",
                  text: "✓",
                  onClick: async () => {
                    try {
                      await apiRequest(`/api/ai/suggestions/${s.id}/approve`, { method: "POST" });
                      await refresh();
                    } catch (err) {
                      showToast(err.message, "error");
                    }
                  },
                }),
                el("button", {
                  type: "button",
                  className: "btn btn-sm",
                  text: "✕",
                  onClick: async () => {
                    try {
                      await apiRequest(`/api/ai/suggestions/${s.id}/reject`, { method: "POST" });
                      await refresh();
                    } catch (err) {
                      showToast(err.message, "error");
                    }
                  },
                }),
              ]),
            ])
          )
        ),
  ]);
}

function statTile(label, value) {
  return el("div", { className: "card" }, [
    el("div", { className: "muted", text: label }),
    el("div", { style: "font-size:1.3rem; font-weight:700; margin-top:0.25rem;", text: value }),
  ]);
}

function cardList(title, items, lang) {
  return el("section", { className: "card stack-sm" }, [
    el("h3", { className: "card-title", text: title }),
    ...(items.length > 0 ? items : [el("div", { className: "muted", text: t(lang, "dashboard.emptyItem") })]),
  ]);
}
