import { state } from "./utils/store.js";

let onAuthInvalidated = null;

export function setAuthInvalidHandler(handler) {
  onAuthInvalidated = handler;
}

export class ApiError extends Error {
  constructor(message, code, status, details = {}) {
    super(message);
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

export async function apiRequest(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  headers.set("Accept", "application/json");

  if (options.body !== undefined && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  if (["POST", "PUT", "PATCH", "DELETE"].includes(method) && state.auth.csrf_token) {
    headers.set("X-CSRF-Token", state.auth.csrf_token);
  }

  const response = await fetch(path, {
    method,
    headers,
    credentials: "same-origin",
    body:
      options.body !== undefined && !(options.body instanceof FormData)
        ? JSON.stringify(options.body)
        : options.body,
  });

  const isJson = (response.headers.get("content-type") || "").includes("application/json");
  const data = isJson ? await response.json() : null;

  if (!response.ok) {
    const errObj = data && data.error ? data.error : {};
    const code = errObj.code || "http_error";
    const msg = errObj.message || response.statusText || "Request failed";
    if (response.status === 401 && onAuthInvalidated && !path.startsWith("/api/auth/login") && !path.startsWith("/api/auth/setup") && !path.startsWith("/api/auth/unlock")) {
      onAuthInvalidated(code);
    }
    throw new ApiError(msg, code, response.status, errObj.details || {});
  }

  return data;
}
