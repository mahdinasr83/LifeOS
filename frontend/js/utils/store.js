const listeners = new Set();

export const state = {
  auth: {
    is_configured: false,
    authenticated: false,
    is_locked: false,
    username: null,
    display_name: null,
    csrf_token: null,
    auto_lock_minutes: 15,
  },
  ui: {
    language: "fa",
    direction: "rtl",
    timezone: "Asia/Tehran",
    calendar: "jalali",
    week_start: "saturday",
    theme: "light",
    primary_color: "#2563eb",
    font_size: "medium",
  },
  settings: null,
  systemHealth: null,
  currentPage: "dashboard",
  mobileMenuOpen: false,
};

export function applyUiPreferences(ui) {
  Object.assign(state.ui, ui);
  const root = document.documentElement;
  root.lang = state.ui.language;
  root.dir = state.ui.language === "fa" ? "rtl" : "ltr";
  root.setAttribute("data-theme", state.ui.theme || "light");
  root.setAttribute("data-font-size", state.ui.font_size || "medium");
  if (state.ui.primary_color) {
    root.style.setProperty("--accent", state.ui.primary_color);
  }
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function notify() {
  for (const fn of listeners) {
    fn(state);
  }
}
