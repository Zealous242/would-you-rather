// Show dates and times in the visitor's own time zone instead of UTC.
(() => {
  const formats = {
    date: { weekday: "long", day: "numeric", month: "long", year: "numeric" },
    day: { day: "numeric", month: "short", year: "numeric" },
    time: { hour: "2-digit", minute: "2-digit" },
  };
  function show() {
    document.querySelectorAll("time[data-show]").forEach((element) => {
      const date = new Date(element.dateTime);
      if (Number.isNaN(date.getTime())) return;
      element.textContent = new Intl.DateTimeFormat(
        navigator.language, formats[element.dataset.show],
      ).format(date);
    });
  }
  // Also when a list is updated without reloading the page.
  document.addEventListener("live:update", show);
  show();
})();
