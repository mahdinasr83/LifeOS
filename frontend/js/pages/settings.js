import { apiRequest } from "../api.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";

export function renderSettingsPage(state, actions) {
  const lang = state.ui.language;
  const s = state.settings;
  if (!s) {
    return el("div", { className: "card", text: t(lang, "loading") });
  }

  // Local working copy of menu items for interactive reordering
  let menuItems = s.appearance.menu_items.slice().sort((a, b) => a.order - b.order);

  // Inputs
  const langSelect = selectEl(
    [
      ["fa", t(lang, "settings.fields.langFa")],
      ["en", t(lang, "settings.fields.langEn")],
    ],
    s.general.language
  );
  const calendarSelect = selectEl(
    [
      ["jalali", t(lang, "settings.fields.calJalali")],
      ["gregorian", t(lang, "settings.fields.calGregorian")],
    ],
    s.general.calendar
  );
  const weekStartSelect = selectEl(
    [
      ["saturday", t(lang, "settings.fields.weekSat")],
      ["sunday", t(lang, "settings.fields.weekSun")],
      ["monday", t(lang, "settings.fields.weekMon")],
    ],
    s.general.week_start
  );
  const tzInput = el("input", { className: "input", type: "text", value: s.general.timezone });
  const dateFmtSelect = selectEl(
    [
      ["YYYY/MM/DD", "YYYY/MM/DD"],
      ["YYYY-MM-DD", "YYYY-MM-DD"],
      ["DD/MM/YYYY", "DD/MM/YYYY"],
    ],
    s.general.date_format
  );
  const timeFmtSelect = selectEl([["24h", "24h"], ["12h", "12h"]], s.general.time_format);

  const themeSelect = selectEl(
    [
      ["light", t(lang, "topbar.themeLight")],
      ["dark", t(lang, "topbar.themeDark")],
    ],
    s.appearance.theme
  );
  const colorInput = el("input", {
    className: "input",
    type: "color",
    value: s.appearance.primary_color,
    style: "height:40px; padding:0.2rem;",
  });
  const fontSelect = selectEl(
    [
      ["small", t(lang, "settings.fields.fontSmall")],
      ["medium", t(lang, "settings.fields.fontMedium")],
      ["large", t(lang, "settings.fields.fontLarge")],
    ],
    s.appearance.font_size
  );

  const autoLockInput = el("input", {
    className: "input",
    type: "number",
    min: "0",
    max: "1440",
    value: String(s.security.auto_lock_minutes),
  });
  const notifEnabledChk = el("input", { type: "checkbox", checked: s.notifications.enabled });
  const notifSoundChk = el("input", { type: "checkbox", checked: s.notifications.sound_enabled });
  const dailyReportChk = el("input", { type: "checkbox", checked: s.reports.daily_enabled });
  const weeklyReportChk = el("input", { type: "checkbox", checked: s.reports.weekly_enabled });
  const monthlyReportChk = el("input", { type: "checkbox", checked: s.reports.monthly_enabled });

  const saveAllBtn = el("button", {
    type: "button",
    className: "btn btn-primary",
    text: t(lang, "settings.saveBtn"),
    onClick: async () => {
      saveAllBtn.disabled = true;
      try {
        await actions.updateSettings({
          general: {
            language: langSelect.value,
            timezone: tzInput.value.trim(),
            calendar: calendarSelect.value,
            week_start: weekStartSelect.value,
            date_format: dateFmtSelect.value,
            time_format: timeFmtSelect.value,
          },
          appearance: {
            theme: themeSelect.value,
            primary_color: colorInput.value,
            font_size: fontSelect.value,
          },
          notifications: {
            enabled: notifEnabledChk.checked,
            sound_enabled: notifSoundChk.checked,
          },
          reports: {
            daily_enabled: dailyReportChk.checked,
            weekly_enabled: weeklyReportChk.checked,
            monthly_enabled: monthlyReportChk.checked,
          },
          security: {
            auto_lock_minutes: Number(autoLockInput.value) || 0,
          },
        });
        showToast(t(lang, "settings.savedToast"), "success");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        saveAllBtn.disabled = false;
      }
    },
  });

  // Menu order editor container
  const menuListHost = el("div", { className: "stack-sm" });
  function paintMenuEditor() {
    clear(menuListHost);
    menuItems.forEach((item, idx) => {
      const isSettings = item.id === "settings";
      const chk = el("input", {
        type: "checkbox",
        checked: isSettings ? true : item.visible,
        disabled: isSettings,
        onChange: () => {
          item.visible = chk.checked;
        },
      });
      const upBtn = el("button", {
        type: "button",
        className: "btn btn-sm",
        disabled: idx === 0,
        text: t(lang, "settings.menuEditor.moveUp"),
        onClick: () => {
          [menuItems[idx - 1], menuItems[idx]] = [menuItems[idx], menuItems[idx - 1]];
          menuItems.forEach((m, i) => (m.order = i + 1));
          paintMenuEditor();
        },
      });
      const downBtn = el("button", {
        type: "button",
        className: "btn btn-sm",
        disabled: idx === menuItems.length - 1,
        text: t(lang, "settings.menuEditor.moveDown"),
        onClick: () => {
          [menuItems[idx + 1], menuItems[idx]] = [menuItems[idx], menuItems[idx + 1]];
          menuItems.forEach((m, i) => (m.order = i + 1));
          paintMenuEditor();
        },
      });
      menuListHost.appendChild(
        el("div", { className: "menu-editor-row" }, [
          el("div", { className: "row-wrap" }, [
            el("strong", { text: `${idx + 1}. ${t(lang, `nav.${item.id}`)}` }),
          ]),
          el("div", { className: "row-wrap" }, [
            el("label", { className: "row-wrap", style: "font-size:0.85rem; cursor:pointer;" }, [
              chk,
              el("span", {
                text: isSettings ? t(lang, "settings.menuEditor.lockedVisible") : t(lang, "settings.menuEditor.visible"),
              }),
            ]),
            upBtn,
            downBtn,
          ]),
        ])
      );
    });
  }
  paintMenuEditor();

  const saveMenuBtn = el("button", {
    type: "button",
    className: "btn btn-primary btn-sm",
    text: t(lang, "settings.menuEditor.saveMenuBtn"),
    onClick: async () => {
      saveMenuBtn.disabled = true;
      try {
        await actions.updateMenuLayout(menuItems);
        showToast(t(lang, "settings.menuEditor.menuSavedToast"), "success");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        saveMenuBtn.disabled = false;
      }
    },
  });

  // Change password form
  const curPwInput = el("input", { className: "input", type: "password", required: true });
  const newPwInput = el("input", { className: "input", type: "password", required: true });
  const pwForm = el(
    "form",
    {
      className: "form-grid",
      onSubmit: async (ev) => {
        ev.preventDefault();
        try {
          await apiRequest("/api/auth/change-password", {
            method: "POST",
            body: {
              current_password: curPwInput.value,
              new_password: newPwInput.value,
              revoke_other_sessions: true,
            },
          });
          curPwInput.value = "";
          newPwInput.value = "";
          showToast(t(lang, "settings.security.passwordUpdatedToast"), "success");
          await loadSessions();
        } catch (err) {
          showToast(err.message, "error");
        }
      },
    },
    [
      field(t(lang, "auth.currentPassword"), curPwInput),
      field(t(lang, "auth.newPassword"), newPwInput),
      el("div", { style: "display:flex; align-items:flex-end;" }, [
        el("button", { type: "submit", className: "btn btn-primary", text: t(lang, "settings.security.changePasswordBtn") }),
      ]),
    ]
  );

  // Active sessions viewer
  const sessionsHost = el("div", { className: "stack-sm" }, el("span", { className: "muted", text: t(lang, "loading") }));
  async function loadSessions() {
    try {
      const list = await apiRequest("/api/auth/sessions");
      clear(sessionsHost);
      for (const sess of list) {
        const badges = [];
        if (sess.is_current) {
          badges.push(el("span", { className: "pill pill-success", text: t(lang, "settings.security.currentBadge") }));
        }
        if (sess.is_locked) {
          badges.push(el("span", { className: "pill pill-warning", text: t(lang, "settings.security.lockedBadge") }));
        }
        const revokeBtn = !sess.is_current
          ? el("button", {
              type: "button",
              className: "btn btn-sm btn-danger",
              text: t(lang, "settings.security.revokeBtn"),
              onClick: async () => {
                await apiRequest(`/api/auth/sessions/${sess.id}`, { method: "DELETE" });
                showToast(t(lang, "settings.security.revokedToast"), "success");
                await loadSessions();
              },
            })
          : null;

        sessionsHost.appendChild(
          el("div", { className: "session-row" }, [
            el("div", {}, [
              el("div", { style: "font-weight:600;", text: sess.ip_address || "127.0.0.1" }),
              el("div", { className: "muted", text: sess.user_agent || "Local Session" }),
            ]),
            el("div", { className: "row-wrap" }, [...badges, revokeBtn].filter(Boolean)),
          ])
        );
      }
    } catch (err) {
      clear(sessionsHost);
      sessionsHost.appendChild(el("div", { className: "alert-error", text: err.message }));
    }
  }
  loadSessions();

  return el("div", { className: "stack-md" }, [
    el("div", { className: "card-header", style: "margin-bottom:0;" }, [
      el("h1", { style: "margin:0; font-size:1.3rem;", text: t(lang, "settings.title") }),
      saveAllBtn,
    ]),
    el("section", { className: "card" }, [
      el("h2", { className: "card-title", style: "margin-bottom:1rem;", text: t(lang, "settings.sections.general") }),
      el("div", { className: "form-grid" }, [
        field(t(lang, "settings.fields.language"), langSelect),
        field(t(lang, "settings.fields.calendar"), calendarSelect),
        field(t(lang, "settings.fields.weekStart"), weekStartSelect),
        field(t(lang, "settings.fields.timezone"), tzInput),
        field(t(lang, "settings.fields.dateFormat"), dateFmtSelect),
        field(t(lang, "settings.fields.timeFormat"), timeFmtSelect),
      ]),
    ]),
    el("section", { className: "card" }, [
      el("h2", { className: "card-title", style: "margin-bottom:1rem;", text: t(lang, "settings.sections.appearance") }),
      el("div", { className: "form-grid" }, [
        field(t(lang, "settings.fields.theme"), themeSelect),
        field(t(lang, "settings.fields.primaryColor"), colorInput),
        field(t(lang, "settings.fields.fontSize"), fontSelect),
      ]),
    ]),
    el("section", { className: "card" }, [
      el("div", { className: "card-header" }, [
        el("h2", { className: "card-title", text: t(lang, "settings.sections.menu") }),
        saveMenuBtn,
      ]),
      menuListHost,
    ]),
    el("section", { className: "card" }, [
      el("h2", { className: "card-title", style: "margin-bottom:1rem;", text: t(lang, "settings.sections.notifications") }),
      el("div", { className: "form-grid" }, [
        checkboxField(t(lang, "settings.fields.notifEnabled"), notifEnabledChk),
        checkboxField(t(lang, "settings.fields.notifSound"), notifSoundChk),
        checkboxField(t(lang, "settings.fields.dailyReport"), dailyReportChk),
        checkboxField(t(lang, "settings.fields.weeklyReport"), weeklyReportChk),
        checkboxField(t(lang, "settings.fields.monthlyReport"), monthlyReportChk),
        field(t(lang, "settings.fields.autoLockMinutes"), autoLockInput),
      ]),
    ]),
    el("section", { className: "card stack-md" }, [
      el("h2", { className: "card-title", text: t(lang, "settings.sections.security") }),
      el("h3", { style: "margin:0; font-size:0.95rem;", text: t(lang, "settings.security.changePasswordTitle") }),
      pwForm,
      el("h3", { style: "margin:0.5rem 0 0; font-size:0.95rem;", text: t(lang, "settings.security.sessionsTitle") }),
      sessionsHost,
    ]),
  ]);
}

function selectEl(options, currentValue) {
  const node = el("select", { className: "select" });
  for (const [val, label] of options) {
    const opt = el("option", { value: val, text: label });
    if (val === currentValue) {
      opt.selected = true;
    }
    node.appendChild(opt);
  }
  return node;
}

function field(labelText, control) {
  return el("div", { className: "field" }, [el("label", { text: labelText }), control]);
}

function checkboxField(labelText, checkbox) {
  return el("label", { className: "row-wrap", style: "cursor:pointer; padding:0.4rem 0;" }, [
    checkbox,
    el("span", { text: labelText }),
  ]);
}
