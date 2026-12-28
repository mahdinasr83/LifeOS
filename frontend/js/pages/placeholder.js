import { t } from "../i18n/index.js";
import { el } from "../utils/dom.js";

export function renderPlaceholderPage(pageId, state) {
  const lang = state.ui.language;
  return el("section", { className: "card" }, [
    el("div", { className: "card-header" }, [
      el("h2", { className: "card-title", text: t(lang, `nav.${pageId}`) }),
      el("span", { className: "pill", text: t(lang, "placeholder.inDevelopment") }),
    ]),
    el("p", { className: "muted", text: t(lang, "placeholder.description") }),
  ]);
}
