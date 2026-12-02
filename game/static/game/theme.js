// The button in the bottom left, or the T key, switches between light and
// dark at once, then saves the choice in the background.
(() => {
  const form = document.querySelector(".theme-toggle");
  if (!form) return;
  const root = document.documentElement;
  const button = form.querySelector("button");
  const deviceIsDark = matchMedia("(prefers-color-scheme: dark)");

  const showingDark = () =>
    root.dataset.theme === "dark" || (root.dataset.theme === "system" && deviceIsDark.matches);

  // Offer the opposite of what's on screen.
  function update() {
    const next = showingDark() ? "light" : "dark";
    button.value = next;
    button.setAttribute("aria-label", `Switch to ${next} theme`);
    button.title = `Switch to ${next} theme (or press T)`;
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const data = new FormData(form);
    data.set("theme", button.value);
    root.dataset.theme = button.value;
    update();
    fetch(form.action, {
      method: "POST",
      body: data,
      headers: { "X-Requested-With": "fetch" },
    }).catch(() => {}); // If it isn't saved, the page still shows the choice.
  });

  // T switches too, just like the button.
  document.addEventListener("keydown", (event) => {
    if (event.key.toLowerCase() !== "t" || event.repeat) return;
    if (event.ctrlKey || event.metaKey || event.altKey || event.defaultPrevented) return;
    // Not while typing, or while a modal is open.
    if (event.target.closest?.("input, textarea, select, [contenteditable]")) return;
    if (document.querySelector("dialog[open]")) return;
    form.requestSubmit(button);
  });

  // Tidy away the setting from when T hid this button.
  try {
    localStorage.removeItem("hideThemeButton");
  } catch {
    // Storage can be blocked, which is fine here.
  }

  deviceIsDark.addEventListener("change", update);
  update();
})();
