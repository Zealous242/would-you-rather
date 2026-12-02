// The button in the bottom left switches between light and dark at once,
// then saves the choice in the background.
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
    button.title = `Switch to ${next} theme`;
    button.setAttribute("aria-label", button.title);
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

  deviceIsDark.addEventListener("change", update);
  update();
})();
