// Updates the list as the search is typed and the menus change, without
// reloading the page. Without JavaScript, the Apply button sends the form.
(() => {
  const form = document.querySelector("form[data-live-search]");
  if (!form) return;
  const TYPING_PAUSE = 250; // milliseconds to wait for the next key
  const ERROR = "The list couldn't be updated. Check your connection and try again.";

  // Tells screen readers how many results there are now.
  const status = document.createElement("p");
  status.className = "live-status visually-hidden";
  status.setAttribute("role", "status");
  form.after(status);

  form.classList.add("live");
  const apply = form.querySelector("[type=submit]");
  if (apply) apply.hidden = true;

  let timer = null;
  let request = null; // AbortController for the newest update
  let shown = null; // the address of the list on show

  // The page's address for the current choices, leaving out empty ones and
  // menus left on their first choice, so the address stays short.
  function address() {
    const params = new URLSearchParams();
    for (const field of form.elements) {
      if (!field.name || field.disabled) continue;
      const value = field.value;
      if (!value.trim()) continue;
      if (field.tagName === "SELECT" && value === field.options[0]?.value) continue;
      params.append(field.name, value);
    }
    const url = new URL(location.pathname, location.href);
    url.search = params;
    return url;
  }
  shown = address().href;

  function say(text, isError = false) {
    status.textContent = text;
    status.classList.toggle("visually-hidden", !isError);
    status.classList.toggle("dialog-error", isError);
  }

  async function update() {
    clearTimeout(timer);
    const url = address();
    if (url.href === shown) return;
    shown = url.href;
    request?.abort();
    const mine = (request = new AbortController());
    form.setAttribute("aria-busy", "true");
    try {
      const response = await fetch(url, { redirect: "manual", signal: mine.signal });
      if (response.type === "opaqueredirect") {
        location.assign(url); // logged out: go to the log in page
        return;
      }
      if (!response.ok) throw new Error(ERROR);
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      if (mine.signal.aborted) return;
      // Swap in the new results, and the links that come back to this list.
      document.querySelectorAll("[data-live]").forEach((element) => {
        const fresh = page.getElementById(element.id);
        if (fresh) element.replaceWith(fresh);
      });
      history.replaceState(history.state, "", url);
      const count = document.querySelector("#results .count")?.firstChild?.textContent ?? "";
      say(count.trim().replace(/\.$/, ""));
      document.dispatchEvent(new CustomEvent("live:update"));
    } catch {
      if (mine.signal.aborted) return;
      shown = null; // so the next change tries again
      say(ERROR, true);
    } finally {
      if (request === mine) form.removeAttribute("aria-busy");
    }
  }

  form.addEventListener("input", (event) => {
    if (event.target.type !== "search") return;
    clearTimeout(timer);
    timer = setTimeout(update, TYPING_PAUSE);
  });
  form.addEventListener("change", (event) => {
    if (event.target.tagName === "SELECT") update();
  });
  // Enter updates straight away, instead of reloading the page.
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    update();
  });
})();
