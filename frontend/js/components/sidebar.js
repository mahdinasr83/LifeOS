import { el, svgIcon } from "../utils/dom.js";
import { t } from "../i18n/index.js";

const NAV_ICONS = {
  dashboard: ["M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z", "M9 22V12h6v10"],
  calendar: ["M8 2v4", "M16 2v4", "M3 10h18", "M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"],
  tasks: ["M9 11l3 3L22 4", "M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"],
  goals: ["M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2z", "M12 6a6 6 0 1 0 6 6", "M12 10a2 2 0 1 0 2 2"],
  projects: ["M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"],
  habits: ["M22 12h-4l-3 9L9 3l-3 9H2"],
  notes: ["M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z", "M14 2v6h6"],
  inbox: ["M22 12h-6l-2 3h-4l-2-3H2", "M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"],
  analytics: ["M18 20V10", "M12 20V4", "M6 20v-6"],
  ai: ["M12 2l2.4 7.4H22l-6.2 4.5 2.4 7.4L12 16.8l-6.2 4.5 2.4-7.4L2 9.4h7.6z"],
  settings: ["M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.604.852.997 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"],
};

export function renderSidebar(state, actions) {
  const lang = state.ui.language;
  const menuItems = (state.settings?.appearance?.menu_items || [
    { id: "dashboard", visible: true, order: 1 },
    { id: "calendar", visible: true, order: 2 },
    { id: "tasks", visible: true, order: 3 },
    { id: "goals", visible: true, order: 4 },
    { id: "projects", visible: true, order: 5 },
    { id: "habits", visible: true, order: 6 },
    { id: "notes", visible: true, order: 7 },
    { id: "inbox", visible: true, order: 8 },
    { id: "analytics", visible: true, order: 9 },
    { id: "ai", visible: true, order: 10 },
    { id: "settings", visible: true, order: 11 },
  ])
    .filter((item) => item.visible || item.id === "settings")
    .slice()
    .sort((a, b) => a.order - b.order);

  const navButtons = menuItems.map((item) => {
    const active = state.currentPage === item.id;
    const icon = el("span", { className: "nav-icon" }, svgIcon(NAV_ICONS[item.id] || NAV_ICONS.dashboard));
    return el(
      "button",
      {
        type: "button",
        className: active ? "nav-item active" : "nav-item",
        onClick: () => actions.navigate(item.id),
      },
      [icon, el("span", { text: t(lang, `nav.${item.id}`) })]
    );
  });

  return el("aside", { className: state.mobileMenuOpen ? "sidebar open" : "sidebar" }, [
    el("div", { className: "sidebar-brand" }, [
      el("img", { src: "/assets/icons/lifeos.svg", alt: "LifeOS" }),
      el("div", {}, [
        el("div", { className: "sidebar-brand-title", text: t(lang, "appName") }),
        el("div", { className: "sidebar-brand-sub", text: t(lang, "appTagline") }),
      ]),
    ]),
    el("nav", { className: "sidebar-nav" }, navButtons),
    el("div", { className: "sidebar-footer" }, [
      el(
        "button",
        {
          type: "button",
          className: "sidebar-user-btn",
          onClick: () => {
            state.scrollToAccount = true;
            actions.navigate("settings");
          },
        },
        [
          svgIcon(["M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2", "M12 7a4 4 0 1 0 0-8 4 4 0 0 0 0 8z"], 18),
          el("div", { style: "min-width:0;" }, [
            el("div", { style: "font-weight:700; font-size:0.86rem;", text: state.auth.display_name || state.auth.username || "" }),
            el("div", { className: "muted", style: "font-size:0.74rem;", text: t(lang, "settings.security.changePasswordTitle") }),
          ]),
        ]
      ),
      el("div", { className: "row-wrap" }, [
        el("button", { type: "button", className: "btn btn-sm", style: "flex:1;", onClick: actions.lock }, t(lang, "topbar.lock")),
        el("button", { type: "button", className: "btn btn-sm btn-danger", style: "flex:1;", onClick: actions.logout }, t(lang, "topbar.logout")),
      ]),
    ]),
  ]);
}
