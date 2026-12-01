// Opens the add form in a modal. Without JavaScript, the link still goes to
// the separate add page.
(() => {
  const dialog = document.getElementById("add-dialog");
  const link = document.getElementById("add-link");
  if (!dialog?.showModal || !link) return;
  const error = dialog.querySelector(".dialog-error");

  link.addEventListener("click", (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey) return; // new tab or window
    event.preventDefault();
    dialog.showModal();
  });

  dialog.querySelector(".cancel").addEventListener("click", () => dialog.close());

  // Close when the area around the dialog is pressed.
  dialog.addEventListener("pointerdown", (event) => {
    if (event.target === dialog) dialog.close();
  });

  dialog.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.target;
    const submit = form.querySelector(".submit");
    submit.disabled = true;
    error.hidden = true;
    try {
      const response = await fetch(link.href, {
        method: "POST",
        body: new FormData(form),
        redirect: "manual",
      });
      if (response.type === "opaqueredirect") {
        // Added. Reload the list to show it, with its confirmation message.
        location.reload();
        return;
      }
      if (!response.ok) throw new Error(response.statusText);
      // Not valid: swap in the form with its error messages.
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      form.replaceWith(page.querySelector("main form"));
      dialog.querySelector("[aria-invalid=true]")?.focus();
    } catch {
      submit.disabled = false;
      error.hidden = false;
    }
  });
})();
