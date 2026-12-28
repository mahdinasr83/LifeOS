const CACHE_NAME = "lifeos-shell-v1.1.0";
const SHELL_ASSETS = [
  "/",
  "/manifest.json",
  "/assets/icons/lifeos.svg",
  "/assets/fonts/Vazir-Regular.ttf",
  "/assets/fonts/Vazir-Bold.ttf",
  "/css/tokens.css",
  "/css/layout.css",
  "/css/components.css",
  "/js/app.js",
  "/js/api.js",
  "/js/i18n/fa.js",
  "/js/i18n/en.js",
  "/js/i18n/index.js",
  "/js/utils/dom.js",
  "/js/utils/jalali.js",
  "/js/utils/store.js",
  "/js/components/toast.js",
  "/js/components/sidebar.js",
  "/js/components/notifications.js",
  "/js/components/ai_drawer.js",
  "/js/components/deadline_picker.js",
  "/js/pages/auth.js",
  "/js/pages/dashboard.js",
  "/js/pages/calendar.js",
  "/js/pages/tasks.js",
  "/js/pages/goals.js",
  "/js/pages/projects.js",
  "/js/pages/habits.js",
  "/js/pages/notes.js",
  "/js/pages/inbox.js",
  "/js/pages/analytics.js",
  "/js/pages/ai.js",
  "/js/pages/settings.js",
  "/js/pages/placeholder.js"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (url.pathname.startsWith("/api/")) {
    return; // Never cache authenticated API calls
  }
  event.respondWith(
    fetch(event.request).catch(() => caches.match(event.request))
  );
});
