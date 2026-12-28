import { el } from "../utils/dom.js";

let container = null;

function ensureContainer() {
  if (!container) {
    container = el("div", { className: "toast-container" });
    document.body.appendChild(container);
  }
  return container;
}

export function showToast(message, variant = "info", durationMs = 3200) {
  const host = ensureContainer();
  const cls = variant === "error" ? "toast toast-error" : variant === "success" ? "toast toast-success" : "toast";
  const node = el("div", { className: cls, text: message });
  host.appendChild(node);
  setTimeout(() => {
    if (node.parentNode) {
      node.parentNode.removeChild(node);
    }
  }, durationMs);
}
