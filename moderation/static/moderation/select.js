// Keeps "Select all" and the delete button in step with the ticked questions.
// It listens on the whole page, so it keeps working when the list is updated.
(() => {
  function update() {
    const all = document.getElementById("select-all");
    const button = document.getElementById("delete-selected");
    if (!all || !button) return;
    const picks = [...document.querySelectorAll(".pick")];
    const count = picks.filter((pick) => pick.checked).length;
    all.checked = count === picks.length;
    all.indeterminate = count > 0 && count < picks.length;
    button.disabled = count === 0;
    button.textContent = count ? `Delete selected (${count})` : "Delete selected";
    all.closest("label").hidden = false;
  }

  document.addEventListener("change", (event) => {
    if (event.target.id === "select-all") {
      document.querySelectorAll(".pick").forEach((pick) => {
        pick.checked = event.target.checked;
      });
      update();
    } else if (event.target.classList.contains("pick")) {
      update();
    }
  });
  document.addEventListener("live:update", update);
  update();
})();
