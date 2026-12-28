import { apiRequest } from "../api.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";
import { formatUtcForUi, localInputToUtcIso } from "../utils/jalali.js";

const localCalState = {
  view: "week",
  anchorDate: null,
  calendarMode: null,
  data: null,
  availability: null,
  categories: [],
  showEventForm: false,
  showAvailabilityPanel: false,
  showSchedulerPanel: false,
  dailyEnergy: "medium",
  schedulePlan: null,
  approvedIds: new Set(),
};

export function renderCalendarPage(state) {
  const lang = state.ui.language;
  if (!localCalState.calendarMode) {
    localCalState.calendarMode = state.ui.calendar || "jalali";
  }

  const host = el("div", { className: "stack-md" });
  const drawersHost = el("div", { className: "stack-md" });
  const boardHost = el("div", { className: "stack-md" });

  async function refreshCalendar() {
    try {
      const qs = new URLSearchParams({ view: localCalState.view });
      if (localCalState.anchorDate) qs.set("anchor_date", localCalState.anchorDate);
      if (localCalState.calendarMode) qs.set("calendar_mode", localCalState.calendarMode);

      const [viewData, availData, cats] = await Promise.all([
        apiRequest(`/api/calendar/view?${qs.toString()}`),
        apiRequest("/api/availability"),
        apiRequest("/api/categories"),
      ]);
      localCalState.data = viewData;
      localCalState.anchorDate = viewData.anchor_date;
      localCalState.availability = availData;
      localCalState.categories = cats;
      paintAll();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function shiftAnchor(direction) {
    const cur = new Date(`${localCalState.anchorDate}T00:00:00Z`);
    const daysStep =
      localCalState.view === "day" ? 1 : localCalState.view === "week" ? 7 : localCalState.view === "month" ? 30 : 14;
    cur.setUTCDate(cur.getUTCDate() + direction * daysStep);
    localCalState.anchorDate = cur.toISOString().slice(0, 10);
    refreshCalendar();
  }

  function paintToolbar() {
    return el("div", { className: "card" }, [
      el("div", { className: "card-header", style: "margin-bottom:0; flex-wrap:wrap;" }, [
        el("div", { className: "row-wrap" }, [
          el("h1", { style: "margin:0; font-size:1.25rem;", text: t(lang, "calendar.title") }),
          ...["day", "week", "month", "agenda"].map((v) =>
            el("button", {
              type: "button",
              className: localCalState.view === v ? "btn btn-sm btn-primary" : "btn btn-sm",
              text: t(lang, `calendar.views.${v}`),
              onClick: () => {
                localCalState.view = v;
                refreshCalendar();
              },
            })
          ),
        ]),
        el("div", { className: "row-wrap" }, [
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: localCalState.calendarMode === "jalali" ? "شمسی / Jalali" : "میلادی / Gregorian",
            onClick: () => {
              localCalState.calendarMode = localCalState.calendarMode === "jalali" ? "gregorian" : "jalali";
              refreshCalendar();
            },
          }),
          el("button", { type: "button", className: "btn btn-sm", text: t(lang, "calendar.nav.prev"), onClick: () => shiftAnchor(-1) }),
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "calendar.nav.today"),
            onClick: () => {
              localCalState.anchorDate = null;
              refreshCalendar();
            },
          }),
          el("button", { type: "button", className: "btn btn-sm", text: t(lang, "calendar.nav.next"), onClick: () => shiftAnchor(1) }),
          el("button", {
            type: "button",
            className: "btn btn-sm btn-primary",
            text: t(lang, "calendar.actions.newEvent"),
            onClick: () => {
              localCalState.showEventForm = !localCalState.showEventForm;
              paintDrawers();
            },
          }),
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "calendar.actions.availability"),
            onClick: () => {
              localCalState.showAvailabilityPanel = !localCalState.showAvailabilityPanel;
              paintDrawers();
            },
          }),
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "calendar.actions.scheduler"),
            onClick: () => {
              localCalState.showSchedulerPanel = !localCalState.showSchedulerPanel;
              paintDrawers();
            },
          }),
        ]),
      ]),
    ]);
  }

  function paintDrawers() {
    clear(drawersHost);
    if (localCalState.showEventForm) {
      drawersHost.appendChild(renderEventDrawer(lang, refreshCalendar));
    }
    if (localCalState.showAvailabilityPanel) {
      drawersHost.appendChild(renderAvailabilityDrawer(lang, refreshCalendar));
    }
    if (localCalState.showSchedulerPanel) {
      drawersHost.appendChild(renderSchedulerDrawer(lang, state, refreshCalendar, paintDrawers));
    }
  }

  function paintBoard() {
    clear(boardHost);
    const data = localCalState.data;
    if (!data) {
      boardHost.appendChild(el("div", { className: "card muted", text: t(lang, "loading") }));
      return;
    }

    // Unscheduled tasks tray (draggable onto any day)
    boardHost.appendChild(renderUnscheduledTray(lang, data.unscheduled_tasks));

    if (localCalState.view === "agenda") {
      boardHost.appendChild(renderAgendaView(data, state));
      return;
    }

    const gridClass =
      localCalState.view === "day"
        ? "calendar-grid-day"
        : localCalState.view === "month"
          ? "calendar-grid-month"
          : "calendar-grid-week";

    const grid = el("div", { className: gridClass });

    for (const day of data.days) {
      const col = renderDayColumn(day, data, state, refreshCalendar);
      grid.appendChild(col);
    }
    boardHost.appendChild(grid);
  }

  function paintAll() {
    clear(host);
    host.appendChild(paintToolbar());
    paintDrawers();
    host.appendChild(drawersHost);
    paintBoard();
    host.appendChild(boardHost);
  }

  refreshCalendar();
  return host;
}

function renderUnscheduledTray(lang, unscheduled) {
  const pills = unscheduled.map((task) => {
    const chip = el("div", {
      className: "pill",
      draggable: "true",
      style: `cursor:grab; border-inline-start:3px solid ${task.category_color || "var(--accent)"};`,
      text: `${task.title} (${task.estimated_minutes || 45}m)`,
    });
    chip.addEventListener("dragstart", (ev) => {
      ev.dataTransfer.setData(
        "application/json",
        JSON.stringify({ kind: "task", task_id: task.id, estimated_minutes: task.estimated_minutes || 45 })
      );
    });
    return chip;
  });

  return el("section", { className: "card" }, [
    el("div", { style: "font-weight:700; font-size:0.9rem; margin-bottom:0.5rem;", text: t(lang, "calendar.labels.unscheduledTasks") }),
    pills.length > 0
      ? el("div", { className: "row-wrap" }, pills)
      : el("div", { className: "muted", text: t(lang, "calendar.labels.noUnscheduled") }),
  ]);
}

function renderDayColumn(day, data, state, refreshCalendar) {
  const lang = state.ui.language;
  const dual = day.dual_date;
  const isJalali = localCalState.calendarMode === "jalali";
  const primaryLabel = isJalali
    ? `${lang === "fa" ? dual.weekday.fa : dual.weekday.en} ${dual.jalali.day} ${lang === "fa" ? dual.jalali.month_name_fa : dual.jalali.month_name_en}`
    : `${dual.weekday.en} ${dual.gregorian.day} ${dual.gregorian.month_name}`;
  const secondaryLabel = isJalali ? dual.gregorian.iso : dual.jalali.slash;

  const dayEvents = data.events.filter((e) =>
    localDateMatchesUtc(e.start_at_utc, day.date_local, data.timezone)
  );
  const dayBlocks = data.time_blocks.filter((b) =>
    localDateMatchesUtc(b.start_at_utc, day.date_local, data.timezone)
  );
  const dayDeadlines = data.deadlines.filter((d) =>
    localDateMatchesUtc(d.deadline_utc, day.date_local, data.timezone)
  );

  const col = el("div", { className: "calendar-day-col" }, [
    el("div", { className: "calendar-day-header" }, [
      el("strong", { style: "font-size:0.92rem;", text: primaryLabel }),
      el("span", { className: "muted", style: "font-size:0.76rem;", text: secondaryLabel }),
    ]),
  ]);

  if (localCalState.view !== "month") {
    const reservedOrBusy = day.availability.filter((a) => a.availability_type !== "flexible");
    for (const seg of reservedOrBusy) {
      col.appendChild(
        el("div", {
          className: "cal-avail-bar",
          text: `${seg.start_time_local}–${seg.end_time_local} (${seg.availability_type})`,
        })
      );
    }
  }

  for (const ev of dayEvents) {
    col.appendChild(
      el("div", { className: "cal-event" }, [
        el("div", { style: "font-weight:700;", text: ev.title }),
        el("div", { className: "muted", style: "font-size:0.75rem;", text: `${shortLocalTime(ev.start_at_utc, data.timezone)}–${shortLocalTime(ev.end_at_utc, data.timezone)}` }),
      ])
    );
  }

  for (const blk of dayBlocks) {
    const blockEl = el("div", {
      className: "cal-block",
      draggable: "true",
      style: `border-inline-start-color:${blk.category_color || "var(--accent)"};`,
    }, [
      el("div", { style: "font-weight:700;", text: blk.title }),
      el("div", { className: "muted", style: "font-size:0.75rem;", text: `${shortLocalTime(blk.start_at_utc, data.timezone)}–${shortLocalTime(blk.end_at_utc, data.timezone)}` }),
      localCalState.view !== "month"
        ? el("div", { className: "row-wrap" }, [
            el("button", {
              type: "button",
              className: "btn btn-sm",
              style: "padding:0.12rem 0.4rem; font-size:0.75rem;",
              text: "-15m",
              onClick: () => resizeBlock(blk, -15, lang, refreshCalendar),
            }),
            el("button", {
              type: "button",
              className: "btn btn-sm",
              style: "padding:0.12rem 0.4rem; font-size:0.75rem;",
              text: "+15m",
              onClick: () => resizeBlock(blk, 15, lang, refreshCalendar),
            }),
            el("button", {
              type: "button",
              className: "btn btn-sm btn-danger",
              style: "padding:0.12rem 0.4rem; font-size:0.75rem;",
              text: "×",
              onClick: async () => {
                await apiRequest(`/api/time-blocks/${blk.id}`, { method: "DELETE" });
                showToast(t(lang, "calendar.messages.blockDeleted"), "success");
                await refreshCalendar();
              },
            }),
          ])
        : null,
    ].filter(Boolean));

    blockEl.addEventListener("dragstart", (ev) => {
      ev.dataTransfer.setData(
        "application/json",
        JSON.stringify({ kind: "block", block_id: blk.id, start_at_utc: blk.start_at_utc, end_at_utc: blk.end_at_utc })
      );
    });
    col.appendChild(blockEl);
  }

  for (const dl of dayDeadlines) {
    col.appendChild(
      el("div", {
        className: dl.is_overdue ? "cal-deadline overdue" : "cal-deadline",
        text: `${t(lang, "calendar.labels.deadlinePrefix")}: ${dl.title}`,
      })
    );
  }

  if (localCalState.view !== "month" && day.free_slots.length > 0) {
    const firstFree = day.free_slots[0];
    col.appendChild(
      el("div", {
        className: "muted",
        style: "font-size:0.75rem; margin-top:auto;",
        text: `${t(lang, "calendar.labels.freePrefix")}: ${firstFree.start_time_local}–${firstFree.end_time_local}`,
      })
    );
  }

  // Drag & Drop handlers on day column
  col.addEventListener("dragover", (ev) => {
    ev.preventDefault();
    col.classList.add("drop-target");
  });
  col.addEventListener("dragleave", () => col.classList.remove("drop-target"));
  col.addEventListener("drop", async (ev) => {
    ev.preventDefault();
    col.classList.remove("drop-target");
    try {
      const payload = JSON.parse(ev.dataTransfer.getData("application/json"));
      if (payload.kind === "task") {
        const slot = day.free_slots[0];
        const startUtc = slot ? slot.start_at_utc : `${day.date_local}T05:30:00Z`;
        const endDt = new Date(new Date(startUtc).getTime() + (payload.estimated_minutes || 45) * 60000);
        await apiRequest("/api/time-blocks", {
          method: "POST",
          body: {
            task_id: payload.task_id,
            start_at_utc: startUtc,
            end_at_utc: endDt.toISOString().replace(".000Z", "Z"),
            block_source: "manual",
          },
        });
        showToast(t(lang, "calendar.messages.blockCreated"), "success");
      } else if (payload.kind === "block") {
        const oldStart = new Date(payload.start_at_utc);
        const oldEnd = new Date(payload.end_at_utc);
        const durMs = oldEnd.getTime() - oldStart.getTime();
        const targetTime = day.free_slots[0]?.start_time_local || shortLocalTime(payload.start_at_utc, data.timezone);
        const newStartUtc = localInputToUtcIso(`${day.date_local}T${targetTime}`);
        const newEndUtc = new Date(new Date(newStartUtc).getTime() + durMs).toISOString().replace(".000Z", "Z");
        await apiRequest(`/api/time-blocks/${payload.block_id}`, {
          method: "PATCH",
          body: { start_at_utc: newStartUtc, end_at_utc: newEndUtc },
        });
        showToast(t(lang, "calendar.messages.blockMoved"), "success");
      }
      await refreshCalendar();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  return col;
}

async function resizeBlock(blk, deltaMinutes, lang, refreshCalendar) {
  const startMs = new Date(blk.start_at_utc).getTime();
  const endMs = new Date(blk.end_at_utc).getTime() + deltaMinutes * 60000;
  if (endMs - startMs < 15 * 60000) return;
  try {
    await apiRequest(`/api/time-blocks/${blk.id}`, {
      method: "PATCH",
      body: { end_at_utc: new Date(endMs).toISOString().replace(".000Z", "Z") },
    });
    showToast(t(lang, "calendar.messages.blockResized"), "success");
    await refreshCalendar();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderAgendaView(data, state) {
  const items = [
    ...data.events.map((e) => ({ at: e.start_at_utc, kind: "Event", title: e.title, end: e.end_at_utc })),
    ...data.time_blocks.map((b) => ({ at: b.start_at_utc, kind: "Block", title: b.title, end: b.end_at_utc })),
    ...data.deadlines.map((d) => ({ at: d.deadline_utc, kind: "Deadline", title: d.title, end: null })),
  ].sort((a, b) => a.at.localeCompare(b.at));

  return el(
    "section",
    { className: "card stack-sm" },
    items.length === 0
      ? el("div", { className: "muted", text: "—" })
      : items.map((it) =>
          el("div", { className: "session-row" }, [
            el("div", {}, [
              el("strong", { text: it.title }),
              el("div", { className: "muted", text: formatUtcForUi(it.at, state.ui) }),
            ]),
            el("span", { className: "pill", text: it.kind }),
          ])
        )
  );
}

function renderEventDrawer(lang, refreshCalendar) {
  const titleIn = el("input", { className: "input", type: "text", required: true });
  const startIn = el("input", { className: "input", type: "datetime-local", required: true });
  const endIn = el("input", { className: "input", type: "datetime-local", required: true });
  const locIn = el("input", { className: "input", type: "text" });
  const fixedChk = el("input", { type: "checkbox", checked: true });

  return el("section", { className: "card" }, [
    el(
      "form",
      {
        className: "stack-md",
        onSubmit: async (ev) => {
          ev.preventDefault();
          try {
            await apiRequest("/api/calendar/events", {
              method: "POST",
              body: {
                title: titleIn.value,
                start_at_utc: localInputToUtcIso(startIn.value),
                end_at_utc: localInputToUtcIso(endIn.value),
                location: locIn.value,
                is_fixed: fixedChk.checked,
              },
            });
            localCalState.showEventForm = false;
            showToast(t(lang, "calendar.messages.eventCreated"), "success");
            await refreshCalendar();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      },
      [
        el("div", { className: "form-grid" }, [
          field(t(lang, "calendar.labels.eventTitle"), titleIn),
          field(t(lang, "calendar.labels.startTime"), startIn),
          field(t(lang, "calendar.labels.endTime"), endIn),
          field(t(lang, "calendar.labels.location"), locIn),
        ]),
        el("label", { className: "row-wrap" }, [fixedChk, el("span", { text: t(lang, "calendar.labels.fixedEvent") })]),
        el("div", { className: "row-wrap" }, [
          el("button", { type: "submit", className: "btn btn-primary btn-sm", text: t(lang, "calendar.actions.createEvent") }),
        ]),
      ]
    ),
  ]);
}

function renderAvailabilityDrawer(lang, refreshCalendar) {
  const avail = localCalState.availability || { rules: [], exceptions: [] };
  const titleIn = el("input", { className: "input", type: "text", required: true });
  const daySel = selectFromList(
    ["saturday", "sunday", "monday", "tuesday", "wednesday", "thursday", "friday"].map((d) => [d, d]),
    "saturday"
  );
  const startIn = el("input", { className: "input", type: "time", value: "18:00", required: true });
  const endIn = el("input", { className: "input", type: "time", value: "20:00", required: true });
  const typeSel = selectFromList(
    [["busy", "Busy"], ["reserved", "Reserved"], ["flexible", "Flexible"]],
    "reserved"
  );
  const kindSel = selectFromList(
    ["work", "university", "sleep", "rest", "personal", "other"].map((k) => [k, k]),
    "personal"
  );
  const catSel = selectFromList(
    [["", "—"], ...localCalState.categories.map((c) => [c.id, lang === "en" && c.name_en ? c.name_en : c.name])],
    ""
  );

  const excTitle = el("input", { className: "input", type: "text", required: true });
  const excDate = el("input", { className: "input", type: "date", value: localCalState.anchorDate || "", required: true });
  const excStart = el("input", { className: "input", type: "time", value: "08:00", required: true });
  const excEnd = el("input", { className: "input", type: "time", value: "17:00", required: true });
  const excType = selectFromList([["busy", "Busy"], ["flexible", "Flexible"], ["reserved", "Reserved"]], "flexible");

  return el("section", { className: "card stack-md" }, [
    el("h2", { className: "card-title", text: t(lang, "calendar.labels.weeklyRules") }),
    el(
      "div",
      { className: "stack-sm" },
      avail.rules.map((r) =>
        el("div", { className: "session-row" }, [
          el("span", { text: `${r.title} (${r.day_of_week} ${r.start_time_local}–${r.end_time_local} • ${r.availability_type})` }),
          el("button", {
            type: "button",
            className: "btn btn-sm btn-danger",
            text: "×",
            onClick: async () => {
              await apiRequest(`/api/availability/rules/${r.id}`, { method: "DELETE" });
              await refreshCalendar();
            },
          }),
        ])
      )
    ),
    el(
      "form",
      {
        className: "form-grid",
        onSubmit: async (ev) => {
          ev.preventDefault();
          try {
            await apiRequest("/api/availability/rules", {
              method: "POST",
              body: {
                title: titleIn.value,
                day_of_week: daySel.value,
                start_time_local: startIn.value,
                end_time_local: endIn.value,
                availability_type: typeSel.value,
                rule_kind: kindSel.value,
                allowed_category_id: catSel.value || null,
              },
            });
            await refreshCalendar();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      },
      [
        field(t(lang, "calendar.labels.ruleTitle"), titleIn),
        field(t(lang, "calendar.labels.dayOfWeek"), daySel),
        field(t(lang, "calendar.labels.startTime"), startIn),
        field(t(lang, "calendar.labels.endTime"), endIn),
        field(t(lang, "calendar.labels.availType"), typeSel),
        field(t(lang, "calendar.labels.ruleKind"), kindSel),
        field(t(lang, "calendar.labels.allowedCategory"), catSel),
        el("div", { style: "display:flex; align-items:flex-end;" }, [
          el("button", { type: "submit", className: "btn btn-primary btn-sm", text: t(lang, "calendar.actions.addRule") }),
        ]),
      ]
    ),
    el("h3", { className: "card-title", text: t(lang, "calendar.labels.exceptions") }),
    el(
      "div",
      { className: "stack-sm" },
      avail.exceptions.map((ex) =>
        el("div", { className: "session-row" }, [
          el("span", { text: `${ex.title} (${ex.exception_date_local} ${ex.start_time_local}–${ex.end_time_local} • ${ex.availability_type})` }),
          el("button", {
            type: "button",
            className: "btn btn-sm btn-danger",
            text: "×",
            onClick: async () => {
              await apiRequest(`/api/availability/exceptions/${ex.id}`, { method: "DELETE" });
              await refreshCalendar();
            },
          }),
        ])
      )
    ),
    el(
      "form",
      {
        className: "form-grid",
        onSubmit: async (ev) => {
          ev.preventDefault();
          try {
            await apiRequest("/api/availability/exceptions", {
              method: "POST",
              body: {
                title: excTitle.value,
                exception_date_local: excDate.value,
                start_time_local: excStart.value,
                end_time_local: excEnd.value,
                availability_type: excType.value,
              },
            });
            await refreshCalendar();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      },
      [
        field(t(lang, "calendar.labels.ruleTitle"), excTitle),
        field(t(lang, "calendar.labels.exceptionDate"), excDate),
        field(t(lang, "calendar.labels.startTime"), excStart),
        field(t(lang, "calendar.labels.endTime"), excEnd),
        field(t(lang, "calendar.labels.availType"), excType),
        el("div", { style: "display:flex; align-items:flex-end;" }, [
          el("button", { type: "submit", className: "btn btn-primary btn-sm", text: t(lang, "calendar.actions.addException") }),
        ]),
      ]
    ),
  ]);
}

function renderSchedulerDrawer(lang, state, refreshCalendar, paintDrawers) {
  const energySel = selectFromList(
    [
      ["low", t(lang, "calendar.labels.energyLow")],
      ["medium", t(lang, "calendar.labels.energyMedium")],
      ["high", t(lang, "calendar.labels.energyHigh")],
    ],
    localCalState.dailyEnergy
  );
  energySel.addEventListener("change", () => {
    localCalState.dailyEnergy = energySel.value;
  });

  const plan = localCalState.schedulePlan;

  async function runSuggest(endpoint) {
    try {
      const res = await apiRequest(endpoint, {
        method: "POST",
        body: { horizon_days: 7, daily_energy: localCalState.dailyEnergy },
      });
      localCalState.schedulePlan = res;
      localCalState.approvedIds = new Set(res.proposals.map((p) => p.task_id));
      paintDrawers();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  const children = [
    el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
      el("h2", { className: "card-title", text: t(lang, "calendar.actions.scheduler") }),
      el("div", { className: "row-wrap" }, [
        energySel,
        el("button", {
          type: "button",
          className: "btn btn-primary btn-sm",
          text: t(lang, "calendar.actions.suggestSchedule"),
          onClick: () => runSuggest("/api/calendar/schedule/suggest"),
        }),
        el("button", {
          type: "button",
          className: "btn btn-sm",
          text: t(lang, "calendar.actions.checkMissed"),
          onClick: () => runSuggest("/api/calendar/schedule/reschedule-missed"),
        }),
      ]),
    ]),
  ];

  if (plan) {
    children.push(el("h3", { style: "margin:0; font-size:0.95rem;", text: t(lang, "calendar.labels.proposalsTitle") }));
    if (plan.proposals.length === 0) {
      children.push(el("div", { className: "muted", text: t(lang, "calendar.labels.noProposals") }));
    } else {
      for (const p of plan.proposals) {
        const chk = el("input", {
          type: "checkbox",
          checked: localCalState.approvedIds.has(p.task_id),
          onChange: () => {
            if (chk.checked) localCalState.approvedIds.add(p.task_id);
            else localCalState.approvedIds.delete(p.task_id);
          },
        });
        children.push(
          el("div", { className: "session-row" }, [
            el("label", { className: "row-wrap", style: "cursor:pointer;" }, [
              chk,
              el("div", {}, [
                el("strong", { text: p.task_title }),
                el("div", {
                  className: "muted",
                  text: `${formatUtcForUi(p.proposed_start_utc, state.ui)} — ${lang === "fa" ? p.reason_fa : p.rationale}`,
                }),
              ]),
            ]),
          ])
        );
      }
      children.push(
        el("div", {}, [
          el("button", {
            type: "button",
            className: "btn btn-primary btn-sm",
            text: t(lang, "calendar.actions.applyApproved"),
            onClick: async () => {
              const chosen = plan.proposals
                .filter((p) => localCalState.approvedIds.has(p.task_id))
                .map((p) => ({
                  task_id: p.task_id,
                  start_at_utc: p.proposed_start_utc,
                  end_at_utc: p.proposed_end_utc,
                  title: p.task_title,
                  category_id: p.category_id,
                }));
              if (chosen.length === 0) return;
              try {
                await apiRequest("/api/calendar/schedule/apply", {
                  method: "POST",
                  body: { proposals: chosen, source: "scheduler" },
                });
                localCalState.schedulePlan = null;
                showToast(t(lang, "calendar.messages.scheduleApplied"), "success");
                await refreshCalendar();
              } catch (err) {
                showToast(err.message, "error");
              }
            },
          }),
        ])
      );
    }

    if (plan.skipped.length > 0) {
      children.push(el("h3", { style: "margin:0.5rem 0 0; font-size:0.95rem;", text: t(lang, "calendar.labels.skippedTitle") }));
      for (const s of plan.skipped) {
        children.push(
          el("div", { className: "muted", text: `• ${s.task_title}: ${lang === "fa" ? s.reason_fa : s.reason}` })
        );
      }
    }
  }

  return el("section", { className: "card stack-sm" }, children);
}

function localDateMatchesUtc(utcIso, dateLocalStr, timezone) {
  if (!utcIso) return false;
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone || "Asia/Tehran",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date(utcIso));
  const m = Object.fromEntries(parts.map((p) => [p.type, p.value]));
  return `${m.year}-${m.month}-${m.day}` === dateLocalStr;
}

function shortLocalTime(utcIso, timezone) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone || "Asia/Tehran",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(new Date(utcIso));
  const m = Object.fromEntries(parts.map((p) => [p.type, p.value]));
  return `${m.hour}:${m.minute}`;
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
