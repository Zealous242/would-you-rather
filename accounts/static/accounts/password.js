// The eye button in each password field shows or hides what's been typed.
(() => {
  function show(button, visible) {
    button.previousElementSibling.type = visible ? "text" : "password";
    button.classList.toggle("showing", visible);
    button.title = visible ? "Hide password" : "Show password";
    button.setAttribute("aria-label", button.title);
  }

  document.querySelectorAll(".reveal").forEach((button) => {
    button.hidden = false;
    button.addEventListener("click", () => {
      show(button, !button.classList.contains("showing"));
    });
    // Hide it again when sending, so browsers still treat it as a password.
    button.form.addEventListener("submit", () => show(button, false));
  });
})();
