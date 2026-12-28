import { apiRequest } from "../api.js";
import { showToast } from "./toast.js";
import { t } from "../i18n/index.js";
import { bindOutsideDismiss, clear, el, svgIcon } from "../utils/dom.js";

const drawerState = {
  open: false,
  mode: "chat", // chat | nl
  replyText: "",
  pending: [],
};

export function renderAiFloatingDrawer(state, actions) {
  const lang = state.ui.language;
  const container = el("div");

  async function loadPending() {
    try {
      drawerState.pending = await apiRequest("/api/ai/suggestions?status=pending&limit=5");
    } catch {
      drawerState.pending = [];
    }
    paint();
  }

  function paint() {
    clear(container);

    container.appendChild(
      el("button", {
        type: "button",
        className: "btn btn-primary ai-fab",
        onClick: () => {
          drawerState.open = !drawerState.open;
          if (drawerState.open) {
            loadPending();
          } else {
            paint();
          }
        },
      }, [
        svgIcon(["M12 2l2.4 7.4H22l-6.2 4.5 2.4 7.4L12 16.8l-6.2 4.5 2.4-7.4L2 9.4h7.6z"], 16),
        el("span", { text: t(lang, "ai.fabLabel") }),
      ])
    );

    if (!drawerState.open) return;

    const input = el("textarea", {
      className: "textarea",
      rows: "2",
      placeholder: drawerState.mode === "nl" ? t(lang, "ai.nlPlaceholder") : t(lang, "ai.chatPlaceholder"),
    });

    const panel = el("section", { className: "card stack-sm ai-drawer" }, [
      el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
        el("strong", { text: t(lang, "ai.drawerTitle") }),
        el("div", { className: "row-wrap" }, [
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "ai.openFullPage"),
            onClick: () => {
              drawerState.open = false;
              actions.navigate("ai");
            },
          }),
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "ai.closeDrawer"),
            onClick: () => {
              drawerState.open = false;
              paint();
            },
          }),
        ]),
      ]),
      el("div", { className: "row-wrap" }, [
        el("button", {
          type: "button",
          className: drawerState.mode === "chat" ? "btn btn-sm btn-primary" : "btn btn-sm",
          text: t(lang, "ai.tabs.chat"),
          onClick: () => {
            drawerState.mode = "chat";
            paint();
          },
        }),
        el("button", {
          type: "button",
          className: drawerState.mode === "nl" ? "btn btn-sm btn-primary" : "btn btn-sm",
          text: t(lang, "ai.tabs.nl"),
          onClick: () => {
            drawerState.mode = "nl";
            paint();
          },
        }),
      ]),
      input,
      el("div", { className: "row-wrap" }, [
        el("button", {
          type: "button",
          className: "btn btn-sm btn-primary",
          text: drawerState.mode === "nl" ? t(lang, "ai.nlParseBtn") : t(lang, "ai.sendBtn"),
          onClick: async () => {
            const txt = input.value.trim();
            if (!txt) return;
            try {
              if (drawerState.mode === "nl") {
                const res = await apiRequest("/api/ai/parse-nl", {
                  method: "POST",
                  body: { text: txt, target_hint: "auto" },
                });
                drawerState.replyText = res.suggestion.title;
              } else {
                const res = await apiRequest("/api/ai/chat", {
                  method: "POST",
                  body: { action_type: "chat", message: txt },
                });
                drawerState.replyText = res.reply;
              }
              await loadPending();
            } catch (err) {
              showToast(err.message, "error");
            }
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-sm",
          text: t(lang, "ai.actions.daily_plan"),
          onClick: async () => {
            try {
              const res = await apiRequest("/api/ai/chat", {
                method: "POST",
                body: { action_type: "daily_plan", message: "" },
              });
              drawerState.replyText = res.reply;
              await loadPending();
            } catch (err) {
              showToast(err.message, "error");
            }
          },
        }),
      ]),
      drawerState.replyText
        ? el("div", { className: "notif-item unread", style: "white-space:pre-wrap; font-size:0.85rem;", text: drawerState.replyText })
        : null,
      ...(drawerState.pending || []).map((sug) =>
        el("div", { className: "notif-item" }, [
          el("div", { style: "font-weight:600; font-size:0.85rem;", text: sug.title }),
          el("div", { className: "row-wrap", style: "justify-content:flex-end; margin-top:0.35rem;" }, [
            el("button", {
              type: "button",
              className: "btn btn-sm btn-primary",
              text: t(lang, "ai.approveBtn"),
              onClick: async () => {
                try {
                  await apiRequest(`/api/ai/suggestions/${sug.id}/approve`, { method: "POST" });
                  showToast(t(lang, "ai.appliedMsg"), "success");
                  await loadPending();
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
                  await loadPending();
                } catch (err) {
                  showToast(err.message, "error");
                }
              },
            }),
          ]),
        ])
      ),
    ]);

    container.appendChild(panel);
  }

  paint();
  bindOutsideDismiss(
    "ai_floating_drawer",
    container,
    () => drawerState.open,
    () => {
      drawerState.open = false;
      paint();
    }
  );
  return container;
}
