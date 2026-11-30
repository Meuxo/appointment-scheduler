// Log in / create account page.

const byId = (id) => document.getElementById(id);
const form = byId("form");
const message = byId("message");
const passwordInput = byId("password");
const confirmInput = byId("confirm-password");
const submit = byId("submit");
const showButton = byId("show-password");
let creating = false;

function setPasswordVisible(visible) {
  passwordInput.type = confirmInput.type = visible ? "text" : "password";
  showButton.textContent = visible ? "Hide" : "Show";
  showButton.setAttribute("aria-label", visible ? "Hide password" : "Show password");
}

function setMode(createMode) {
  creating = createMode;
  const action = creating ? "Create Account" : "Log In";
  byId("title").textContent = action;
  submit.textContent = action;
  document.title = `${action} · The Barbershop`;
  byId("switch-text").textContent = creating ? "Already have an account?" : "Don't have an account?";
  byId("switch-link").textContent = creating ? "Log in" : "Create account";
  byId("password-help").hidden = !creating;
  byId("confirm-field").hidden = !creating;
  confirmInput.required = creating;
  confirmInput.value = "";
  confirmInput.removeAttribute("aria-invalid");

  // Length rules apply only to new passwords, so older accounts can still log in.
  if (creating) {
    passwordInput.minLength = 10;
    passwordInput.maxLength = 128;
    passwordInput.setAttribute("aria-describedby", "password-help");
  } else {
    passwordInput.removeAttribute("minlength");
    passwordInput.removeAttribute("maxlength");
    passwordInput.removeAttribute("aria-describedby");
  }
  passwordInput.autocomplete = creating ? "new-password" : "current-password";
  setPasswordVisible(false);
  setStatus(message, "");
}

byId("switch-link").addEventListener("click", () => setMode(!creating));
showButton.addEventListener("click", () => setPasswordVisible(passwordInput.type === "password"));
confirmInput.addEventListener("input", () => confirmInput.removeAttribute("aria-invalid"));

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  setStatus(message, "");
  const email = byId("email").value.trim();
  const password = passwordInput.value;

  if (creating && password !== confirmInput.value) {
    confirmInput.setAttribute("aria-invalid", "true");
    setStatus(message, "Passwords do not match.", true);
    confirmInput.focus();
    return;
  }

  const label = submit.textContent;
  submit.disabled = true;
  submit.textContent = "Please wait…";
  try {
    await apiRequest(creating ? "/api/register" : "/api/login", jsonOptions("POST", { email, password }));
    if (creating) {
      setMode(false);
      passwordInput.value = "";
      setStatus(message, "Account created! Please log in.");
      passwordInput.focus();
    } else {
      // The session lives in an HttpOnly cookie; nothing is stored in the browser.
      localStorage.removeItem("user");
      window.location.assign("home.html");
      return; // keep the button disabled while the next page loads
    }
  } catch (error) {
    setStatus(message, error.message, true);
    submit.textContent = label;
  }
  submit.disabled = false;
});
