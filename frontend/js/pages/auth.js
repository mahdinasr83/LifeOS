import { apiRequest } from "../api.js";
import { t } from "../i18n/index.js";
import { el } from "../utils/dom.js";

export function renderAuthPage(state, actions) {
  const lang = state.ui.language;
  const mode = !state.auth.is_configured
    ? "setup"
    : state.auth.authenticated && state.auth.is_locked
      ? "unlock"
      : "login";

  const errorBox = el("div", { className: "alert-error", style: "display:none;" });

  const usernameInput = el("input", {
    className: "input",
    type: "text",
    name: "username",
    required: true,
    autocomplete: "username",
    value: state.auth.username || "",
  });

  const displayNameInput = el("input", {
    className: "input",
    type: "text",
    name: "display_name",
    autocomplete: "name",
  });

  const passwordInput = el("input", {
    className: "input",
    type: "password",
    name: "password",
    required: true,
    autocomplete: mode === "setup" ? "new-password" : "current-password",
  });

  const submitBtn = el("button", {
    type: "submit",
    className: "btn btn-primary",
    text:
      mode === "setup"
        ? t(lang, "auth.createAccountBtn")
        : mode === "unlock"
          ? t(lang, "auth.unlockBtn")
          : t(lang, "auth.loginBtn"),
  });

  const formFields = [];
  if (mode !== "unlock") {
    formFields.push(
      el("div", { className: "field" }, [
        el("label", { text: t(lang, "auth.username") }),
        usernameInput,
      ])
    );
  }
  if (mode === "setup") {
    formFields.push(
      el("div", { className: "field" }, [
        el("label", { text: t(lang, "auth.displayName") }),
        displayNameInput,
      ])
    );
  }
  formFields.push(
    el("div", { className: "field" }, [
      el("label", { text: t(lang, "auth.password") }),
      passwordInput,
    ])
  );
  formFields.push(errorBox);
  formFields.push(submitBtn);

  const form = el(
    "form",
    {
      className: "stack-md",
      onSubmit: async (ev) => {
        ev.preventDefault();
        errorBox.style.display = "none";
        submitBtn.disabled = true;
        try {
          if (mode === "setup") {
            await apiRequest("/api/auth/setup", {
              method: "POST",
              body: {
                username: usernameInput.value,
                display_name: displayNameInput.value,
                password: passwordInput.value,
              },
            });
          } else if (mode === "unlock") {
            await apiRequest("/api/auth/unlock", {
              method: "POST",
              body: { password: passwordInput.value },
            });
          } else {
            await apiRequest("/api/auth/login", {
              method: "POST",
              body: {
                username: usernameInput.value,
                password: passwordInput.value,
              },
            });
          }
          await actions.refreshAfterAuth();
        } catch (err) {
          errorBox.textContent = err.message;
          errorBox.style.display = "block";
        } finally {
          submitBtn.disabled = false;
        }
      },
    },
    formFields
  );

  const headerActions = el("div", { className: "row-wrap", style: "justify-content:flex-end; margin-bottom:0.75rem;" }, [
    el("button", {
      type: "button",
      className: "btn btn-sm",
      text: state.ui.theme === "dark" ? t(lang, "topbar.themeLight") : t(lang, "topbar.themeDark"),
      onClick: () => actions.toggleLocalTheme(),
    }),
    el("button", {
      type: "button",
      className: "btn btn-sm",
      text: t(lang, "topbar.switchLang"),
      onClick: () => actions.toggleLocalLanguage(),
    }),
  ]);

  const title =
    mode === "setup"
      ? t(lang, "auth.setupTitle")
      : mode === "unlock"
        ? t(lang, "auth.lockTitle")
        : t(lang, "auth.loginTitle");
  const subtitle =
    mode === "setup"
      ? t(lang, "auth.setupSubtitle")
      : mode === "unlock"
        ? t(lang, "auth.lockSubtitle")
        : t(lang, "auth.loginSubtitle");

  const cardChildren = [
    headerActions,
    el("div", { className: "row-wrap", style: "margin-bottom:0.5rem;" }, [
      el("img", { src: "/assets/icons/lifeos.svg", alt: "LifeOS", style: "width:36px; height:36px;" }),
      el("h1", { style: "margin:0; font-size:1.25rem;", text: title }),
    ]),
    el("p", { className: "muted", style: "margin-top:0; margin-bottom:1.15rem;", text: subtitle }),
    form,
  ];

  if (mode === "unlock") {
    cardChildren.push(
      el("div", { style: "margin-top:0.9rem; text-align:center;" }, [
        el("button", {
          type: "button",
          className: "btn btn-sm btn-danger",
          text: t(lang, "auth.logoutInstead"),
          onClick: () => actions.logout(),
        }),
      ])
    );
  }

  return el("main", { className: "auth-backdrop" }, el("section", { className: "auth-card" }, cardChildren));
}
