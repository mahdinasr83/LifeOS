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

  // Account recovery manager (Recovery Key + Personal Security Question)
  const recoveryHost = el("div", { className: "stack-sm" }, el("span", { className: "muted", text: t(lang, "loading") }));
  async function loadRecoverySection() {
    try {
      const info = await apiRequest("/api/auth/recovery-info");
      clear(recoveryHost);
      const pwForKey = el("input", { className: "input", type: "password", placeholder: t(lang, "auth.currentPassword") });
      const keyResultBox = el("div");
      const pwForQ = el("input", { className: "input", type: "password", required: true });
      const qIn = el("input", { className: "input", type: "text", required: true, value: info.security_question || "" });
      const aIn = el("input", { className: "input", type: "text", required: true });

      recoveryHost.appendChild(
        el("div", { className: "row-wrap" }, [
          el("span", {
            className: info.has_recovery_key ? "pill pill-success" : "pill pill-warning",
            text: info.has_recovery_key ? t(lang, "settings.security.recoveryKeyStatusActive") : t(lang, "settings.security.recoveryKeyStatusNone"),
          }),
          info.has_security_question
            ? el("span", { className: "pill pill-accent", text: `${t(lang, "auth.securityQuestionLabel")}: ${info.security_question}` })
            : null,
        ].filter(Boolean))
      );

      recoveryHost.appendChild(
        el("div", { className: "row-wrap" }, [
          el("div", { style: "flex:1; min-width:180px;" }, pwForKey),
          el("button", {
            type: "button",
            className: "btn btn-sm btn-primary",
            text: t(lang, "settings.security.regenerateKeyBtn"),
            onClick: async () => {
              if (!pwForKey.value) return;
              try {
                const res = await apiRequest("/api/auth/recovery-key/regenerate", {
                  method: "POST",
                  body: { current_password: pwForKey.value },
                });
                pwForKey.value = "";
                clear(keyResultBox);
                keyResultBox.appendChild(
                  el("div", { className: "stack-sm", style: "margin-top:0.4rem;" }, [
                    el("div", { className: "recovery-key-badge", text: res.recovery_key }),
                    el("div", { className: "row-wrap" }, [
                      el("button", {
                        type: "button",
                        className: "btn btn-sm",
                        text: t(lang, "auth.copyKeyBtn"),
                        onClick: () => navigator.clipboard?.writeText(res.recovery_key),
                      }),
                      el("button", {
                        type: "button",
                        className: "btn btn-sm",
                        text: t(lang, "auth.downloadKeyBtn"),
                        onClick: () => {
                          const blob = new Blob([`LifeOS Emergency Recovery Key:\n${res.recovery_key}\n`], { type: "text/plain;charset=utf-8" });
                          const url = URL.createObjectURL(blob);
                          const a = el("a", { href: url, download: "lifeos-recovery-key.txt" });
                          document.body.appendChild(a);
                          a.click();
                          document.body.removeChild(a);
                          URL.revokeObjectURL(url);
                        },
                      }),
                    ]),
                  ])
                );
              } catch (err) {
                showToast(err.message, "error");
              }
            },
          }),
        ])
      );
      recoveryHost.appendChild(keyResultBox);

      recoveryHost.appendChild(
        el(
          "form",
          {
            className: "form-grid",
            style: "margin-top:0.5rem;",
            onSubmit: async (ev) => {
              ev.preventDefault();
              try {
                await apiRequest("/api/auth/security-question", {
                  method: "PUT",
                  body: {
                    current_password: pwForQ.value,
                    security_question: qIn.value,
                    security_answer: aIn.value,
                  },
                });
                pwForQ.value = "";
                aIn.value = "";
                showToast(t(lang, "settings.security.questionSavedToast"), "success");
                await loadRecoverySection();
              } catch (err) {
                showToast(err.message, "error");
              }
            },
          },
          [
            field(t(lang, "auth.currentPassword"), pwForQ),
            field(t(lang, "auth.securityQuestionLabel"), qIn),
            field(t(lang, "auth.securityAnswerLabel"), aIn),
            el("div", { style: "display:flex; align-items:flex-end;" }, [
              el("button", { type: "submit", className: "btn btn-sm", text: t(lang, "settings.security.saveQuestionBtn") }),
            ]),
          ]
        )
      );
    } catch (err) {
      clear(recoveryHost);
      recoveryHost.appendChild(el("div", { className: "alert-error", text: err.message }));
    }
  }
  loadRecoverySection();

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

  // Companion & detailed notification preferences panel
  const companionHost = el("div", { className: "stack-sm" }, el("span", { className: "muted", text: t(lang, "loading") }));
  async function loadCompanionAndNotifs() {
    try {
      const [startup, nprefs] = await Promise.all([
        apiRequest("/api/system/companion/startup"),
        apiRequest("/api/notifications/preferences"),
      ]);
      clear(companionHost);

      const autoChk = el("input", {
        type: "checkbox",
        checked: startup.enabled,
        disabled: !startup.supported,
        onChange: async (ev) => {
          try {
            await apiRequest("/api/system/companion/startup", {
              method: "PUT",
              body: { enabled: ev.target.checked },
            });
            showToast(t(lang, "notifications.prefsSaved"), "success");
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      });
      const winToastChk = el("input", { type: "checkbox", checked: nprefs.windows_enabled });
      const leadIn = el("input", { className: "input", type: "number", min: "0", max: "1440", value: String(nprefs.event_lead_minutes) });
      const sumTimeIn = el("input", { className: "input", type: "time", value: nprefs.daily_summary_time });

      const typeChecks = {};
      for (const k of ["task", "event", "habit", "overdue", "daily_summary", "conflict", "weekly_review"]) {
        typeChecks[k] = el("input", { type: "checkbox", checked: Boolean(nprefs.types?.[k]) });
      }

      companionHost.appendChild(checkboxField(t(lang, "notifications.autostart"), autoChk));
      companionHost.appendChild(checkboxField(t(lang, "notifications.windowsAlerts"), winToastChk));
      companionHost.appendChild(
        el("div", { className: "form-grid" }, [
          field(t(lang, "notifications.leadMinutes"), leadIn),
          field(t(lang, "notifications.dailySummaryTime"), sumTimeIn),
        ])
      );
      companionHost.appendChild(
        el(
          "div",
          { className: "row-wrap" },
          Object.entries(typeChecks).map(([key, chk]) => checkboxField(key, chk))
        )
      );
      companionHost.appendChild(
        el("div", {}, [
          el("button", {
            type: "button",
            className: "btn btn-primary btn-sm",
            text: t(lang, "notifications.savePrefsBtn"),
            onClick: async () => {
              const typesObj = {};
              for (const [k, chk] of Object.entries(typeChecks)) {
                typesObj[k] = chk.checked;
              }
              await apiRequest("/api/notifications/preferences", {
                method: "PUT",
                body: {
                  windows_enabled: winToastChk.checked,
                  event_lead_minutes: Number(leadIn.value) || 0,
                  daily_summary_time: sumTimeIn.value || "08:30",
                  types: typesObj,
                },
              });
              showToast(t(lang, "notifications.prefsSaved"), "success");
            },
          }),
        ])
      );
    } catch (err) {
      clear(companionHost);
      companionHost.appendChild(el("div", { className: "alert-error", text: err.message }));
    }
  }
  loadCompanionAndNotifs();

  // AI settings summary & encrypted key control
  const aiHost = el("div", { className: "stack-sm" }, el("span", { className: "muted", text: t(lang, "loading") }));
  async function loadAiConfig() {
    try {
      const cfg = await apiRequest("/api/ai/config");
      clear(aiHost);
      const enChk = el("input", { type: "checkbox", checked: Boolean(cfg.enabled) });
      const provSel = selectEl(
        [
          ["none", "None (Offline)"],
          ["openai", "OpenAI"],
          ["anthropic", "Anthropic Claude"],
          ["gemini", "Google Gemini"],
          ["ollama", "Ollama (Local)"],
          ["custom", "Custom OpenAI-Compatible"],
        ],
        cfg.provider || "none"
      );
      const modIn = el("input", { className: "input", type: "text", value: cfg.model || "" });
      const provDefaults = {
        none: "",
        openai: "gpt-4o-mini",
        anthropic: "claude-3-5-haiku-latest",
        gemini: "gemini-flash-lite-latest",
        ollama: "llama3.1",
        custom: cfg.model || "",
      };
      provSel.addEventListener("change", () => {
        if (provSel.value in provDefaults) {
          modIn.value = provDefaults[provSel.value];
        }
      });
      const keyIn = el("input", { className: "input", type: "password", placeholder: cfg.api_key_masked || t(lang, "ai.apiKeyPlaceholder") });
      aiHost.appendChild(checkboxField(t(lang, "ai.enabledLabel"), enChk));
      aiHost.appendChild(
        el("div", { className: "form-grid" }, [
          field(t(lang, "ai.providerLabel"), provSel),
          field(t(lang, "ai.modelLabel"), modIn),
        ])
      );
      aiHost.appendChild(
        el("div", { className: "row-wrap" }, [
          el("button", {
            type: "button",
            className: "btn btn-primary btn-sm",
            text: t(lang, "ai.saveConfigBtn"),
            onClick: async () => {
              try {
                await apiRequest("/api/ai/config", {
                  method: "PUT",
                  body: { enabled: enChk.checked, provider: provSel.value, model: modIn.value.trim() },
                });
                showToast(t(lang, "settings.savedToast"), "success");
                await loadAiConfig();
              } catch (err) {
                showToast(err.message, "error");
              }
            },
          }),
          el("div", { style: "flex:1; min-width:180px;" }, keyIn),
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "ai.saveKeyBtn"),
            onClick: async () => {
              if (!keyIn.value.trim()) return;
              try {
                await apiRequest("/api/ai/api-key", { method: "PUT", body: { api_key: keyIn.value.trim() } });
                keyIn.value = "";
                showToast(t(lang, "ai.keySaved"), "success");
                await loadAiConfig();
              } catch (err) {
                showToast(err.message, "error");
              }
            },
          }),
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "ai.testConnBtn"),
            onClick: async () => {
              try {
                const res = await apiRequest("/api/ai/test", { method: "POST" });
                showToast(res.ok ? `${t(lang, "ai.testConnOk")} (${res.reply})` : (res.error_message || t(lang, "ai.testConnFail")), res.ok ? "success" : "error");
              } catch (err) {
                showToast(err.message, "error");
              }
            },
          }),
        ])
      );
    } catch (err) {
      clear(aiHost);
      aiHost.appendChild(el("div", { className: "alert-error", text: err.message }));
    }
  }
  loadAiConfig();

  // Backup & Restore panel
  const backupHost = el("div", { className: "stack-sm" }, el("span", { className: "muted", text: t(lang, "loading") }));
  async function loadBackups() {
    try {
      const history = await apiRequest("/api/backup/history");
      clear(backupHost);

      const destTypeSel = selectEl(
        [
          ["local", t(lang, "backup.destLocal")],
          ["external", t(lang, "backup.destExternal")],
          ["cloud", t(lang, "backup.destCloud")],
        ],
        "local"
      );
      const destPathIn = el("input", { className: "input", type: "text", placeholder: "D:\\LifeOS_Backups" });
      const incAttChk = el("input", { type: "checkbox", checked: true });
      const cloudConsentChk = el("input", { type: "checkbox" });

      backupHost.appendChild(
        el("div", { className: "form-grid" }, [
          field(t(lang, "backup.destType"), destTypeSel),
          field(t(lang, "backup.destPath"), destPathIn),
        ])
      );
      backupHost.appendChild(checkboxField(t(lang, "backup.includeAttachments"), incAttChk));
      backupHost.appendChild(checkboxField(t(lang, "backup.cloudConsent"), cloudConsentChk));
      backupHost.appendChild(
        el("div", {}, [
          el("button", {
            type: "button",
            className: "btn btn-primary btn-sm",
            text: t(lang, "backup.createBtn"),
            onClick: async () => {
              try {
                await apiRequest("/api/backup/create", {
                  method: "POST",
                  body: {
                    destination_type: destTypeSel.value,
                    destination_dir: destPathIn.value.trim() || null,
                    include_attachments: incAttChk.checked,
                    cloud_consent: cloudConsentChk.checked,
                  },
                });
                await loadBackups();
              } catch (err) {
                showToast(err.message, "error");
              }
            },
          }),
        ])
      );

      for (const b of history.slice(0, 8)) {
        backupHost.appendChild(
          el("div", { className: "session-row" }, [
            el("div", {}, [
              el("strong", { text: `${b.backup_type} • ${b.status}` }),
              el("div", { className: "muted", text: `${b.file_path} (${Math.round(b.size_bytes / 1024)} KB)` }),
            ]),
            el("div", { className: "row-wrap" }, [
              el("button", {
                type: "button",
                className: "btn btn-sm",
                text: t(lang, "backup.verifyBtn"),
                onClick: async () => {
                  try {
                    await apiRequest("/api/backup/verify", { method: "POST", body: { backup_id: b.id } });
                    showToast(t(lang, "backup.verifiedOk"), "success");
                    await loadBackups();
                  } catch (err) {
                    showToast(err.message, "error");
                  }
                },
              }),
              el("button", {
                type: "button",
                className: "btn btn-sm btn-danger",
                text: t(lang, "backup.restoreBtn"),
                onClick: async () => {
                  try {
                    await apiRequest("/api/backup/restore", { method: "POST", body: { backup_id: b.id } });
                    showToast(t(lang, "backup.restoredOk"), "success");
                    await loadBackups();
                  } catch (err) {
                    showToast(err.message, "error");
                  }
                },
              }),
            ]),
          ])
        );
      }
    } catch (err) {
      clear(backupHost);
      backupHost.appendChild(el("div", { className: "alert-error", text: err.message }));
    }
  }
  loadBackups();

  const securityCard = el("section", { id: "account-security", className: "card stack-md" }, [
    el("h2", { className: "card-title", text: t(lang, "settings.sections.security") }),
    el("h3", { style: "margin:0; font-size:0.95rem;", text: t(lang, "settings.security.changePasswordTitle") }),
    pwForm,
    el("h3", { style: "margin:0.5rem 0 0; font-size:0.95rem;", text: t(lang, "settings.security.recoverySectionTitle") }),
    recoveryHost,
    el("h3", { style: "margin:0.5rem 0 0; font-size:0.95rem;", text: t(lang, "settings.security.sessionsTitle") }),
    sessionsHost,
  ]);

  if (state.scrollToAccount) {
    state.scrollToAccount = false;
    setTimeout(() => securityCard.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
  }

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
      el("h2", { className: "card-title", text: t(lang, "notifications.companionTitle") }),
      companionHost,
    ]),
    el("section", { className: "card stack-md" }, [
      el("div", { className: "card-header" }, [
        el("h2", { className: "card-title", text: t(lang, "ai.configTitle") }),
        el("button", {
          type: "button",
          className: "btn btn-sm",
          text: t(lang, "ai.openFullPage"),
          onClick: () => actions.navigate("ai"),
        }),
      ]),
      el("p", { className: "muted", style: "margin:0;", text: t(lang, "ai.settingsSummaryHint") }),
      aiHost,
    ]),
    el("section", { className: "card stack-md" }, [
      el("h2", { className: "card-title", text: t(lang, "backup.title") }),
      backupHost,
    ]),
    securityCard,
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
