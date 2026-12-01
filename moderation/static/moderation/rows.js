// Adds and removes question rows in the add form, wherever it appears. Without
// JavaScript, "Add another question" sends the form to get one more row.
(() => {
  document.documentElement.classList.add("has-js");
  let added = 0;

  // Keep the button's wording, and the limit on rows, up to date.
  function update(form) {
    const rows = form.querySelectorAll(".row").length;
    form.querySelector(".submit").textContent =
      rows === 1 ? "Add question" : `Add ${rows} questions`;
    form.querySelector("[name=more]").disabled = rows >= Number(form.dataset.maxRows);
  }

  function addRow(form) {
    const rows = form.querySelector(".rows");
    const row = rows.querySelector(".row").cloneNode(true);
    added += 1;
    row.querySelectorAll(".errorlist").forEach((list) => list.remove());
    row.querySelectorAll("input").forEach((input) => {
      const label = row.querySelector(`label[for="${input.id}"]`);
      input.id = `add_new${added}_${input.name}`;
      label.htmlFor = input.id;
      input.removeAttribute("aria-invalid");
      input.removeAttribute("aria-describedby");
      input.value = "";
    });
    rows.append(row);
    update(form);
    row.querySelector("input").focus();
    row.scrollIntoView({ block: "nearest" });
  }

  function removeRow(button) {
    const form = button.form;
    const row = button.closest(".row");
    const next = row.nextElementSibling || row.previousElementSibling;
    row.remove();
    update(form);
    next.querySelector("input").focus();
  }

  document.addEventListener("click", (event) => {
    const more = event.target.closest("[name=more]");
    const remove = event.target.closest(".remove-row");
    if (more) {
      event.preventDefault();
      addRow(more.form);
    } else if (remove) {
      removeRow(remove);
    }
  });
})();
