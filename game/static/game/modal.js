// Opens forms from other pages in modals. Without JavaScript, the same
// links go to separate pages.
(() => {
  if (!window.HTMLDialogElement) return;

  const GENERAL_ERROR =
    "That didn't work. Check your connection, or reload the page and try again.";
  const GONE_ERROR = "This no longer exists. Reload the page to update the list.";

  const parse = async (response) =>
    new DOMParser().parseFromString(await response.text(), "text/html");
  const problem = (response) => new Error(response.status === 404 ? GONE_ERROR : GENERAL_ERROR);
  // fetch reports lost connections as a TypeError with a technical message.
  const message = (error) => (error instanceof TypeError ? GENERAL_ERROR : error.message);

  function setUp(dialog) {
    const content = dialog.querySelector(".dialog-content");
    const error = dialog.querySelector(".dialog-error");
    const cancel = dialog.querySelector(".cancel");
    let url = null; // where the form on show is sent
    let loading = null; // AbortController for the form being loaded

    function showError(text) {
      error.textContent = text;
      error.hidden = !text;
    }

    function open(link) {
      url = link.href;
      showError("");
      if (!dialog.open) dialog.showModal();
      if (dialog.dataset.load !== undefined) load(link);
    }

    async function load(link) {
      loading?.abort();
      const request = (loading = new AbortController());
      dialog.setAttribute("aria-label", link.title || link.textContent); // icons have no text
      content.innerHTML = '<p class="lead">Loading&hellip;</p>';
      cancel.focus();
      try {
        const response = await fetch(url, { redirect: "manual", signal: request.signal });
        if (response.type === "opaqueredirect") {
          location.assign(url); // logged out: go to the log in page
          return;
        }
        if (!response.ok) throw problem(response);
        const main = (await parse(response)).querySelector("main");
        if (request.signal.aborted) return;
        dialog.setAttribute("aria-label", main.querySelector("h1").textContent);
        main.querySelector(".switch").remove(); // the modal has its own Cancel
        content.replaceChildren(...main.childNodes);
        // Deleting has no fields, so the focus stays safely on Cancel.
        content.querySelector("select, input:not([type=hidden])")?.focus();
      } catch (reason) {
        if (request.signal.aborted) return;
        content.replaceChildren();
        showError(message(reason));
      }
    }

    cancel.addEventListener("click", () => dialog.close());

    // Close when the area around the dialog is pressed.
    dialog.addEventListener("pointerdown", (event) => {
      if (event.target === dialog) dialog.close();
    });

    dialog.addEventListener("close", () => loading?.abort());

    dialog.addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.target;
      const submit = form.querySelector(".submit");
      submit.disabled = true;
      showError("");
      try {
        const response = await fetch(url, {
          method: "POST",
          body: new FormData(form),
          redirect: "manual",
        });
        if (response.type === "opaqueredirect") {
          // Saved. Reload the list to show it, with its confirmation message.
          location.reload();
          return;
        }
        if (!response.ok) throw problem(response);
        // Not valid: swap in the form with its error messages.
        form.replaceWith((await parse(response)).querySelector("main form"));
        dialog.querySelector("[aria-invalid=true]")?.focus();
      } catch (reason) {
        submit.disabled = false;
        showError(message(reason));
      }
    });

    return open;
  }

  const openers = {};
  document.querySelectorAll("dialog.dialog").forEach((dialog) => {
    openers[dialog.id] = setUp(dialog);
  });

  // A form that opens a modal sends its choices to the page shown in it.
  document.addEventListener("submit", (event) => {
    const form = event.target;
    const open = openers[form.dataset.modal];
    if (!open) return;
    event.preventDefault();
    const url = new URL(form.action);
    url.search = new URLSearchParams(new FormData(form));
    open({ href: url.href, textContent: event.submitter?.textContent ?? "" });
  });

  document.addEventListener("click", (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey) return; // new tab or window
    const link = event.target.closest("a[data-modal]");
    const open = link && openers[link.dataset.modal];
    if (!open) return;
    event.preventDefault();
    open(link);
  });
})();
