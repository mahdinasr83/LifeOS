import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";
import {
  JALALI_MONTHS_EN,
  JALALI_MONTHS_FA,
  formatUtcForUi,
  getZonedParts,
  gregorianPartsToUtcIso,
  jalaliMonthDays,
  jalaliToGregorian,
} from "../utils/jalali.js";

/**
 * Interactive bilingual Jalali/Gregorian deadline picker with 1-click quick presets.
 */
export function createSmartDeadlinePicker({
  initialUtc = null,
  uiState,
  allowEmpty = true,
  compact = false,
  onChange = null,
}) {
  const lang = uiState?.language || "fa";
  const tz = uiState?.timezone || "Asia/Tehran";
  let currentUtc = initialUtc || null;
  let calendarMode = uiState?.calendar || "jalali";

  const box = el("div", { className: "deadline-picker-box" });
  const preview = el("div", { className: "muted", style: "font-size:0.82rem;" });
  const controlsHost = el("div", { className: "row-wrap" });

  function notify() {
    if (typeof onChange === "function") onChange(currentUtc);
  }

  function addDaysFromToday(days, defaultTime = "18:00") {
    const nowP = getZonedParts(new Date(), tz);
    const dt = new Date(`${nowP.gIso}T00:00:00Z`);
    dt.setUTCDate(dt.getUTCDate() + days);
    currentUtc = gregorianPartsToUtcIso(dt.toISOString().slice(0, 10), defaultTime);
    paint();
    notify();
  }

  function paint() {
    clear(controlsHost);
    const refParts = getZonedParts(currentUtc || new Date(), tz);

    // Quick preset chips row
    const chips = [
      ["today", t(lang, "deadlinePicker.todayEvening"), () => addDaysFromToday(0, "18:00")],
      ["tomorrow", t(lang, "deadlinePicker.tomorrowEvening"), () => addDaysFromToday(1, "18:00")],
      ["threeDays", t(lang, "deadlinePicker.inThreeDays"), () => addDaysFromToday(3, "18:00")],
      ["nextWeek", t(lang, "deadlinePicker.nextWeek"), () => addDaysFromToday(7, "18:00")],
    ];

    const chipsRow = el("div", { className: "row-wrap" }, [
      ...chips.map(([, lbl, handler]) =>
        el("button", { type: "button", className: "deadline-chip", text: lbl, onClick: handler })
      ),
      allowEmpty
        ? el("button", {
            type: "button",
            className: currentUtc === null ? "deadline-chip active" : "deadline-chip",
            text: t(lang, "deadlinePicker.none"),
            onClick: () => {
              currentUtc = null;
              paint();
              notify();
            },
          })
        : null,
      el("button", {
        type: "button",
        className: "btn btn-sm",
        style: "padding:0.15rem 0.5rem; font-size:0.75rem;",
        text: calendarMode === "jalali" ? "میلادی" : "شمسی",
        onClick: () => {
          calendarMode = calendarMode === "jalali" ? "gregorian" : "jalali";
          paint();
        },
      }),
    ].filter(Boolean));

    controlsHost.appendChild(chipsRow);

    if (!compact || currentUtc !== null) {
      const timeInput = el("input", {
        type: "time",
        className: "input",
        style: "max-width:125px;",
        value: currentUtc ? refParts.timeStr : "18:00",
      });

      if (calendarMode === "jalali") {
        const curJ = refParts.jalali;
        const jySel = el("select", { className: "select", style: "max-width:96px;" });
        for (let y = curJ.year - 1; y <= curJ.year + 5; y += 1) {
          const opt = el("option", { value: String(y), text: String(y) });
          if (y === curJ.year) opt.selected = true;
          jySel.appendChild(opt);
        }

        const jmSel = el("select", { className: "select", style: "max-width:122px;" });
        const monthNames = lang === "fa" ? JALALI_MONTHS_FA : JALALI_MONTHS_EN;
        monthNames.forEach((mName, idx) => {
          const m = idx + 1;
          const opt = el("option", { value: String(m), text: mName });
          if (m === curJ.month) opt.selected = true;
          jmSel.appendChild(opt);
        });

        const jdSel = el("select", { className: "select", style: "max-width:78px;" });
        function populateDays(selectedDay) {
          clear(jdSel);
          const maxD = jalaliMonthDays(Number(jySel.value), Number(jmSel.value));
          const clamped = Math.min(selectedDay, maxD);
          for (let d = 1; d <= maxD; d += 1) {
            const opt = el("option", { value: String(d), text: String(d) });
            if (d === clamped) opt.selected = true;
            jdSel.appendChild(opt);
          }
        }
        populateDays(curJ.day);

        function applyJalali() {
          const y = Number(jySel.value);
          const m = Number(jmSel.value);
          const maxD = jalaliMonthDays(y, m);
          const d = Math.min(Number(jdSel.value) || 1, maxD);
          const g = jalaliToGregorian(y, m, d);
          currentUtc = gregorianPartsToUtcIso(g.iso, timeInput.value || "18:00");
          updatePreview();
          notify();
        }

        jySel.addEventListener("change", () => {
          populateDays(Number(jdSel.value));
          applyJalali();
        });
        jmSel.addEventListener("change", () => {
          populateDays(Number(jdSel.value));
          applyJalali();
        });
        jdSel.addEventListener("change", applyJalali);
        timeInput.addEventListener("change", applyJalali);

        controlsHost.appendChild(
          el("div", { className: "row-wrap" }, [
            jdSel,
            jmSel,
            jySel,
            timeInput,
          ])
        );
      } else {
        const gDateIn = el("input", {
          type: "date",
          className: "input",
          style: "max-width:165px;",
          value: refParts.gIso,
        });
        function applyGregorian() {
          if (!gDateIn.value) {
            currentUtc = null;
          } else {
            currentUtc = gregorianPartsToUtcIso(gDateIn.value, timeInput.value || "18:00");
          }
          updatePreview();
          notify();
        }
        gDateIn.addEventListener("change", applyGregorian);
        timeInput.addEventListener("change", applyGregorian);
        controlsHost.appendChild(el("div", { className: "row-wrap" }, [gDateIn, timeInput]));
      }
    }

    updatePreview();
  }

  function updatePreview() {
    if (!currentUtc) {
      preview.textContent = t(lang, "deadlinePicker.emptyHint");
      return;
    }
    const fa = formatUtcForUi(currentUtc, { calendar: "jalali", lang, timezone: tz });
    const gr = formatUtcForUi(currentUtc, { calendar: "gregorian", lang, timezone: tz });
    preview.textContent = `${t(lang, "deadlinePicker.selectedPrefix")}: ${fa}  (${gr})`;
  }

  box.appendChild(controlsHost);
  box.appendChild(preview);
  paint();

  return {
    el: box,
    getUtcIso: () => currentUtc,
    setUtcIso: (utcIso) => {
      currentUtc = utcIso || null;
      paint();
    },
  };
}
