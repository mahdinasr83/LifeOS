import { apiRequest } from "../api.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";

const localHabitsState = {
  habits: [],
  categories: [],
  showForm: false,
};

export function renderHabitsPage(state) {
  const lang = state.ui.language;
  const host = el("div", { className: "stack-md" });

  async function refresh() {
    try {
      const [habits, cats] = await Promise.all([
        apiRequest("/api/habits"),
        apiRequest("/api/categories"),
      ]);
      localHabitsState.habits = habits;
      localHabitsState.categories = cats;
      paint();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function paint() {
    clear(host);
    host.appendChild(
      el("div", { className: "card-header", style: "margin-bottom:0;" }, [
        el("h1", { style: "margin:0; font-size:1.3rem;", text: t(lang, "habits.title") }),
        el("button", {
          type: "button",
          className: "btn btn-primary",
          text: t(lang, "habits.newBtn"),
          onClick: () => {
            localHabitsState.showForm = !localHabitsState.showForm;
            paint();
          },
        }),
      ])
    );

    if (localHabitsState.showForm) {
      host.appendChild(renderHabitForm(lang, refresh));
    }

    if (localHabitsState.habits.length === 0) {
      host.appendChild(el("div", { className: "card muted", text: t(lang, "habits.noItems") }));
      return;
    }

    for (const h of localHabitsState.habits) {
      host.appendChild(renderHabitCard(h, lang, refresh));
    }
  }

  refresh();
  return host;
}

function renderHabitForm(lang, refresh) {
  const titleIn = el("input", { className: "input", type: "text", required: true });
  const typeSel = selectFromList(
    [
      ["simple", t(lang, "habits.types.simple")],
      ["quantified", t(lang, "habits.types.quantified")],
    ],
    "simple"
  );
  const unitIn = el("input", { className: "input", type: "text", placeholder: "دقیقه / لیتر" });
  const targetIn = el("input", { className: "input", type: "number", step: "0.5", min: "0.5", value: "30" });
  const freqSel = selectFromList(
    [
      ["daily", t(lang, "habits.freq.daily")],
      ["weekly", t(lang, "habits.freq.weekly")],
    ],
    "daily"
  );
  const daysIn = el("input", { className: "input", type: "number", min: "1", max: "7", value: "7" });
  const remIn = el("input", { className: "input", type: "time" });
  const catSel = selectFromList(
    [["", "—"], ...localHabitsState.categories.map((c) => [c.id, lang === "en" && c.name_en ? c.name_en : c.name])],
    ""
  );

  return el("section", { className: "card" }, [
    el(
      "form",
      {
        className: "stack-md",
        onSubmit: async (ev) => {
          ev.preventDefault();
          try {
            await apiRequest("/api/habits", {
              method: "POST",
              body: {
                title: titleIn.value,
                habit_type: typeSel.value,
                unit: unitIn.value,
                target_value: typeSel.value === "simple" ? 1 : Number(targetIn.value) || 1,
                frequency: freqSel.value,
                target_days_per_week: Number(daysIn.value) || 7,
                reminder_time_local: remIn.value || null,
                category_id: catSel.value || null,
              },
            });
            localHabitsState.showForm = false;
            await refresh();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      },
      [
        el("div", { className: "form-grid" }, [
          field(t(lang, "habits.fields.title"), titleIn),
          field(t(lang, "habits.fields.type"), typeSel),
          field(t(lang, "habits.fields.unit"), unitIn),
          field(t(lang, "habits.fields.targetValue"), targetIn),
          field(t(lang, "habits.fields.frequency"), freqSel),
          field(t(lang, "habits.fields.targetDays"), daysIn),
          field(t(lang, "habits.fields.reminderTime"), remIn),
          field(t(lang, "habits.fields.category"), catSel),
        ]),
        el("div", {}, [
          el("button", { type: "submit", className: "btn btn-primary", text: t(lang, "habits.labels.create") }),
        ]),
      ]
    ),
  ]);
}

function renderHabitCard(habit, lang, refresh) {
  const m = habit.metrics;
  const valInput = el("input", {
    className: "input",
    type: "number",
    step: "0.5",
    min: "0",
    value: String(m.today_value || habit.target_value),
    style: "max-width:95px;",
  });

  const actionEl =
    habit.habit_type === "simple"
      ? el("button", {
          type: "button",
          className: m.today_completed ? "btn btn-sm" : "btn btn-sm btn-primary",
          text: m.today_completed ? t(lang, "habits.labels.doneToday") : t(lang, "habits.labels.checkInToday"),
          onClick: async () => {
            await apiRequest("/api/habit-logs", {
              method: "POST",
              body: { habit_id: habit.id, completed: !m.today_completed },
            });
            await refresh();
          },
        })
      : el("div", { className: "row-wrap" }, [
          valInput,
          el("span", { className: "muted", text: `/ ${habit.target_value} ${habit.unit}` }),
          el("button", {
            type: "button",
            className: "btn btn-sm btn-primary",
            text: t(lang, "habits.labels.logValue"),
            onClick: async () => {
              await apiRequest("/api/habit-logs", {
                method: "POST",
                body: { habit_id: habit.id, value: Number(valInput.value) || 0 },
              });
              await refresh();
            },
          }),
        ]);

  const strip = el(
    "div",
    { className: "habit-strip" },
    m.calendar_30d.map((c) =>
      el("div", {
        className: c.completed ? "habit-cell done" : "habit-cell",
        title: `${c.jalali_slash} (${c.date_local}): ${c.value}`,
      })
    )
  );

  return el("section", { className: "card" }, [
    el("div", { className: "card-header", style: "margin-bottom:0.5rem; flex-wrap:wrap;" }, [
      el("div", {}, [
        el("h3", { className: "card-title", text: habit.title }),
        el("div", {
          className: "muted",
          text: `${t(lang, "habits.labels.streak")}: ${m.current_streak} ${t(lang, "habits.labels.days")}  •  ${t(lang, "habits.labels.bestStreak")}: ${m.longest_streak}  •  ${t(lang, "habits.labels.adherence")}: ${m.adherence_30d_pct}%`,
        }),
      ]),
      el("div", { className: "row-wrap" }, [
        actionEl,
        el("button", {
          type: "button",
          className: "btn btn-sm btn-danger",
          text: t(lang, "habits.labels.delete"),
          onClick: async () => {
            await apiRequest(`/api/habits/${habit.id}`, { method: "DELETE" });
            await refresh();
          },
        }),
      ]),
    ]),
    strip,
  ]);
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
