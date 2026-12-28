import { apiRequest } from "../api.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el, svgIcon } from "../utils/dom.js";
import { formatUtcForUi, gregorianPartsToUtcIso, localInputToUtcIso } from "../utils/jalali.js";

const dashState = {
  targetDate: null,
  summary: null,
  weeklyOverview: null,
  showCustomizer: false,
  quickKind: "task",
  quickPriority: "medium",
  quickDeadlineDays: 0, // 0 = today 18:00, 1 = tomorrow, null = none
};

export function renderDashboardPage(state, actions) {
  const lang = state.ui.language;
  const host = el("div", { className: "stack-md" });

  async function refresh() {
    try {
      const qs = dashState.targetDate ? `?date=${encodeURIComponent(dashState.targetDate)}` : "";
      const [data, overview] = await Promise.all([
        apiRequest(`/api/dashboard/summary${qs}`),
        apiRequest("/api/reports/overview?period=weekly").catch(() => null),
      ]);
      dashState.summary = data;
      dashState.weeklyOverview = overview;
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

  function addDaysIso(baseIso, days) {
    const base = new Date(`${baseIso}T00:00:00Z`);
    base.setUTCDate(base.getUTCDate() + days);
    return base.toISOString().slice(0, 10);
  }

  function paint() {
    clear(host);
    const data = dashState.summary;
    if (!data) {
      host.appendChild(el("div", { className: "card muted", text: t(lang, "loading") }));
      return;
    }

    const d = data.date_info;
    const sum = data.day_summary;
    const visibleSet = new Set((data.widgets || []).filter((w) => w.visible).map((w) => w.id));
    const jalaliText = `${lang === "fa" ? d.weekday.fa : d.weekday.en} — ${lang === "fa" ? d.jalali.formatted_fa : d.jalali.formatted_en}`;
    const gregorianText = `${d.gregorian.formatted}`;

    // 1. Creative Task-First Hero Header + Ring Donut Chart
    host.appendChild(
      el("section", { className: "dash-hero stack-md" }, [
        el("div", { className: "dash-hero-grid" }, [
          el("div", { className: "hero-ring-wrap" }, [
            buildCompletionRingSvg(sum.today_completion_pct),
            el("div", { className: "stack-sm", style: "gap:0.25rem;" }, [
              el("h1", {
                style: "margin:0; font-size:1.3rem;",
                text: `${t(lang, "dashboard.welcome")}، ${state.auth.display_name || state.auth.username || ""}`,
              }),
              el("div", {
                className: "muted",
                style: "font-size:0.88rem;",
                text: `${jalaliText}  |  ${gregorianText}${d.local_time ? `  •  ${d.local_time}` : ""}`,
              }),
              el("div", { className: "row-wrap", style: "margin-top:0.2rem;" }, [
                el("span", { className: "pill pill-accent", text: `${t(lang, "analytics.level")} ${data.motivation.level} • ${data.motivation.points} ${t(lang, "analytics.points")}` }),
                sum.overdue_count > 0
                  ? el("span", { className: "pill pill-danger", text: `${sum.overdue_count} ${t(lang, "tasks.badges.overdue")}` })
                  : null,
              ].filter(Boolean)),
            ]),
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
              onClick: () => {
                dashState.showCustomizer = !dashState.showCustomizer;
                paint();
              },
            }, [
              svgIcon(["M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.604.852.997 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"], 15),
              el("span", { text: t(lang, "dashboard.customizeWidgets") }),
            ]),
          ]),
        ]),
        data.active_timer
          ? el("div", { className: "session-row", style: "background:var(--bg-surface); border-color:var(--accent);" }, [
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

    // 2. Clean Visual KPI Strip
    if (visibleSet.has("day_summary")) {
      host.appendChild(
        el("section", { className: "kpi-strip" }, [
          kpiTile(
            svgIcon(["M9 11l3 3L22 4", "M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"], 18),
            "kpi-icon-box",
            t(lang, "dashboard.widgets.today_tasks"),
            `${sum.today_tasks_completed}/${sum.today_tasks_total}`
          ),
          kpiTile(
            svgIcon(["M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z", "M12 9v4", "M12 17h.01"], 18),
            sum.overdue_count > 0 ? "kpi-icon-box danger" : "kpi-icon-box",
            t(lang, "dashboard.widgets.overdue_tasks"),
            String(sum.overdue_count)
          ),
          kpiTile(
            svgIcon(["M22 12h-4l-3 9L9 3l-3 9H2"], 18),
            "kpi-icon-box success",
            t(lang, "dashboard.widgets.daily_habits"),
            `${sum.habits_completed}/${sum.habits_total}`
          ),
          kpiTile(
            svgIcon(["M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2z", "M12 6v6l4 2"], 18),
            "kpi-icon-box warning",
            t(lang, "dashboard.loggedToday"),
            `${sum.logged_minutes_today} ${t(lang, "tasks.badges.minuteShort")}`
          ),
        ])
      );
    }

    // 3. Streamlined Quick Add with inline Priority + 1-Click Deadline Chips
    if (visibleSet.has("quick_add")) {
      host.appendChild(renderQuickAddBar(data, lang, addDaysIso, refresh));
    }

    // 4. Task-First Asymmetric Two-Column Workspace
    const primaryCol = el("div", { className: "dash-primary" });
    const railCol = el("div", { className: "dash-rail" });

    // Primary Col: Overdue Attention + Today's Tasks (Hero) + Today's Timeline
    if (visibleSet.has("overdue_tasks") && data.overdue_tasks.length > 0) {
      primaryCol.appendChild(
        el("section", { className: "card stack-sm", style: "border-color:var(--danger);" }, [
          el("div", { className: "card-header", style: "margin-bottom:0;" }, [
            el("div", { className: "row-wrap" }, [
              svgIcon(["M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z", "M12 9v4", "M12 17h.01"], 17),
              el("h2", { className: "card-title", text: t(lang, "dashboard.widgets.overdue_tasks") }),
            ]),
            el("span", { className: "pill pill-danger", text: String(data.overdue_tasks.length) }),
          ]),
          ...data.overdue_tasks.map((tk) =>
            el("div", { className: "task-focus-row overdue" }, [
              el("div", {}, [
                el("div", { style: "font-weight:700;", text: tk.title }),
                tk.deadline_utc ? el("div", { className: "muted", style: "font-size:0.78rem;", text: formatUtcForUi(tk.deadline_utc, state.ui) }) : null,
              ]),
              el("div", { className: "row-wrap" }, [
                el("span", { className: "pill pill-danger", text: t(lang, `tasks.priority.${tk.priority}`) }),
                el("button", {
                  type: "button",
                  className: "btn btn-sm btn-primary",
                  text: "✓",
                  onClick: async () => {
                    await apiRequest(`/api/tasks/${tk.id}`, { method: "PATCH", body: { status: "completed" } });
                    await refresh();
                  },
                }),
              ]),
            ])
          ),
        ])
      );
    }

    if (visibleSet.has("today_tasks")) {
      primaryCol.appendChild(
        el("section", { className: "card stack-sm" }, [
          el("div", { className: "card-header", style: "margin-bottom:0;" }, [
            el("div", { className: "row-wrap" }, [
              svgIcon(["M9 11l3 3L22 4", "M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"], 18),
              el("h2", { className: "card-title", text: t(lang, "dashboard.focusHeroTitle") }),
            ]),
            el("button", {
              type: "button",
              className: "btn btn-sm",
              text: t(lang, "dashboard.viewAllTasks"),
              onClick: () => actions.navigate("tasks"),
            }),
          ]),
          data.today_tasks.length === 0
            ? el("div", { className: "muted", text: t(lang, "dashboard.emptyItem") })
            : el(
                "div",
                { className: "stack-sm" },
                data.today_tasks.map((tk) => {
                  const isDone = tk.status === "completed";
                  const barColor = tk.category_color || "var(--accent)";
                  return el("div", {
                    className: tk.is_overdue ? "task-focus-row overdue" : "task-focus-row",
                    style: `border-inline-start-color:${barColor}; opacity:${isDone ? "0.65" : "1"};`,
                  }, [
                    el("div", { style: "min-width:0; flex:1;" }, [
                      el("div", {
                        style: "font-weight:700;",
                        className: isDone ? "task-title-done" : "",
                        text: tk.title,
                      }),
                      el("div", { className: "row-wrap", style: "margin-top:0.25rem; gap:0.4rem;" }, [
                        el("span", {
                          className: tk.priority === "urgent" ? "pill pill-danger" : tk.priority === "high" ? "pill pill-warning" : "pill",
                          text: t(lang, `tasks.priority.${tk.priority}`),
                        }),
                        tk.deadline_utc
                          ? el("span", { className: "muted", style: "font-size:0.78rem;", text: formatUtcForUi(tk.deadline_utc, state.ui) })
                          : null,
                      ].filter(Boolean)),
                    ]),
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
                        className: isDone ? "btn btn-sm" : "btn btn-sm btn-primary",
                        text: isDone ? "↺" : "✓",
                        onClick: async () => {
                          await apiRequest(`/api/tasks/${tk.id}`, {
                            method: "PATCH",
                            body: { status: isDone ? "pending" : "completed" },
                          });
                          await refresh();
                        },
                      }),
                    ]),
                  ]);
                })
              ),
        ])
      );
    }

    if (visibleSet.has("today_schedule")) {
      primaryCol.appendChild(
        el("section", { className: "card stack-sm" }, [
          el("div", { className: "card-header", style: "margin-bottom:0;" }, [
            el("div", { className: "row-wrap" }, [
              svgIcon(["M8 2v4", "M16 2v4", "M3 10h18", "M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"], 17),
              el("h2", { className: "card-title", text: t(lang, "dashboard.widgets.today_schedule") }),
            ]),
            el("button", {
              type: "button",
              className: "btn btn-sm",
              text: t(lang, "nav.calendar"),
              onClick: () => actions.navigate("calendar"),
            }),
          ]),
          data.today_schedule.length === 0
            ? el("div", { className: "muted", text: t(lang, "dashboard.emptyItem") })
            : el(
                "div",
                { className: "stack-sm" },
                data.today_schedule.map((item) =>
                  el("div", { className: "session-row" }, [
                    el("strong", { text: item.title }),
                    el("span", { className: "muted", style: "font-size:0.84rem;", text: formatUtcForUi(item.start_at_utc, state.ui) }),
                  ])
                )
              ),
        ])
      );
    }

    // Visual Rail: Weekly Charts + Daily Habits + AI Suggestions + Active Goals/Projects
    railCol.appendChild(renderVisualInsightsCard(data, dashState.weeklyOverview, lang));

    if (visibleSet.has("daily_habits")) {
      railCol.appendChild(
        el("section", { className: "card stack-sm" }, [
          el("div", { className: "card-header", style: "margin-bottom:0;" }, [
            el("h3", { className: "card-title", text: t(lang, "dashboard.widgets.daily_habits") }),
            el("span", { className: "pill pill-success", text: `${sum.habits_completed}/${sum.habits_total}` }),
          ]),
          data.daily_habits.length === 0
            ? el("div", { className: "muted", text: t(lang, "dashboard.emptyItem") })
            : el(
                "div",
                { className: "stack-sm" },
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
                )
              ),
        ])
      );
    }

    if (visibleSet.has("ai_suggestions")) {
      railCol.appendChild(
        el("section", { className: "card stack-sm" }, [
          el("div", { className: "card-header", style: "margin-bottom:0;" }, [
            el("h3", { className: "card-title", text: t(lang, "dashboard.widgets.ai_suggestions") }),
            el("button", {
              type: "button",
              className: "btn btn-sm",
              text: t(lang, "dashboard.openAiBtn"),
              onClick: () => actions.navigate("ai"),
            }),
          ]),
          data.ai_suggestions.length === 0
            ? el("div", { className: "muted", text: t(lang, "dashboard.emptyItem") })
            : el(
                "div",
                { className: "stack-sm" },
                data.ai_suggestions.map((s) =>
                  el("div", { className: "session-row" }, [
                    el("span", { style: "font-size:0.88rem;", text: s.title }),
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
        ])
      );
    }

    if (visibleSet.has("active_goals") || visibleSet.has("active_projects")) {
      const items = [];
      if (visibleSet.has("active_goals")) {
        for (const g of data.active_goals.slice(0, 4)) {
          items.push(
            el("div", { className: "mini-chart-row" }, [
              el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
                el("span", { style: "font-size:0.86rem; font-weight:600;", text: g.title }),
                el("span", { className: "muted", style: "font-size:0.8rem;", text: `${Math.round(g.computed_progress)}%` }),
              ]),
              el("div", { className: "mini-bar-track" }, el("div", { className: "mini-bar-fill", style: `width:${Math.round(g.computed_progress)}%; background:var(--success);` })),
            ])
          );
        }
      }
      if (visibleSet.has("active_projects")) {
        for (const p of data.active_projects.slice(0, 3)) {
          items.push(
            el("div", { className: "mini-chart-row" }, [
              el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
                el("span", { style: "font-size:0.86rem; font-weight:600;", text: p.name }),
                el("span", { className: "pill pill-accent", text: `${Math.round(p.progress)}%` }),
              ]),
              el("div", { className: "mini-bar-track" }, el("div", { className: "mini-bar-fill", style: `width:${Math.round(p.progress)}%;` })),
            ])
          );
        }
      }
      railCol.appendChild(
        el("section", { className: "card stack-sm" }, [
          el("h3", { className: "card-title", text: `${t(lang, "dashboard.widgets.active_goals")} & ${t(lang, "dashboard.widgets.active_projects")}` }),
          ...(items.length > 0 ? items : [el("div", { className: "muted", text: t(lang, "dashboard.emptyItem") })]),
        ])
      );
    }

    if (visibleSet.has("upcoming_events") && data.upcoming_events.length > 0) {
      railCol.appendChild(
        el("section", { className: "card stack-sm" }, [
          el("h3", { className: "card-title", text: t(lang, "dashboard.widgets.upcoming_events") }),
          ...data.upcoming_events.slice(0, 4).map((ev) =>
            el("div", { className: "session-row" }, [
              el("span", { text: ev.title }),
              el("span", { className: "muted", style: "font-size:0.8rem;", text: formatUtcForUi(ev.start_at_utc, state.ui) }),
            ])
          ),
        ])
      );
    }

    host.appendChild(el("div", { className: "dash-workspace" }, [primaryCol, railCol]));
  }

  refresh();
  return host;
}

function renderQuickAddBar(data, lang, addDaysIso, refresh) {
  const kindSel = el("select", { className: "select", style: "max-width:140px;" }, [
    el("option", { value: "task", text: t(lang, "dashboard.quickAddTask") }),
    el("option", { value: "note", text: t(lang, "dashboard.quickAddNote") }),
    el("option", { value: "event", text: t(lang, "dashboard.quickAddEvent") }),
  ]);
  kindSel.value = dashState.quickKind;

  const prioSel = el("select", { className: "select", style: "max-width:115px;" }, [
    el("option", { value: "low", text: t(lang, "tasks.priority.low") }),
    el("option", { value: "medium", text: t(lang, "tasks.priority.medium") }),
    el("option", { value: "high", text: t(lang, "tasks.priority.high") }),
    el("option", { value: "urgent", text: t(lang, "tasks.priority.urgent") }),
  ]);
  prioSel.value = dashState.quickPriority;

  const titleIn = el("input", { className: "input", type: "text", required: true, placeholder: t(lang, "dashboard.quickAddPlaceholder") });
  const startIn = el("input", { className: "input", type: "datetime-local", style: "max-width:195px;" });
  const endIn = el("input", { className: "input", type: "datetime-local", style: "max-width:195px;" });

  const deadlineChipsHost = el("div", { className: "row-wrap", style: "gap:0.35rem;" });
  const eventTimesHost = el("div", { className: "row-wrap", style: "gap:0.35rem;" }, [startIn, endIn]);

  function paintChips() {
    clear(deadlineChipsHost);
    [
      [0, t(lang, "deadlinePicker.todayEvening")],
      [1, t(lang, "deadlinePicker.tomorrowEvening")],
      [null, t(lang, "deadlinePicker.none")],
    ].forEach(([days, label]) => {
      deadlineChipsHost.appendChild(
        el("button", {
          type: "button",
          className: dashState.quickDeadlineDays === days ? "deadline-chip active" : "deadline-chip",
          text: label,
          onClick: () => {
            dashState.quickDeadlineDays = days;
            paintChips();
          },
        })
      );
    });
  }

  function syncVisibility() {
    const k = kindSel.value;
    prioSel.style.display = k === "task" ? "block" : "none";
    deadlineChipsHost.style.display = k === "task" ? "flex" : "none";
    eventTimesHost.style.display = k === "event" ? "flex" : "none";
  }

  kindSel.addEventListener("change", () => {
    dashState.quickKind = kindSel.value;
    syncVisibility();
  });
  prioSel.addEventListener("change", () => {
    dashState.quickPriority = prioSel.value;
  });

  paintChips();
  syncVisibility();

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
              body.priority = prioSel.value;
              if (dashState.quickDeadlineDays !== null) {
                const dateIso = addDaysIso(data.target_date_local, dashState.quickDeadlineDays);
                body.deadline_utc = gregorianPartsToUtcIso(dateIso, "18:00");
              }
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
        kindSel,
        el("div", { style: "flex:1; min-width:200px;" }, titleIn),
        prioSel,
        deadlineChipsHost,
        eventTimesHost,
        el("button", { type: "submit", className: "btn btn-primary", text: t(lang, "dashboard.quickAddBtn") }),
      ]
    ),
  ]);
}

function renderVisualInsightsCard(data, weeklyOverview, lang) {
  const sum = data.day_summary;
  const completed = sum.today_tasks_completed;
  const remaining = Math.max(0, sum.today_tasks_total - completed);
  const overdue = sum.overdue_count;
  const totalSlices = Math.max(1, completed + remaining + overdue);

  const cats = weeklyOverview?.current?.time_by_category || [];
  const maxCatMinutes = Math.max(1, ...cats.map((c) => c.minutes || 0));

  return el("section", { className: "card stack-sm" }, [
    el("h3", { className: "card-title", text: t(lang, "dashboard.analyticsSnapshot") }),
    el("div", { className: "muted", style: "font-size:0.8rem;", text: t(lang, "dashboard.chartTasksStatus") }),
    el("div", { style: "display:flex; height:12px; border-radius:999px; overflow:hidden; background:var(--bg-subtle);" }, [
      el("div", { style: `width:${(completed / totalSlices) * 100}%; background:var(--success);` }),
      el("div", { style: `width:${(remaining / totalSlices) * 100}%; background:var(--accent);` }),
      el("div", { style: `width:${(overdue / totalSlices) * 100}%; background:var(--danger);` }),
    ]),
    el("div", { className: "row-wrap", style: "font-size:0.78rem;" }, [
      el("span", { className: "pill pill-success", text: `${t(lang, "tasks.status.completed")}: ${completed}` }),
      el("span", { className: "pill", text: `${t(lang, "dashboard.remainingTasks")}: ${remaining}` }),
      overdue > 0 ? el("span", { className: "pill pill-danger", text: `${t(lang, "tasks.status.overdue")}: ${overdue}` }) : null,
    ].filter(Boolean)),
    cats.length > 0
      ? el("div", { className: "stack-sm", style: "margin-top:0.35rem;" }, [
          el("div", { className: "muted", style: "font-size:0.8rem;", text: t(lang, "dashboard.chartWeeklyCategory") }),
          ...cats.slice(0, 4).map((c) =>
            el("div", { className: "mini-chart-row" }, [
              el("div", { className: "row-wrap", style: "justify-content:space-between; font-size:0.82rem;" }, [
                el("span", { text: c.category_name }),
                el("span", { className: "muted", text: `${c.minutes} ${t(lang, "tasks.badges.minuteShort")}` }),
              ]),
              el("div", { className: "mini-bar-track" }, el("div", {
                className: "mini-bar-fill",
                style: `width:${Math.round(((c.minutes || 0) / maxCatMinutes) * 100)}%; background:${c.color || "var(--accent)"};`,
              })),
            ])
          ),
        ])
      : null,
  ].filter(Boolean));
}

function buildCompletionRingSvg(pct) {
  const r = 30;
  const circ = 2 * Math.PI * r;
  const clamped = Math.max(0, Math.min(100, pct || 0));
  const offset = circ - (clamped / 100) * circ;

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("width", "78");
  svg.setAttribute("height", "78");
  svg.setAttribute("viewBox", "0 0 78 78");

  const track = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  track.setAttribute("cx", "39");
  track.setAttribute("cy", "39");
  track.setAttribute("r", String(r));
  track.setAttribute("fill", "none");
  track.setAttribute("stroke", "var(--border-subtle)");
  track.setAttribute("stroke-width", "7");

  const prog = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  prog.setAttribute("cx", "39");
  prog.setAttribute("cy", "39");
  prog.setAttribute("r", String(r));
  prog.setAttribute("fill", "none");
  prog.setAttribute("stroke", "var(--accent)");
  prog.setAttribute("stroke-width", "7");
  prog.setAttribute("stroke-linecap", "round");
  prog.setAttribute("stroke-dasharray", String(circ));
  prog.setAttribute("stroke-dashoffset", String(offset));
  prog.setAttribute("transform", "rotate(-90 39 39)");

  const label = document.createElementNS("http://www.w3.org/2000/svg", "text");
  label.setAttribute("x", "39");
  label.setAttribute("y", "44");
  label.setAttribute("text-anchor", "middle");
  label.setAttribute("fill", "var(--text-primary)");
  label.setAttribute("font-size", "14");
  label.setAttribute("font-weight", "700");
  label.textContent = `${Math.round(clamped)}%`;

  svg.appendChild(track);
  svg.appendChild(prog);
  svg.appendChild(label);
  return svg;
}

function kpiTile(iconSvg, iconClass, label, value) {
  return el("div", { className: "stat-kpi" }, [
    el("div", { className: iconClass }, iconSvg),
    el("div", {}, [
      el("div", { className: "muted", style: "font-size:0.78rem;", text: label }),
      el("div", { style: "font-size:1.15rem; font-weight:700;", text: value }),
    ]),
  ]);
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
