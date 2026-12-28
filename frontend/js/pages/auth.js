import { apiRequest } from "../api.js";
import { showToast } from "../components/toast.js";
import { t } from "../i18n/index.js";
import { clear, el } from "../utils/dom.js";

const localAuthUi = {
  recoveryMode: false,
  recoveryMethod: "key", // "key" | "question"
  recoveryInfo: null,
  pendingRecoveryKey: null,
};

export function renderAuthPage(state, actions) {
  const lang = state.ui.language;
  const baseMode = !state.auth.is_configured
    ? "setup"
    : state.auth.authenticated && state.auth.is_locked
      ? "unlock"
      : "login";

  const root = el("main", { className: "auth-backdrop" });
  const card = el("section", { className: "auth-card" });
  root.appendChild(card);

  function renderRecoverySavedScreen() {
    clear(card);
    const keyVal = localAuthUi.pendingRecoveryKey;
    card.appendChild(
      el("div", { className: "stack-md" }, [
        el("div", { className: "row-wrap" }, [
          el("img", { src: "/assets/icons/lifeos.svg", alt: "LifeOS", style: "width:36px; height:36px;" }),
          el("h1", { style: "margin:0; font-size:1.2rem;", text: t(lang, "auth.recoveryTitle") }),
        ]),
        el("div", { className: "muted", text: t(lang, "auth.recoverySavedBanner") }),
        el("div", { className: "recovery-key-badge", text: keyVal }),
        el("div", { className: "row-wrap", style: "justify-content:center;" }, [
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "auth.copyKeyBtn"),
            onClick: async () => {
              try {
                await navigator.clipboard.writeText(keyVal);
                showToast("✓", "success");
              } catch {
                // fallback silently
              }
            },
          }),
          el("button", {
            type: "button",
            className: "btn btn-sm",
            text: t(lang, "auth.downloadKeyBtn"),
            onClick: () => {
              const blob = new Blob([`LifeOS Emergency Recovery Key:\n${keyVal}\n`], { type: "text/plain;charset=utf-8" });
              const url = URL.createObjectURL(blob);
              const a = el("a", { href: url, download: "lifeos-recovery-key.txt" });
              document.body.appendChild(a);
              a.click();
              document.body.removeChild(a);
              URL.revokeObjectURL(url);
            },
          }),
        ]),
        el("button", {
          type: "button",
          className: "btn btn-primary",
          text: t(lang, "auth.continueAppBtn"),
          onClick: async () => {
            localAuthUi.pendingRecoveryKey = null;
            localAuthUi.recoveryMode = false;
            await actions.refreshAfterAuth();
          },
        }),
      ])
    );
  }

  function renderForgotPasswordScreen() {
    clear(card);
    const info = localAuthUi.recoveryInfo;
    const errorBox = el("div", { className: "alert-error", style: "display:none;" });
    const usernameIn = el("input", {
      className: "input",
      type: "text",
      required: true,
      value: state.auth.username || "",
    });
    const secretIn = el("input", {
      className: "input",
      type: localAuthUi.recoveryMethod === "key" ? "text" : "text",
      required: true,
      placeholder: localAuthUi.recoveryMethod === "key" ? "LIFEOS-XXXX-XXXX-XXXX" : "",
    });
    const newPassIn = el("input", {
      className: "input",
      type: "password",
      required: true,
      autocomplete: "new-password",
    });

    const methodBtns = el("div", { className: "row-wrap" }, [
      el("button", {
        type: "button",
        className: localAuthUi.recoveryMethod === "key" ? "btn btn-sm btn-primary" : "btn btn-sm",
        text: t(lang, "auth.recoverMethodKey"),
        onClick: () => {
          localAuthUi.recoveryMethod = "key";
          renderForgotPasswordScreen();
        },
      }),
      info?.has_security_question
        ? el("button", {
            type: "button",
            className: localAuthUi.recoveryMethod === "question" ? "btn btn-sm btn-primary" : "btn btn-sm",
            text: t(lang, "auth.recoverMethodQuestion"),
            onClick: () => {
              localAuthUi.recoveryMethod = "question";
              renderForgotPasswordScreen();
            },
          })
        : null,
    ].filter(Boolean));

    const submitBtn = el("button", {
      type: "submit",
      className: "btn btn-primary",
      text: t(lang, "auth.recoverResetBtn"),
    });

    const form = el(
      "form",
      {
        className: "stack-md",
        onSubmit: async (ev) => {
          ev.preventDefault();
          errorBox.style.display = "none";
          submitBtn.disabled = true;
          try {
            const body = {
              username: usernameIn.value,
              new_password: newPassIn.value,
            };
            if (localAuthUi.recoveryMethod === "key") {
              body.recovery_key = secretIn.value;
            } else {
              body.security_answer = secretIn.value;
            }
            const res = await apiRequest("/api/auth/recover", { method: "POST", body });
            if (res.recovery_key) {
              localAuthUi.pendingRecoveryKey = res.recovery_key;
              renderRecoverySavedScreen();
              return;
            }
            localAuthUi.recoveryMode = false;
            await actions.refreshAfterAuth();
          } catch (err) {
            errorBox.textContent = err.message;
            errorBox.style.display = "block";
          } finally {
            submitBtn.disabled = false;
          }
        },
      },
      [
        methodBtns,
        el("div", { className: "field" }, [el("label", { text: t(lang, "auth.username") }), usernameIn]),
        localAuthUi.recoveryMethod === "question" && info?.security_question
          ? el("div", { className: "pill pill-accent", text: info.security_question })
          : null,
        el("div", { className: "field" }, [
          el("label", {
            text:
              localAuthUi.recoveryMethod === "key"
                ? t(lang, "auth.recoveryKeyLabel")
                : t(lang, "auth.securityAnswerLabel"),
          }),
          secretIn,
        ]),
        el("div", { className: "field" }, [el("label", { text: t(lang, "auth.newPassword") }), newPassIn]),
        errorBox,
        submitBtn,
      ].filter(Boolean)
    );

    card.appendChild(
      el("div", { className: "stack-md" }, [
        el("h1", { style: "margin:0; font-size:1.2rem;", text: t(lang, "auth.recoveryTitle") }),
        el("p", { className: "muted", style: "margin:0;", text: t(lang, "auth.recoverySubtitle") }),
        form,
        el("button", {
          type: "button",
          className: "btn btn-sm",
          text: t(lang, "auth.backToLoginBtn"),
          onClick: () => {
            localAuthUi.recoveryMode = false;
            paintMain();
          },
        }),
      ])
    );
  }

  function paintMain() {
    clear(card);
    if (localAuthUi.pendingRecoveryKey) {
      renderRecoverySavedScreen();
      return;
    }
    if (localAuthUi.recoveryMode && baseMode !== "setup") {
      renderForgotPasswordScreen();
      return;
    }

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
      autocomplete: baseMode === "setup" ? "new-password" : "current-password",
    });
    const secQuestionIn = el("input", { className: "input", type: "text" });
    const secAnswerIn = el("input", { className: "input", type: "text" });

    const submitBtn = el("button", {
      type: "submit",
      className: "btn btn-primary",
      text:
        baseMode === "setup"
          ? t(lang, "auth.createAccountBtn")
          : baseMode === "unlock"
            ? t(lang, "auth.unlockBtn")
            : t(lang, "auth.loginBtn"),
    });

    const formFields = [];
    if (baseMode !== "unlock") {
      formFields.push(el("div", { className: "field" }, [el("label", { text: t(lang, "auth.username") }), usernameInput]));
    }
    if (baseMode === "setup") {
      formFields.push(el("div", { className: "field" }, [el("label", { text: t(lang, "auth.displayName") }), displayNameInput]));
    }
    formFields.push(el("div", { className: "field" }, [el("label", { text: t(lang, "auth.password") }), passwordInput]));
    if (baseMode === "setup") {
      formFields.push(el("div", { className: "field" }, [el("label", { text: t(lang, "auth.securityQuestionLabel") }), secQuestionIn]));
      formFields.push(el("div", { className: "field" }, [el("label", { text: t(lang, "auth.securityAnswerLabel") }), secAnswerIn]));
    }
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
            if (baseMode === "setup") {
              const res = await apiRequest("/api/auth/setup", {
                method: "POST",
                body: {
                  username: usernameInput.value,
                  display_name: displayNameInput.value,
                  password: passwordInput.value,
                  security_question: secQuestionIn.value,
                  security_answer: secAnswerIn.value,
                },
              });
              if (res.recovery_key) {
                localAuthUi.pendingRecoveryKey = res.recovery_key;
                renderRecoverySavedScreen();
                return;
              }
            } else if (baseMode === "unlock") {
              await apiRequest("/api/auth/unlock", {
                method: "POST",
                body: { password: passwordInput.value },
              });
            } else {
              await apiRequest("/api/auth/login", {
                method: "POST",
                body: { username: usernameInput.value, password: passwordInput.value },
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
      baseMode === "setup"
        ? t(lang, "auth.setupTitle")
        : baseMode === "unlock"
          ? t(lang, "auth.lockTitle")
          : t(lang, "auth.loginTitle");
    const subtitle =
      baseMode === "setup"
        ? t(lang, "auth.setupSubtitle")
        : baseMode === "unlock"
          ? t(lang, "auth.lockSubtitle")
          : t(lang, "auth.loginSubtitle");

    card.appendChild(headerActions);
    card.appendChild(
      el("div", { className: "row-wrap", style: "margin-bottom:0.5rem;" }, [
        el("img", { src: "/assets/icons/lifeos.svg", alt: "LifeOS", style: "width:36px; height:36px;" }),
        el("h1", { style: "margin:0; font-size:1.25rem;", text: title }),
      ])
    );
    card.appendChild(el("p", { className: "muted", style: "margin-top:0; margin-bottom:1.15rem;", text: subtitle }));
    card.appendChild(form);

    if (baseMode !== "setup") {
      const extraRow = el("div", { className: "row-wrap", style: "margin-top:0.9rem; justify-content:space-between;" }, [
        el("button", {
          type: "button",
          className: "btn btn-sm",
          text: t(lang, "auth.forgotPasswordBtn"),
          onClick: async () => {
            try {
              localAuthUi.recoveryInfo = await apiRequest("/api/auth/recovery-info");
              localAuthUi.recoveryMethod = localAuthUi.recoveryInfo.has_recovery_key
                ? "key"
                : localAuthUi.recoveryInfo.has_security_question
                  ? "question"
                  : "key";
            } catch {
              localAuthUi.recoveryInfo = null;
            }
            localAuthUi.recoveryMode = true;
            renderForgotPasswordScreen();
          },
        }),
        baseMode === "unlock"
          ? el("button", {
              type: "button",
              className: "btn btn-sm btn-danger",
              text: t(lang, "auth.logoutInstead"),
              onClick: () => actions.logout(),
            })
          : null,
      ].filter(Boolean));
      card.appendChild(extraRow);
    }
  }

  paintMain();
  return root;
}
