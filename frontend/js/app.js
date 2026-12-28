import { apiRequest, setAuthInvalidHandler } from "./api.js";
import { renderAiFloatingDrawer } from "./components/ai_drawer.js";
import { refreshNotifications, renderNotificationBell } from "./components/notifications.js";
import { renderSidebar } from "./components/sidebar.js";
import { showToast } from "./components/toast.js";
import { t } from "./i18n/index.js";
import { renderAiPage } from "./pages/ai.js";
import { renderAnalyticsPage } from "./pages/analytics.js";
import { renderAuthPage } from "./pages/auth.js";
import { renderCalendarPage } from "./pages/calendar.js";
import { renderDashboardPage } from "./pages/dashboard.js";
import { renderGoalsPage } from "./pages/goals.js";
import { renderHabitsPage } from "./pages/habits.js";
import { renderInboxPage } from "./pages/inbox.js";
import { renderNotesPage } from "./pages/notes.js";
import { renderPlaceholderPage } from "./pages/placeholder.js";
import { renderProjectsPage } from "./pages/projects.js";
import { renderSettingsPage } from "./pages/settings.js";
import { renderTasksPage } from "./pages/tasks.js";
import { clear, el } from "./utils/dom.js";
import { applyUiPreferences, state } from "./utils/store.js";

const rootEl = document.getElementById("app");

const actions = {
  navigate(pageId) {
    state.currentPage = pageId;
    state.mobileMenuOpen = false;
    window.location.hash = `#/${pageId}`;
    render();
  },
  toggleMobileMenu() {
    state.mobileMenuOpen = !state.mobileMenuOpen;
    render();
  },
  toggleLocalTheme() {
    applyUiPreferences({ theme: state.ui.theme === "dark" ? "light" : "dark" });
    render();
  },
  toggleLocalLanguage() {
    const nextLang = state.ui.language === "fa" ? "en" : "fa";
    applyUiPreferences({ language: nextLang, direction: nextLang === "fa" ? "rtl" : "ltr" });
    render();
  },
  async toggleThemePersist() {
    const nextTheme = state.ui.theme === "dark" ? "light" : "dark";
    await actions.updateSettings({ appearance: { theme: nextTheme } });
  },
  async toggleLanguagePersist() {
    const nextLang = state.ui.language === "fa" ? "en" : "fa";
    await actions.updateSettings({ general: { language: nextLang } });
  },
  async updateSettings(patch) {
    const updated = await apiRequest("/api/settings", { method: "PUT", body: patch });
    state.settings = updated;
    applyUiPreferences({
      language: updated.general.language,
      direction: updated.general.language === "fa" ? "rtl" : "ltr",
      timezone: updated.general.timezone,
      calendar: updated.general.calendar,
      week_start: updated.general.week_start,
      theme: updated.appearance.theme,
      primary_color: updated.appearance.primary_color,
      font_size: updated.appearance.font_size,
    });
    render();
  },
  async updateMenuLayout(menuItems) {
    const updatedItems = await apiRequest("/api/settings/menu", {
      method: "PUT",
      body: { menu_items: menuItems },
    });
    state.settings.appearance.menu_items = updatedItems;
    render();
  },
  async lock() {
    try {
      await apiRequest("/api/auth/lock", { method: "POST" });
      state.auth.is_locked = true;
      render();
    } catch (err) {
      showToast(err.message, "error");
    }
  },
  async logout() {
    try {
      await apiRequest("/api/auth/logout", { method: "POST" });
    } catch {
      // ignore if already expired
    }
    state.auth.authenticated = false;
    state.auth.is_locked = false;
    state.auth.csrf_token = null;
    state.settings = null;
    render();
  },
  async refreshAfterAuth() {
    await loadAuthenticatedState();
    render();
  },
};

setAuthInvalidHandler((code) => {
  if (code === "session_locked") {
    state.auth.is_locked = true;
  } else {
    state.auth.authenticated = false;
    state.auth.is_locked = false;
    state.auth.csrf_token = null;
  }
  render();
});

async function loadAuthenticatedState() {
  const [authStatus, uiPrefs, health] = await Promise.all([
    apiRequest("/api/auth/status"),
    apiRequest("/api/settings/ui"),
    apiRequest("/api/system/health"),
  ]);
  state.auth = authStatus;
  state.systemHealth = health;
  applyUiPreferences(uiPrefs);

  if (authStatus.authenticated && !authStatus.is_locked) {
    state.settings = await apiRequest("/api/settings");
    await refreshNotifications();
  }
}

function renderTopbar() {
  const lang = state.ui.language;
  const d = state.systemHealth?.current_date;
  const datePillText = d
    ? state.ui.calendar === "jalali"
      ? `${lang === "fa" ? d.weekday.fa : d.weekday.en}، ${d.jalali.slash}`
      : `${d.weekday.en}, ${d.gregorian.iso}`
    : "";

  return el("header", { className: "topbar" }, [
    el("div", { className: "topbar-start" }, [
      el("button", {
        type: "button",
        className: "btn btn-sm mobile-menu-btn",
        text: t(lang, "topbar.menuToggle"),
        onClick: () => actions.toggleMobileMenu(),
      }),
      el("strong", { text: t(lang, `nav.${state.currentPage}`) }),
    ]),
    el("div", { className: "topbar-end" }, [
      datePillText ? el("span", { className: "pill", text: datePillText }) : null,
      renderNotificationBell(state),
      el("button", {
        type: "button",
        className: "btn btn-sm",
        text: state.ui.theme === "dark" ? t(lang, "topbar.themeLight") : t(lang, "topbar.themeDark"),
        onClick: () => actions.toggleThemePersist().catch((e) => showToast(e.message, "error")),
      }),
      el("button", {
        type: "button",
        className: "btn btn-sm",
        text: t(lang, "topbar.switchLang"),
        onClick: () => actions.toggleLanguagePersist().catch((e) => showToast(e.message, "error")),
      }),
    ]),
  ]);
}

function renderPageContent() {
  if (state.currentPage === "dashboard") {
    return renderDashboardPage(state, actions);
  }
  if (state.currentPage === "calendar") {
    return renderCalendarPage(state);
  }
  if (state.currentPage === "tasks") {
    return renderTasksPage(state);
  }
  if (state.currentPage === "goals") {
    return renderGoalsPage(state);
  }
  if (state.currentPage === "projects") {
    return renderProjectsPage(state);
  }
  if (state.currentPage === "habits") {
    return renderHabitsPage(state);
  }
  if (state.currentPage === "notes") {
    return renderNotesPage(state);
  }
  if (state.currentPage === "inbox") {
    return renderInboxPage(state);
  }
  if (state.currentPage === "analytics") {
    return renderAnalyticsPage(state);
  }
  if (state.currentPage === "ai") {
    return renderAiPage(state);
  }
  if (state.currentPage === "settings") {
    return renderSettingsPage(state, actions);
  }
  return renderPlaceholderPage(state.currentPage, state);
}

function render() {
  clear(rootEl);
  if (!state.auth.is_configured || !state.auth.authenticated || state.auth.is_locked) {
    rootEl.appendChild(renderAuthPage(state, actions));
    return;
  }

  const overlay = el("div", {
    className: state.mobileMenuOpen ? "sidebar-overlay open" : "sidebar-overlay",
    onClick: () => {
      state.mobileMenuOpen = false;
      render();
    },
  });

  const shell = el("div", { className: "app-shell" }, [
    overlay,
    renderSidebar(state, actions),
    el("div", { className: "main-area" }, [
      renderTopbar(),
      el("main", { className: "page-content" }, renderPageContent()),
    ]),
    renderAiFloatingDrawer(state, actions),
  ]);
  rootEl.appendChild(shell);
}

async function bootstrap() {
  const hashPage = window.location.hash.replace(/^#\/?/, "");
  if (hashPage) {
    state.currentPage = hashPage;
  }
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  try {
    await loadAuthenticatedState();
  } catch (err) {
    showToast(err.message, "error");
  }
  render();
}

window.addEventListener("hashchange", () => {
  const hashPage = window.location.hash.replace(/^#\/?/, "");
  if (hashPage && hashPage !== state.currentPage) {
    state.currentPage = hashPage;
    render();
  }
});

bootstrap();
