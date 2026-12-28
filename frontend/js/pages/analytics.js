import { apiRequest } from "../api.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";

const localAnalyticsState = {
  period: "weekly",
  overview: null,
  achievements: null,
  currentReview: null,
};

export function renderAnalyticsPage(state) {
  const lang = state.ui.language;
  const host = el("div", { className: "stack-md" });

  async function refresh() {
    try {
      const [overview, ach, reviews] = await Promise.all([
        apiRequest(`/api/reports/overview?period=${localAnalyticsState.period}`),
        apiRequest("/api/achievements"),
        apiRequest("/api/weekly-reviews"),
      ]);
      localAnalyticsState.overview = overview;
      localAnalyticsState.achievements = ach;
      if (!localAnalyticsState.currentReview && reviews.length > 0) {
        localAnalyticsState.currentReview = reviews[0];
      }
      paint();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function paint() {
    clear(host);
    const ov = localAnalyticsState.overview;
    const ach = localAnalyticsState.achievements;
    if (!ov) {
      host.appendChild(el("div", { className: "card muted", text: t(lang, "loading") }));
      return;
    }

    host.appendChild(
      el("div", { className: "card-header", style: "margin-bottom:0; flex-wrap:wrap;" }, [
        el("h1", { style: "margin:0; font-size:1.3rem;", text: t(lang, "analytics.title") }),
        el(
          "div",
          { className: "row-wrap" },
          ["daily", "weekly", "monthly"].map((p) =>
            el("button", {
              type: "button",
              className: localAnalyticsState.period === p ? "btn btn-sm btn-primary" : "btn btn-sm",
              text: t(lang, `analytics.periods.${p}`),
              onClick: () => {
                localAnalyticsState.period = p;
                refresh();
              },
            })
          )
        ),
      ])
    );

    const cur = ov.current;
    host.appendChild(
      el("section", { className: "grid-cards" }, [
        kpiCard(t(lang, "analytics.kpis.completedTasks"), String(cur.completed_tasks_count)),
        kpiCard(t(lang, "analytics.kpis.dailyCompletion"), `${ov.daily_plan_completion_pct}%`),
        kpiCard(t(lang, "analytics.kpis.weeklyCompletion"), `${ov.weekly_plan_completion_pct}%`),
        kpiCard(t(lang, "analytics.kpis.overdue"), String(cur.overdue_count)),
        kpiCard(t(lang, "analytics.kpis.timeLogged"), `${cur.total_minutes_logged}m`),
        kpiCard(t(lang, "analytics.kpis.goalsAvg"), `${ov.goals_summary.average_progress}%`),
        kpiCard(t(lang, "analytics.kpis.projectsAvg"), `${ov.projects_summary.average_progress}%`),
        kpiCard(t(lang, "analytics.kpis.habitsAvg"), `${ov.habits_summary.average_adherence_30d_pct}%`),
      ])
    );

    // Time by Category + Est vs Actual + Comparison
    const maxCatMin = Math.max(1, ...cur.time_by_category.map((c) => c.minutes));
    host.appendChild(
      el("section", { className: "grid-cards" }, [
        el("div", { className: "card stack-sm" }, [
          el("h2", { className: "card-title", text: t(lang, "analytics.timeByCategory") }),
          ...(cur.time_by_category.length === 0
            ? [el("div", { className: "muted", text: "—" })]
            : cur.time_by_category.map((c) =>
                el("div", { className: "stack-sm" }, [
                  el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
                    el("span", { text: c.category_name }),
                    el("strong", { text: `${c.minutes}m` }),
                  ]),
                  el(
                    "div",
                    { className: "progress-track" },
                    el("div", {
                      className: "progress-fill",
                      style: `width:${Math.round((c.minutes / maxCatMin) * 100)}%; background:${c.color};`,
                    })
                  ),
                ])
              )),
        ]),
        el("div", { className: "card stack-sm" }, [
          el("h2", { className: "card-title", text: t(lang, "analytics.estVsActual") }),
          el("div", {
            className: "muted",
            text: `${cur.estimated_vs_actual.total_estimated_minutes}m est vs ${cur.estimated_vs_actual.total_actual_minutes}m actual (${cur.estimated_vs_actual.variance_pct}%)`,
          }),
          el("h3", { className: "card-title", style: "margin-top:0.75rem;", text: t(lang, "analytics.comparison") }),
          el("div", {
            className: "muted",
            text: `Δ Tasks: ${ov.comparison.completed_tasks_delta >= 0 ? "+" : ""}${ov.comparison.completed_tasks_delta}  •  Δ Minutes: ${ov.comparison.minutes_logged_delta >= 0 ? "+" : ""}${ov.comparison.minutes_logged_delta}m`,
          }),
        ]),
      ])
    );

    // 9-Step Friday Weekly Review Wizard
    host.appendChild(renderWeeklyReviewPanel(lang, refresh));

    // Motivation & Achievements
    if (ach) {
      host.appendChild(
        el("section", { className: "card stack-sm" }, [
          el("div", { className: "card-header", style: "margin-bottom:0;" }, [
            el("h2", { className: "card-title", text: t(lang, "analytics.achievementsTitle") }),
            el("span", { className: "pill pill-accent", text: `${t(lang, "analytics.level")} ${ach.level} • ${ach.points} ${t(lang, "analytics.points")}` }),
          ]),
          el("div", { className: "row-wrap" }, [
            ...ach.unlocked.map((a) => el("span", { className: "pill pill-success", text: `🏆 ${a.title} (+${a.points})` })),
            ...ach.locked.map((a) => el("span", { className: "pill", text: `🔒 ${a.title}` })),
          ]),
        ])
      );
    }
  }

  refresh();
  return host;
}

function renderWeeklyReviewPanel(lang, refresh) {
  const rev = localAnalyticsState.currentReview;
  const children = [
    el("div", { className: "card-header", style: "margin-bottom:0;" }, [
      el("h2", { className: "card-title", text: t(lang, "analytics.weeklyReviewTitle") }),
      el("button", {
        type: "button",
        className: "btn btn-primary btn-sm",
        text: t(lang, "analytics.startReviewBtn"),
        onClick: async () => {
          localAnalyticsState.currentReview = await apiRequest("/api/weekly-reviews/start", { method: "POST" });
          await refresh();
        },
      }),
    ]),
  ];

  if (rev) {
    const sd = rev.steps_data;
    const adjIn = el("textarea", {
      className: "textarea",
      value: sd.step_8_adjustments || "",
      placeholder: "اصلاحات برنامه هفته آینده...",
    });

    children.push(
      el("div", { className: "muted", text: `Week: ${rev.week_start_local} .. ${rev.week_end_local} (Step ${rev.current_step}/9)` }),
      el("div", { className: "grid-cards" }, [
        el("div", { className: "subpanel" }, [
          el("strong", { text: `1. Completed Tasks (${(sd.step_1_completed_tasks || []).length})` }),
          el("strong", { text: `2. Overdue Tasks (${(sd.step_2_overdue_tasks || []).length})` }),
          el("strong", { text: `3. Active Goals (${(sd.step_3_goals_and_projects?.goals || []).length})` }),
          el("strong", { text: `4. Habits Tracked (${(sd.step_4_habits || []).length})` }),
        ]),
        el("div", { className: "subpanel" }, [
          el("strong", { text: `5. Time Categories (${(sd.step_5_time_analysis || []).length})` }),
          el("strong", { text: `6. Next Week Capacity: ${sd.step_6_next_week_capacity?.free_hours || 0}h free` }),
          el("strong", { text: `7. AI Suggestions (${(sd.step_7_ai_suggestions || []).length})` }),
        ]),
      ]),
      adjIn,
      el("div", { className: "row-wrap" }, [
        el("button", {
          type: "button",
          className: "btn btn-sm",
          text: "Save Step 8",
          onClick: async () => {
            localAnalyticsState.currentReview = await apiRequest(`/api/weekly-reviews/${rev.id}`, {
              method: "PATCH",
              body: { current_step: 8, adjustments_note: adjIn.value },
            });
            await refresh();
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-primary btn-sm",
          disabled: rev.is_confirmed,
          text: rev.is_confirmed ? "✓ Confirmed" : t(lang, "analytics.confirmReviewBtn"),
          onClick: async () => {
            localAnalyticsState.currentReview = await apiRequest(`/api/weekly-reviews/${rev.id}/confirm`, {
              method: "POST",
              body: { summary_notes: adjIn.value },
            });
            showToast(t(lang, "analytics.reviewConfirmed"), "success");
            await refresh();
          },
        }),
      ])
    );
  }

  return el("section", { className: "card stack-sm" }, children);
}

function kpiCard(label, value) {
  return el("div", { className: "card" }, [
    el("div", { className: "muted", text: label }),
    el("div", { style: "font-size:1.25rem; font-weight:700; margin-top:0.2rem;", text: value }),
  ]);
}
