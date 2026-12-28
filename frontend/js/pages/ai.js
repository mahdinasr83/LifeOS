import { apiRequest } from "../api.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";
import { formatUtcForUi } from "../utils/jalali.js";

const aiState = {
  tab: "chat", // chat | nl | profile | config | history
  config: null,
  profile: null,
  categories: [],
  tasks: [],
  suggestions: [],
  history: null,
  messages: [], // [{role: 'user'|'assistant', text, offline}]
  previewData: null,
  loading: false,
};

export function renderAiPage(state) {
  const lang = state.ui.language;
  const host = el("div", { className: "stack-md" });

  async function refreshAll() {
    aiState.loading = true;
    try {
      const [cfg, prof, cats, tasks, sugs, hist] = await Promise.all([
        apiRequest("/api/ai/config"),
        apiRequest("/api/ai/profile"),
        apiRequest("/api/categories"),
        apiRequest("/api/tasks?archived=false"),
        apiRequest("/api/ai/suggestions?limit=30"),
        apiRequest("/api/ai/history?limit=30"),
      ]);
      aiState.config = cfg;
      aiState.profile = prof;
      aiState.categories = cats;
      aiState.tasks = tasks;
      aiState.suggestions = sugs;
      aiState.history = hist;
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      aiState.loading = false;
      draw();
    }
  }

  function renderSuggestionsBlock() {
    const pending = (aiState.suggestions || []).filter((s) => s.status === "pending");
    const resolved = (aiState.suggestions || []).filter((s) => s.status !== "pending").slice(0, 6);

    return el("section", { className: "card stack-sm" }, [
      el("h3", { className: "card-title", text: t(lang, "ai.suggestionsTitle") }),
      pending.length === 0
        ? el("div", { className: "muted", text: t(lang, "ai.suggestionsEmpty") })
        : el(
            "div",
            { className: "stack-sm" },
            pending.map((sug) =>
              el("div", { className: "session-row", style: "flex-direction:column; align-items:stretch; gap:0.45rem;" }, [
                el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
                  el("strong", { text: sug.title }),
                  el("span", { className: "pill pill-accent", text: sug.suggestion_type }),
                ]),
                sug.rationale ? el("div", { className: "muted", style: "font-size:0.85rem;", text: sug.rationale }) : null,
                el("pre", { className: "code-preview", text: JSON.stringify(sug.payload, null, 2) }),
                el("div", { className: "row-wrap", style: "justify-content:flex-end;" }, [
                  el("button", {
                    type: "button",
                    className: "btn btn-sm btn-primary",
                    text: t(lang, "ai.approveBtn"),
                    onClick: async () => {
                      try {
                        await apiRequest(`/api/ai/suggestions/${sug.id}/approve`, { method: "POST" });
                        showToast(t(lang, "ai.appliedMsg"), "success");
                        await refreshAll();
                      } catch (err) {
                        showToast(err.message, "error");
                      }
                    },
                  }),
                  el("button", {
                    type: "button",
                    className: "btn btn-sm",
                    text: t(lang, "ai.rejectBtn"),
                    onClick: async () => {
                      try {
                        await apiRequest(`/api/ai/suggestions/${sug.id}/reject`, { method: "POST" });
                        showToast(t(lang, "ai.rejectedMsg"), "info");
                        await refreshAll();
                      } catch (err) {
                        showToast(err.message, "error");
                      }
                    },
                  }),
                ]),
              ])
            )
          ),
      resolved.length > 0
        ? el("div", { className: "stack-sm", style: "margin-top:0.5rem;" }, [
            ...resolved.map((r) =>
              el("div", { className: "session-row" }, [
                el("span", { className: "muted", text: r.title }),
                el("span", { className: "pill", text: r.status }),
              ])
            ),
          ])
        : null,
    ]);
  }

  function renderChatTab() {
    const workflowTypes = [
      "daily_plan",
      "weekly_plan",
      "reschedule_missed",
      "detect_unrealistic",
      "goals_analysis",
      "projects_analysis",
      "habits_analysis",
      "report",
      "inbox_triage",
    ];
    const msgInput = el("textarea", {
      className: "textarea",
      rows: "2",
      placeholder: t(lang, "ai.chatPlaceholder"),
    });

    async function runChat(actionType, messageText) {
      try {
        aiState.messages.push({ role: "user", text: messageText || t(lang, `ai.actions.${actionType}`) });
        const res = await apiRequest("/api/ai/chat", {
          method: "POST",
          body: {
            action_type: actionType,
            message: messageText || "",
            preview_confirmed: true,
          },
        });
        aiState.messages.push({
          role: "assistant",
          text: res.reply,
          offline: res.offline_fallback,
        });
        await refreshAll();
      } catch (err) {
        showToast(err.message, "error");
      }
    }

    async function runPreview(actionType) {
      try {
        aiState.previewData = await apiRequest("/api/ai/preview", {
          method: "POST",
          body: { action_type: actionType, user_message: msgInput.value.trim() },
        });
        draw();
      } catch (err) {
        showToast(err.message, "error");
      }
    }

    return el("div", { className: "stack-md" }, [
      el("section", { className: "card stack-sm" }, [
        el("div", { className: "row-wrap" }, workflowTypes.map((act) =>
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, `ai.actions.${act}`),
            onClick: () => runChat(act, ""),
          })
        )),
        el("div", { className: "stack-sm" }, [
          ...aiState.messages.slice(-8).map((m) =>
            el("div", {
              className: m.role === "user" ? "notif-item" : "notif-item unread",
            }, [
              el("strong", { text: m.role === "user" ? "You" : m.offline ? "LifeOS (Local)" : "LifeOS AI" }),
              el("div", { style: "white-space:pre-wrap; margin-top:0.25rem;", text: m.text }),
            ])
          ),
        ]),
        msgInput,
        el("div", { className: "row-wrap" }, [
          el("button", {
            type: "button",
            className: "btn btn-primary",
            text: t(lang, "ai.sendBtn"),
            onClick: () => runChat("chat", msgInput.value.trim()),
          }),
          el("button", {
            type: "button",
            className: "btn",
            text: t(lang, "ai.previewBtn"),
            onClick: () => runPreview("chat"),
          }),
        ]),
        aiState.previewData
          ? el("div", { className: "stack-sm", style: "margin-top:0.5rem;" }, [
              el("strong", { text: `${t(lang, "ai.previewTitle")} (~${aiState.previewData.estimated_input_tokens} tokens)` }),
              el("pre", { className: "code-preview", text: JSON.stringify(aiState.previewData.payload, null, 2) }),
            ])
          : null,
      ]),
      renderSuggestionsBlock(),
    ]);
  }

  function renderNlTab() {
    const nlInput = el("textarea", {
      className: "textarea",
      rows: "3",
      placeholder: t(lang, "ai.nlPlaceholder"),
    });
    const hintSel = el("select", { className: "select" }, [
      ["auto", "Auto"],
      ["task", "Task"],
      ["event", "Event"],
      ["note", "Note"],
    ].map(([v, lbl]) => el("option", { value: v, text: lbl })));

    const openTasks = (aiState.tasks || []).filter((tk) => tk.status !== "completed");
    const taskSel = el("select", { className: "select" }, openTasks.map((tk) =>
      el("option", { value: tk.id, text: tk.title })
    ));

    return el("div", { className: "stack-md" }, [
      el("section", { className: "card stack-sm" }, [
        el("h3", { className: "card-title", text: t(lang, "ai.tabs.nl") }),
        nlInput,
        el("div", { className: "row-wrap" }, [
          hintSel,
          el("button", {
            type: "button",
            className: "btn btn-primary",
            text: t(lang, "ai.nlParseBtn"),
            onClick: async () => {
              if (!nlInput.value.trim()) return;
              try {
                await apiRequest("/api/ai/parse-nl", {
                  method: "POST",
                  body: { text: nlInput.value.trim(), target_hint: hintSel.value },
                });
                nlInput.value = "";
                await refreshAll();
              } catch (err) {
                showToast(err.message, "error");
              }
            },
          }),
        ]),
      ]),
      el("section", { className: "card stack-sm" }, [
        el("h3", { className: "card-title", text: t(lang, "ai.breakdownTitle") }),
        openTasks.length === 0
          ? el("div", { className: "muted", text: t(lang, "dashboard.emptyItem") })
          : el("div", { className: "row-wrap" }, [
              taskSel,
              el("button", {
                type: "button",
                className: "btn btn-sm btn-primary",
                text: t(lang, "ai.breakdownBtn"),
                onClick: async () => {
                  try {
                    await apiRequest("/api/ai/chat", {
                      method: "POST",
                      body: { action_type: "task_breakdown", task_id: taskSel.value },
                    });
                    await refreshAll();
                  } catch (err) {
                    showToast(err.message, "error");
                  }
                },
              }),
            ]),
      ]),
      renderSuggestionsBlock(),
    ]);
  }

  function renderProfileTab() {
    const prof = aiState.profile;
    const cfg = aiState.config;
    if (!prof || !cfg) return el("div");

    const goalsIn = el("textarea", { className: "textarea", rows: "2", value: prof.long_term_goals_summary || "" });
    const constraintsIn = el("textarea", { className: "textarea", rows: "2", value: prof.time_constraints_summary || "" });

    const catChecks = {};
    const allowedSet = new Set(prof.allowed_categories || []);
    const catList = el("div", { className: "row-wrap" }, (aiState.categories || []).map((c) => {
      const chk = el("input", { type: "checkbox", checked: allowedSet.has(c.id) });
      catChecks[c.id] = chk;
      return el("label", { className: "row-wrap", style: "cursor:pointer;" }, [
        chk,
        el("span", { text: lang === "fa" ? c.name : c.name_en || c.name }),
      ]);
    }));

    const scopeChecks = {};
    const scopeList = el("div", { className: "row-wrap" }, Object.entries(cfg.data_scopes || {}).map(([k, v]) => {
      const chk = el("input", { type: "checkbox", checked: Boolean(v) });
      scopeChecks[k] = chk;
      return el("label", { className: "row-wrap", style: "cursor:pointer;" }, [
        chk,
        el("span", { text: k.replace("include_", "") }),
      ]);
    }));

    return el("section", { className: "card stack-md" }, [
      el("h3", { className: "card-title", text: t(lang, "ai.profileTitle") }),
      el("div", { className: "field" }, [el("label", { text: t(lang, "ai.longTermGoals") }), goalsIn]),
      el("div", { className: "field" }, [el("label", { text: t(lang, "ai.timeConstraints") }), constraintsIn]),
      el("div", { className: "stack-sm" }, [el("strong", { text: t(lang, "ai.allowedCategories") }), catList]),
      el("div", { className: "stack-sm" }, [el("strong", { text: t(lang, "ai.dataScopes") }), scopeList]),
      el("div", {}, [
        el("button", {
          type: "button",
          className: "btn btn-primary",
          text: t(lang, "ai.saveProfileBtn"),
          onClick: async () => {
            try {
              const allowedCats = Object.entries(catChecks).filter(([, ch]) => ch.checked).map(([id]) => id);
              const scopesObj = {};
              for (const [k, ch] of Object.entries(scopeChecks)) {
                scopesObj[k] = ch.checked;
              }
              await Promise.all([
                apiRequest("/api/ai/profile", {
                  method: "PUT",
                  body: {
                    long_term_goals_summary: goalsIn.value,
                    time_constraints_summary: constraintsIn.value,
                    allowed_categories: allowedCats,
                  },
                }),
                apiRequest("/api/ai/config", { method: "PUT", body: { data_scopes: scopesObj } }),
              ]);
              await refreshAll();
            } catch (err) {
              showToast(err.message, "error");
            }
          },
        }),
      ]),
    ]);
  }

  function renderConfigTab() {
    const cfg = aiState.config;
    if (!cfg) return el("div");

    const enabledChk = el("input", { type: "checkbox", checked: Boolean(cfg.enabled) });
    const providerSel = el("select", { className: "select" }, [
      ["none", "None (Local / Offline)"],
      ["openai", "OpenAI"],
      ["anthropic", "Anthropic Claude"],
      ["gemini", "Google Gemini"],
      ["ollama", "Ollama (Local)"],
      ["custom", "Custom OpenAI-Compatible"],
    ].map(([v, lbl]) => {
      const opt = el("option", { value: v, text: lbl });
      if (v === cfg.provider) opt.selected = true;
      return opt;
    }));
    const modelIn = el("input", { className: "input", type: "text", value: cfg.model || "" });
    const baseUrlIn = el("input", { className: "input", type: "text", value: cfg.base_url || "" });
    const providerDefaults = {
      none: ["", ""],
      openai: ["gpt-4o-mini", "https://api.openai.com/v1"],
      anthropic: ["claude-3-5-haiku-latest", "https://api.anthropic.com/v1"],
      gemini: ["gemini-flash-lite-latest", "https://generativelanguage.googleapis.com/v1beta"],
      ollama: ["llama3.1", "http://127.0.0.1:11434"],
      custom: [cfg.model || "", cfg.base_url || ""],
    };
    providerSel.addEventListener("change", () => {
      const def = providerDefaults[providerSel.value];
      if (def) {
        modelIn.value = def[0];
        baseUrlIn.value = def[1];
      }
    });
    const dailyIn = el("input", { className: "input", type: "number", value: String(cfg.daily_request_limit || 50) });
    const budgetIn = el("input", { className: "input", type: "number", step: "0.5", value: String(cfg.monthly_budget_usd ?? 10) });
    const keyIn = el("input", { className: "input", type: "password", placeholder: cfg.api_key_masked || t(lang, "ai.apiKeyPlaceholder") });

    return el("section", { className: "card stack-md" }, [
      el("h3", { className: "card-title", text: t(lang, "ai.configTitle") }),
      el("label", { className: "row-wrap", style: "cursor:pointer;" }, [enabledChk, el("span", { text: t(lang, "ai.enabledLabel") })]),
      el("div", { className: "form-grid" }, [
        el("div", { className: "field" }, [el("label", { text: t(lang, "ai.providerLabel") }), providerSel]),
        el("div", { className: "field" }, [el("label", { text: t(lang, "ai.modelLabel") }), modelIn]),
        el("div", { className: "field" }, [el("label", { text: t(lang, "ai.baseUrlLabel") }), baseUrlIn]),
        el("div", { className: "field" }, [el("label", { text: t(lang, "ai.dailyLimitLabel") }), dailyIn]),
        el("div", { className: "field" }, [el("label", { text: t(lang, "ai.monthlyBudgetLabel") }), budgetIn]),
      ]),
      el("div", { className: "row-wrap" }, [
        el("button", {
          type: "button",
          className: "btn btn-primary",
          text: t(lang, "ai.saveConfigBtn"),
          onClick: async () => {
            try {
              await apiRequest("/api/ai/config", {
                method: "PUT",
                body: {
                  enabled: enabledChk.checked,
                  provider: providerSel.value,
                  model: modelIn.value.trim(),
                  base_url: baseUrlIn.value.trim(),
                  daily_request_limit: Number(dailyIn.value) || 50,
                  monthly_budget_usd: Number(budgetIn.value) || 0,
                },
              });
              showToast(t(lang, "settings.savedToast"), "success");
              await refreshAll();
            } catch (err) {
              showToast(err.message, "error");
            }
          },
        }),
        el("button", {
          type: "button",
          className: "btn",
          text: t(lang, "ai.testConnBtn"),
          onClick: async () => {
            try {
              const res = await apiRequest("/api/ai/test", { method: "POST" });
              if (res.ok) {
                showToast(`${t(lang, "ai.testConnOk")} (${res.reply})`, "success");
              } else {
                showToast(res.error_message || t(lang, "ai.testConnFail"), "error");
              }
              await refreshAll();
            } catch (err) {
              showToast(err.message, "error");
            }
          },
        }),
      ]),
      el("div", { className: "stack-sm", style: "border-top:1px solid var(--border-subtle); padding-top:0.85rem;" }, [
        el("label", { text: `${t(lang, "ai.apiKeyLabel")} ${cfg.has_api_key ? `(${cfg.api_key_masked})` : ""}` }),
        el("div", { className: "row-wrap" }, [
          el("div", { style: "flex:1; min-width:220px;" }, keyIn),
          el("button", {
            type: "button",
            className: "btn btn-sm btn-primary",
            text: t(lang, "ai.saveKeyBtn"),
            onClick: async () => {
              if (!keyIn.value.trim()) return;
              try {
                await apiRequest("/api/ai/api-key", { method: "PUT", body: { api_key: keyIn.value.trim() } });
                keyIn.value = "";
                showToast(t(lang, "ai.keySaved"), "success");
                await refreshAll();
              } catch (err) {
                showToast(err.message, "error");
              }
            },
          }),
          cfg.has_api_key
            ? el("button", {
                type: "button",
                className: "btn btn-sm btn-danger",
                text: t(lang, "ai.clearKeyBtn"),
                onClick: async () => {
                  try {
                    await apiRequest("/api/ai/api-key", { method: "DELETE" });
                    showToast(t(lang, "ai.keyCleared"), "info");
                    await refreshAll();
                  } catch (err) {
                    showToast(err.message, "error");
                  }
                },
              })
            : null,
        ]),
      ]),
    ]);
  }

  function renderHistoryTab() {
    const items = aiState.history?.items || [];
    return el("section", { className: "card stack-sm" }, [
      el("h3", { className: "card-title", text: t(lang, "ai.tabs.history") }),
      items.length === 0
        ? el("div", { className: "muted", text: t(lang, "ai.historyEmpty") })
        : el("div", { className: "stack-sm" }, items.map((h) =>
            el("div", { className: "session-row", style: "flex-direction:column; align-items:stretch; gap:0.3rem;" }, [
              el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
                el("strong", { text: `${h.action_type} (${h.provider}/${h.model})` }),
                el("span", { className: "pill", text: `${h.status} • ${h.input_tokens}+${h.output_tokens} tok • $${h.estimated_cost_usd}` }),
              ]),
              el("div", { className: "muted", style: "font-size:0.82rem;", text: h.prompt_summary }),
              el("div", { style: "font-size:0.82rem;", text: h.response_summary || h.error_message }),
              el("span", { className: "muted", style: "font-size:0.75rem;", text: formatUtcForUi(h.created_at, state.ui) }),
            ])
          )),
    ]);
  }

  function draw() {
    clear(host);
    const cfg = aiState.config;
    const isOnline = Boolean(cfg && cfg.enabled && cfg.provider !== "none");

    host.appendChild(
      el("section", { className: "card" }, [
        el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
          el("div", { className: "row-wrap" }, [
            el("h2", { className: "card-title", text: t(lang, "ai.title") }),
            el("span", {
              className: isOnline ? "pill pill-accent" : "pill",
              text: isOnline ? `${t(lang, "ai.statusOnline")} (${cfg.provider})` : t(lang, "ai.statusOffline"),
            }),
          ]),
          cfg
            ? el("span", {
                className: "muted",
                text: `${t(lang, "ai.quotaLabel")} ${cfg.daily_requests_used}/${cfg.daily_request_limit} | $${cfg.monthly_cost_usd}/$${cfg.monthly_budget_usd}`,
              })
            : null,
        ]),
        el("div", { className: "row-wrap", style: "margin-top:0.75rem;" }, ["chat", "nl", "profile", "config", "history"].map((tabId) =>
          el("button", {
            type: "button",
            className: aiState.tab === tabId ? "btn btn-sm btn-primary" : "btn btn-sm",
            text: t(lang, `ai.tabs.${tabId}`),
            onClick: () => {
              aiState.tab = tabId;
              draw();
            },
          })
        )),
      ])
    );

    if (aiState.tab === "chat") host.appendChild(renderChatTab());
    else if (aiState.tab === "nl") host.appendChild(renderNlTab());
    else if (aiState.tab === "profile") host.appendChild(renderProfileTab());
    else if (aiState.tab === "config") host.appendChild(renderConfigTab());
    else host.appendChild(renderHistoryTab());
  }

  refreshAll();
  return host;
}
