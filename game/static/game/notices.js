// Gives each alert, such as "New session started.", an x to dismiss it.
(() => {
  document.querySelectorAll(".notice").forEach((notice) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "dismiss";
    button.setAttribute("aria-label", "Dismiss");
    button.title = "Dismiss";
    button.textContent = "×";
    button.addEventListener("click", () => {
      notice.remove();
      // The button has gone, so keep keyboard users at the start of the page.
      const main = document.querySelector("main");
      main.tabIndex = -1;
      main.focus({ preventScroll: true });
    });
    notice.append(button);
  });
})();
