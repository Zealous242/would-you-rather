// Keeps "Select all" and the delete button in step with the ticked questions.
(() => {
  const all = document.getElementById("select-all");
  const button = document.getElementById("delete-selected");
  if (!all || !button) return;
  const picks = [...document.querySelectorAll(".pick")];

  function update() {
    const count = picks.filter((pick) => pick.checked).length;
    all.checked = count === picks.length;
    all.indeterminate = count > 0 && count < picks.length;
    button.disabled = count === 0;
    button.textContent = count ? `Delete selected (${count})` : "Delete selected";
  }

  all.addEventListener("change", () => {
    picks.forEach((pick) => { pick.checked = all.checked; });
    update();
  });
  picks.forEach((pick) => pick.addEventListener("change", update));
  all.closest("label").hidden = false;
  update();
})();
