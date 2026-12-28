import { t } from "../i18n/index.js";
import { el } from "../utils/dom.js";

export function renderDashboardPage(state) {
  const lang = state.ui.language;
  const health = state.systemHealth;
  const d = health?.current_date;

  const jalaliVal = d
    ? `${lang === "fa" ? d.weekday.fa : d.weekday.en} — ${lang === "fa" ? d.jalali.formatted_fa : d.jalali.formatted_en}`
    : "—";
  const gregorianVal = d ? `${d.weekday.en} — ${d.gregorian.formatted}` : "—";
  const timeVal = d?.local_time || "—";
  const versionVal = health ? `v${health.app_version} / DB v${health.schema_version}` : "—";

  return el("div", { className: "stack-md" }, [
    el("section", { className: "card" }, [
      el("div", { className: "card-header" }, [
        el("h2", {
          className: "card-title",
          text: `${t(lang, "dashboard.welcome")}، ${state.auth.display_name || state.auth.username || ""}`,
        }),
        el("span", {
          className: health?.status === "ok" ? "pill pill-success" : "pill pill-warning",
          text: health?.status === "ok" ? t(lang, "dashboard.systemOk") : t(lang, "dashboard.systemDegraded"),
        }),
      ]),
      el("div", { className: "grid-cards" }, [
        metricCard(t(lang, "dashboard.jalaliDate"), jalaliVal),
        metricCard(t(lang, "dashboard.gregorianDate"), gregorianVal),
        metricCard(t(lang, "dashboard.localTime"), timeVal),
        metricCard(t(lang, "dashboard.versions"), versionVal),
      ]),
    ]),
    el("section", { className: "card" }, [
      el("h3", { className: "card-title", style: "margin-bottom:0.5rem;", text: t(lang, "dashboard.sprintNoteTitle") }),
      el("p", { className: "muted", style: "margin:0;", text: t(lang, "dashboard.sprintNoteBody") }),
    ]),
  ]);
}

function metricCard(label, value) {
  return el("div", { className: "card", style: "background:var(--bg-subtle); box-shadow:none;" }, [
    el("div", { className: "muted", text: label }),
    el("div", { style: "font-weight:700; margin-top:0.25rem;", text: value }),
  ]);
}
