import { apiRequest } from "../api.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";
import { formatUtcForUi } from "../utils/jalali.js";

const localInboxState = {
  items: [],
  categories: [],
  statusTab: "unprocessed",
};

export function renderInboxPage(state) {
  const lang = state.ui.language;
  const host = el("div", { className: "stack-md" });
  const listHost = el("div", { className: "stack-sm" });

  async function refresh() {
    try {
      const [items, cats] = await Promise.all([
        apiRequest(`/api/inbox?status=${localInboxState.statusTab}`),
        apiRequest("/api/categories"),
      ]);
      localInboxState.items = items;
      localInboxState.categories = cats;
      paintList();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function paintList() {
    clear(listHost);
    const tabs = el(
      "div",
      { className: "row-wrap" },
      ["unprocessed", "converted", "archived"].map((st) =>
        el("button", {
          type: "button",
          className: localInboxState.statusTab === st ? "btn btn-sm btn-primary" : "btn btn-sm",
          text: t(lang, `inbox.tabs.${st}`),
          onClick: () => {
            localInboxState.statusTab = st;
            refresh();
          },
        })
      )
    );
    listHost.appendChild(tabs);

    if (localInboxState.items.length === 0) {
      listHost.appendChild(el("div", { className: "card muted", text: t(lang, "inbox.labels.noItems") }));
      return;
    }

    for (const item of localInboxState.items) {
      const targetSel = selectFromList(
        [
          ["task", t(lang, "inbox.types.task")],
          ["note", t(lang, "inbox.types.note")],
          ["goal", t(lang, "inbox.types.goal")],
        ],
        item.item_type === "goal" ? "goal" : item.item_type === "task" ? "task" : "note"
      );
      const catSel = selectFromList(
        [["", "—"], ...localInboxState.categories.map((c) => [c.id, c.name])],
        ""
      );

      listHost.appendChild(
        el("section", { className: "card stack-sm" }, [
          el("div", { className: "card-header", style: "margin-bottom:0; flex-wrap:wrap;" }, [
            el("div", {}, [
              el("strong", { text: item.title }),
              el("div", { className: "muted", text: formatUtcForUi(item.created_at, state.ui) }),
            ]),
            el("span", { className: "pill", text: t(lang, `inbox.types.${item.item_type}`) }),
          ]),
          item.content ? el("div", { className: "muted", text: item.content }) : null,
          item.status === "unprocessed"
            ? el("div", { className: "row-wrap" }, [
                el("span", { className: "muted", text: t(lang, "inbox.labels.convertTo") }),
                targetSel,
                catSel,
                el("button", {
                  type: "button",
                  className: "btn btn-sm btn-primary",
                  text: t(lang, "inbox.labels.convertBtn"),
                  onClick: async () => {
                    try {
                      await apiRequest(`/api/inbox/${item.id}/convert`, {
                        method: "POST",
                        body: {
                          target_type: targetSel.value,
                          category_id: catSel.value || null,
                        },
                      });
                      await refresh();
                    } catch (err) {
                      showToast(err.message, "error");
                    }
                  },
                }),
                el("button", {
                  type: "button",
                  className: "btn btn-sm",
                  text: t(lang, "inbox.labels.archiveBtn"),
                  onClick: async () => {
                    await apiRequest(`/api/inbox/${item.id}`, {
                      method: "PATCH",
                      body: { status: "archived" },
                    });
                    await refresh();
                  },
                }),
              ])
            : null,
        ].filter(Boolean))
      );
    }
  }

  const titleIn = el("input", {
    className: "input",
    type: "text",
    required: true,
    placeholder: t(lang, "inbox.quickPlaceholder"),
  });
  const typeSel = selectFromList(
    ["task", "note", "idea", "event", "goal"].map((tp) => [tp, t(lang, `inbox.types.${tp}`)]),
    "note"
  );

  host.appendChild(el("h1", { style: "margin:0; font-size:1.3rem;", text: t(lang, "inbox.title") }));
  host.appendChild(
    el("section", { className: "card" }, [
      el(
        "form",
        {
          className: "row-wrap",
          onSubmit: async (ev) => {
            ev.preventDefault();
            try {
              await apiRequest("/api/inbox", {
                method: "POST",
                body: { title: titleIn.value, item_type: typeSel.value },
              });
              titleIn.value = "";
              localInboxState.statusTab = "unprocessed";
              await refresh();
            } catch (err) {
              showToast(err.message, "error");
            }
          },
        },
        [
          el("div", { style: "flex:1; min-width:240px;" }, titleIn),
          el("div", { style: "width:140px;" }, typeSel),
          el("button", { type: "submit", className: "btn btn-primary", text: t(lang, "inbox.captureBtn") }),
        ]
      ),
    ])
  );
  host.appendChild(listHost);

  refresh();
  return host;
}

function selectFromList(options, currentValue) {
  const node = el("select", { className: "select" });
  for (const [val, label] of options) {
    const opt = el("option", { value: val, text: label });
    if (val === currentValue) opt.selected = true;
    node.appendChild(opt);
  }
  return node;
}
