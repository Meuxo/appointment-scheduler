// Helpers shared by the login page and the booking page.

// fetch() wrapper that always resolves to parsed JSON or throws a readable Error.
async function apiRequest(url, options = {}) {
  let response;
  try {
    response = await fetch(url, { credentials: "same-origin", ...options });
  } catch (cause) {
    throw new Error("Cannot contact the server. Please try again.", { cause });
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    // Empty or non-JSON body (for example, a 500 error page).
  }

  if (!response.ok || data === null) {
    const error = new Error(
      typeof data?.detail === "string" ? data.detail : "Something went wrong. Please try again."
    );
    error.status = response.status;
    throw error;
  }
  return data;
}

function jsonOptions(method, body) {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

function setStatus(element, text, isError = false) {
  element.textContent = text;
  element.classList.toggle("error", isError);
}

// Create an element. Text is set with textContent, so it is never parsed as HTML.
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}
