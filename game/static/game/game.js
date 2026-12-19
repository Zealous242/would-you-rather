(() => {
  const game = document.getElementById("game");
  const $ = (id) => document.getElementById(id);
  const optionsBox = $("options");
  const options = [...optionsBox.querySelectorAll(".option")];
  const boxes = [...document.querySelectorAll("input[name=category]")];
  const next = $("next");
  const status = $("status");
  // Read for each vote, because logging in from another tab changes it.
  const csrf = () => document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? "";

  let question = null; // the question on screen
  let state = "loading"; // loading | asking | voting | answered | gone | error
  let loading = null; // AbortController for the request in flight
  let session = Number($("session-count").textContent); // answered this session
  let resumed = false; // whether the saved question has been restored yet

  const selectedSlugs = () => boxes.filter((b) => b.checked).map((b) => b.value);

  const query = () => {
    const params = new URLSearchParams();
    selectedSlugs().forEach((slug) => params.append("category", slug));
    return params.toString();
  };

  function setState(value) {
    state = value;
    options.forEach((o) => { o.disabled = value !== "asking"; });
    next.disabled = value === "loading" || value === "voting";
    next.textContent =
      value === "answered" || value === "gone" ? "Next question" : value === "error" ? "Try again" : "Skip";
    optionsBox.classList.toggle("answered", value === "answered");
    optionsBox.classList.toggle("loading", value === "loading");
  }

  async function loadQuestion() {
    if (loading) loading.abort();
    const request = (loading = new AbortController());
    setState("loading");
    status.textContent = "";
    try {
      // The first load picks up where the player left off, e.g. after a refresh.
      const params = resumed ? query() : `resume=1&${query()}`;
      const response = await fetch(`${game.dataset.questionUrl}?${params}`, {
        signal: request.signal,
      });
      const data = await response.json();
      if (request.signal.aborted) return;
      if (response.status === 404) {
        // Such as when a moderator has deleted the chosen category.
        question = null;
        status.textContent = "There are no questions here. Reload the page to update the categories.";
        setState("error");
        return;
      }
      if (!response.ok) throw new Error(data.error);
      question = data;
      resumed = true;
      showQuestion();
      if (data.result) showResult(data.result);
    } catch (error) {
      if (request.signal.aborted) return;
      question = null;
      status.textContent = "Couldn't load a question. Check your connection and try again.";
      setState("error");
    }
  }

  function showQuestion() {
    $("current-category").textContent = question.category.name;
    options.forEach((option) => {
      option.classList.remove("chosen");
      option.style.setProperty("--level", "0%");
      option.querySelector(".text").textContent = question[`option_${option.dataset.choice}`];
      option.querySelector(".percent").textContent = "";
    });
    setState("asking");
    if (question.restarted) {
      status.textContent = "You've seen every question here, so we're starting over.";
    }
  }

  function showSession(count) {
    session = count;
    $("session-count").textContent = count;
    $("session-actions").hidden = count === 0;
  }

  async function choose(choice) {
    if (state !== "asking") return;
    setState("voting");
    // Count it straight away. The reply has the exact count, and if the vote
    // isn't saved this goes back to what it was.
    const before = session;
    if (!question.in_session) showSession(session + 1);
    status.textContent = "";
    try {
      const response = await fetch(
        game.dataset.voteUrl.replace("/0/", `/${question.id}/`),
        {
          method: "POST",
          headers: { "X-CSRFToken": csrf() },
          body: new URLSearchParams({ choice }),
        },
      );
      if (response.status === 404) {
        // A moderator removed it while it was on screen.
        showSession(before);
        setState("gone");
        status.textContent = "This question has been removed. Go to the next one.";
        return;
      }
      if (!response.ok) throw new Error(response.statusText);
      showResult(await response.json());
      next.focus({ preventScroll: true });
      next.scrollIntoView({ block: "nearest" });
    } catch (error) {
      showSession(before);
      setState("asking");
      status.textContent = "Your vote didn't go through. Choose again.";
    }
  }

  function showResult(result) {
    options.forEach((option) => {
      const percent = result[`percent_${option.dataset.choice}`];
      option.querySelector(".percent").textContent = `${percent}%`;
      option.style.setProperty("--level", `${percent}%`);
      option.classList.toggle("chosen", option.dataset.choice === result.choice);
    });
    $("answered").textContent = result.answered;
    showSession(result.session);
    setState("answered");
    const agree = result[`percent_${result.choice}`];
    status.textContent =
      result.total === 1
        ? "You're the first to answer this one."
        : `${agree}% of ${result.total} players chose this, including you.`;
  }

  function updatePicker() {
    const count = selectedSlugs().length;
    const chosen = boxes.find((b) => b.checked);
    $("reset").disabled = count === 0;
    $("hint").textContent = count
      ? `Questions come from the ${count === 1 ? "category" : `${count} categories`} you picked.`
      : "None picked, so questions come from all of them.";
    $("picker-summary").textContent =
      count === 0 ? "Any"
      : count === 1 ? chosen.closest("label").querySelector(".category-name").textContent
      : `${count} picked`;
  }

  // Keep the chosen categories when logging in or out, or changing session.
  function updateAccountLinks() {
    const search = query();
    const back = location.pathname + (search ? `?${search}` : "");
    document.querySelectorAll("a[data-keep-page]").forEach((link) => {
      link.search = new URLSearchParams({ next: back });
    });
    document.querySelectorAll(".logout [name=next], .session [name=next]").forEach((input) => {
      input.value = back;
    });
  }

  function fitsSelection() {
    const slugs = selectedSlugs();
    return Boolean(question) && (!slugs.length || slugs.includes(question.category.slug));
  }

  function selectionChanged() {
    updatePicker();
    updateAccountLinks();
    const search = query();
    history.replaceState(null, "", search ? `?${search}` : location.pathname);
    // Once a choice is made, the new selection applies from the next question.
    if (state === "voting" || state === "answered") return;
    if (state !== "asking" || !fitsSelection()) loadQuestion();
  }

  boxes.forEach((box) => box.addEventListener("change", selectionChanged));
  $("reset").addEventListener("click", () => {
    boxes.forEach((box) => { box.checked = false; });
    selectionChanged();
    // Reset is now disabled, so move on to whichever control is on show.
    const toggle = $("picker-toggle");
    (toggle.offsetParent ? toggle : boxes[0]).focus();
  });
  options.forEach((option) =>
    option.addEventListener("click", () => choose(option.dataset.choice)));
  next.addEventListener("click", loadQuestion);

  $("picker-toggle").addEventListener("click", (event) => {
    const button = event.currentTarget;
    button.setAttribute("aria-expanded", button.getAttribute("aria-expanded") !== "true");
  });

  // On small screens, close the menu and go to a question from the chosen
  // categories, even if the one on screen has just been answered.
  $("apply").addEventListener("click", () => {
    const toggle = $("picker-toggle");
    toggle.setAttribute("aria-expanded", "false");
    toggle.focus({ preventScroll: true }); // this button is now hidden
    window.scrollTo(0, 0);
    if (state === "answered" && !fitsSelection()) loadQuestion();
  });

  document.addEventListener("keydown", (event) => {
    if (event.repeat || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (event.target.closest?.(".navbar")) return; // using the account menu
    if (document.querySelector("dialog[open]")) return; // confirming a reset
    if (event.key === "ArrowLeft") choose("a");
    else if (event.key === "ArrowRight") choose("b");
    else if (event.key.toLowerCase() === "n" && !next.disabled) loadQuestion();
  });

  updatePicker();
  updateAccountLinks();
  loadQuestion();
})();
