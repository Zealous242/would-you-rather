// Alerts, such as "New session started.", close by themselves after a few
// seconds, or straight away with their x or the Escape key. The countdown
// waits while the pointer or keyboard is on an alert, or the page isn't being
// looked at.
(() => {
  // Chosen in account settings. 0 keeps alerts until they're closed.
  const seconds = Number(document.body.dataset.alertSeconds ?? 6);
  const SHOW_FOR = seconds * 1000;
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

  function close(notice) {
    if (!notice.isConnected || notice.classList.contains("closing")) return;
    // Keep keyboard users at the start of the page instead of losing their place.
    if (notice.contains(document.activeElement)) {
      const main = document.querySelector("main");
      main.tabIndex = -1;
      main.focus({ preventScroll: true });
    }
    if (reducedMotion.matches) {
      notice.remove();
      return;
    }
    // Fade out, then close up the gap so the page doesn't jump.
    notice.style.height = `${notice.offsetHeight}px`;
    notice.classList.add("closing");
    notice.addEventListener("transitionend", () => notice.remove());
    // In case the transition never runs, such as in a hidden tab.
    setTimeout(() => notice.remove(), 1000);
  }

  // Escape closes the alerts, unless it's closing a modal or the account
  // menu instead.
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented) return;
    if (document.querySelector("dialog[open], .account-menu[open]")) return;
    document.querySelectorAll(".notice").forEach(close);
  });

  document.querySelectorAll(".notice").forEach((notice) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "dismiss";
    button.setAttribute("aria-label", "Dismiss");
    button.title = "Dismiss";
    button.textContent = "×";
    button.addEventListener("click", () => close(notice));
    notice.append(button);

    let timer = null;
    const held = () => notice.matches(":hover, :focus-within") || document.hidden;
    const start = () => {
      clearTimeout(timer);
      // Checked again when time is up, in case a pointer or focus arrived
      // without an event, such as an alert appearing under a still mouse.
      if (SHOW_FOR > 0 && !held()) timer = setTimeout(() => (held() ? start() : close(notice)), SHOW_FOR);
    };
    const stop = () => clearTimeout(timer);

    notice.addEventListener("pointerenter", stop);
    notice.addEventListener("focusin", stop);
    notice.addEventListener("pointerleave", start);
    notice.addEventListener("focusout", start);
    document.addEventListener("visibilitychange", () => (document.hidden ? stop() : start()));
    start();
  });
})();
