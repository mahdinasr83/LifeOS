/**
 * XSS-safe DOM creation helpers (never injects raw HTML strings from data).
 */
export function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, val] of Object.entries(attrs)) {
    if (val === undefined || val === null) continue;
    if (key === "className") {
      node.className = val;
    } else if (key === "text") {
      node.textContent = String(val);
    } else if (key.startsWith("on") && typeof val === "function") {
      node.addEventListener(key.slice(2).toLowerCase(), val);
    } else if (key === "checked" || key === "disabled" || key === "required") {
      node[key] = Boolean(val);
    } else if (key === "value") {
      node.value = String(val);
    } else {
      node.setAttribute(key, String(val));
    }
  }
  const list = Array.isArray(children) ? children : [children];
  for (const child of list) {
    if (child === null || child === undefined) continue;
    if (typeof child === "string" || typeof child === "number") {
      node.appendChild(document.createTextNode(String(child)));
    } else {
      node.appendChild(child);
    }
  }
  return node;
}

export function clear(node) {
  while (node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

export function svgIcon(paths, size = 18) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  for (const d of paths) {
    const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
    p.setAttribute("d", d);
    svg.appendChild(p);
  }
  return svg;
}

const outsideDismissRegistry = new Map();

/**
 * Close floating popups cleanly when clicking outside `targetEl` or pressing Escape.
 * Replaces prior listeners keyed by `key` so re-renders never stack handlers.
 */
export function bindOutsideDismiss(key, targetEl, isOpenFn, onClose) {
  const prev = outsideDismissRegistry.get(key);
  if (prev) {
    document.removeEventListener("pointerdown", prev.onPointerDown, true);
    document.removeEventListener("keydown", prev.onKeyDown);
  }

  const onPointerDown = (ev) => {
    if (!isOpenFn() || !targetEl.isConnected) return;
    const path = typeof ev.composedPath === "function" ? ev.composedPath() : [];
    if (!path.includes(targetEl) && !targetEl.contains(ev.target)) {
      onClose();
    }
  };
  const onKeyDown = (ev) => {
    if (ev.key === "Escape" && isOpenFn() && targetEl.isConnected) {
      onClose();
    }
  };

  document.addEventListener("pointerdown", onPointerDown, true);
  document.addEventListener("keydown", onKeyDown);
  outsideDismissRegistry.set(key, { onPointerDown, onKeyDown });
}
