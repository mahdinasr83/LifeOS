import { apiRequest } from "../api.js";
import { t } from "../i18n/index.js";
import { bindOutsideDismiss, clear, el, svgIcon } from "../utils/dom.js";
import { formatUtcForUi } from "../utils/jalali.js";
import { showToast } from "./toast.js";

const notifState = {
  open: false,
  items: [],
  unreadCount: 0,
};

export async function refreshNotifications() {
  try {
    await apiRequest("/api/notifications/evaluate", { method: "POST" });
    const list = await apiRequest("/api/notifications?limit=30");
    notifState.items = list;
    notifState.unreadCount = list.filter((n) => n.status === "pending" || n.status === "delivered").length;
    return notifState;
  } catch {
    return notifState;
  }
}

export function renderNotificationBell(state) {
  const lang = state.ui.language;
  const wrap = el("div", { style: "position:relative;" });
  const badge = el("span", {
    className: "notif-badge",
    style: notifState.unreadCount > 0 ? "" : "display:none;",
    text: String(notifState.unreadCount),
  });
  const dropdown = el("div", {
    className: "notif-dropdown card stack-sm",
    style: notifState.open ? "" : "display:none;",
  });

  function paintDropdown() {
    clear(dropdown);
    badge.textContent = String(notifState.unreadCount);
    badge.style.display = notifState.unreadCount > 0 ? "inline-flex" : "none";

    dropdown.appendChild(
      el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
        el("strong", { text: t(lang, "notifications.title") }),
        el("div", { className: "row-wrap" }, [
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "notifications.refresh"),
            onClick: async () => {
              await refreshNotifications();
              paintDropdown();
            },
          }),
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "notifications.markAllRead"),
            onClick: async () => {
              await apiRequest("/api/notifications/read-all", { method: "POST" });
              await refreshNotifications();
              paintDropdown();
            },
          }),
        ]),
      ])
    );

    const visibleItems = notifState.items.filter((i) => i.status !== "dismissed");
    if (visibleItems.length === 0) {
      dropdown.appendChild(el("div", { className: "muted", text: t(lang, "notifications.empty") }));
      return;
    }

    for (const item of visibleItems.slice(0, 12)) {
      const isUnread = item.status === "pending" || item.status === "delivered";
      dropdown.appendChild(
        el("div", { className: isUnread ? "notif-item unread" : "notif-item" }, [
          el("div", { className: "row-wrap", style: "justify-content:space-between;" }, [
            el("strong", { style: "font-size:0.86rem;", text: item.title }),
            el("span", { className: "pill", text: item.notification_type }),
          ]),
          item.body ? el("div", { className: "muted", style: "font-size:0.8rem;", text: item.body }) : null,
          el("div", { className: "row-wrap", style: "justify-content:space-between; margin-top:0.25rem;" }, [
            el("span", { className: "muted", style: "font-size:0.75rem;", text: formatUtcForUi(item.created_at, state.ui) }),
            el("div", { className: "row-wrap" }, [
              isUnread
                ? el("button", {
                    type: "button",
                    className: "btn btn-sm",
                    style: "padding:0.12rem 0.45rem; font-size:0.75rem;",
                    text: t(lang, "notifications.read"),
                    onClick: async () => {
                      await apiRequest(`/api/notifications/${item.id}/read`, { method: "POST" });
                      await refreshNotifications();
                      paintDropdown();
                    },
                  })
                : null,
              el("button", {
                type: "button",
                className: "btn btn-sm btn-danger",
                style: "padding:0.12rem 0.45rem; font-size:0.75rem;",
                text: "×",
                onClick: async () => {
                  await apiRequest(`/api/notifications/${item.id}/dismiss`, { method: "POST" });
                  await refreshNotifications();
                  paintDropdown();
                },
              }),
            ].filter(Boolean)),
          ]),
        ].filter(Boolean))
      );
    }
  }

  const bellBtn = el(
    "button",
    {
      type: "button",
      className: "btn btn-sm",
      onClick: async () => {
        notifState.open = !notifState.open;
        if (notifState.open) {
          try {
            await refreshNotifications();
          } catch (err) {
            showToast(err.message, "error");
          }
        }
        dropdown.style.display = notifState.open ? "flex" : "none";
        paintDropdown();
      },
    },
    [svgIcon(["M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9", "M13.73 21a2 2 0 0 1-3.46 0"], 17), badge]
  );

  paintDropdown();
  wrap.appendChild(bellBtn);
  wrap.appendChild(dropdown);
  bindOutsideDismiss(
    "notifications_bell",
    wrap,
    () => notifState.open,
    () => {
      notifState.open = false;
      dropdown.style.display = "none";
    }
  );
  return wrap;
}
