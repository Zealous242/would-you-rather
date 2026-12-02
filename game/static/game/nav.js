// The account menu opens and closes without this; it adds closing the menu by
// pressing Escape, clicking elsewhere, or tabbing out of it.
(() => {
  const menu = document.querySelector(".account-menu");
  if (!menu) return;

  document.addEventListener("pointerdown", (event) => {
    if (!menu.contains(event.target)) menu.open = false;
  });

  menu.addEventListener("focusout", (event) => {
    if (event.relatedTarget && !menu.contains(event.relatedTarget)) menu.open = false;
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !menu.open) return;
    event.preventDefault(); // so this press doesn't also close an alert
    menu.open = false;
    menu.querySelector("summary").focus();
  });
})();
