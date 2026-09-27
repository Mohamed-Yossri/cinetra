document.querySelectorAll("[data-prompt]").forEach((button) =>
  button.addEventListener("click", () => {
    document.querySelector("#id_prompt").value = button.dataset.prompt;
    const title = document.querySelector("#id_title");
    title.value = button.dataset.title;
    title.dispatchEvent(new Event("input"));
  }),
);
const title = document.querySelector("#id_title");
const liveTitle = document.querySelector("#live-title");
if (title && liveTitle)
  title.addEventListener(
    "input",
    () =>
      (liveTitle.textContent = title.value || "Your idea, in motion."),
  );
const theme = document.querySelector("#id_theme");
if (theme)
  theme.addEventListener(
    "change",
    () =>
      (document.querySelector("#style-preview").dataset.theme = theme.value),
  );
document.querySelectorAll("[data-confirm]").forEach((form) =>
  form.addEventListener("submit", (event) => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  }),
);
document.querySelectorAll("[data-tutor-question]").forEach((button) =>
  button.addEventListener("click", () => {
    const field = document.querySelector(".tutor-form textarea[name=question]");
    if (field) { field.value = button.dataset.tutorQuestion; field.focus(); }
  }),
);
const render = document.querySelector("[data-status-url]");
if (render) {
  let timer, controller;
  let active = true;
  let polling = false;
  function schedulePoll(delay) {
    clearTimeout(timer);
    if (active) timer = setTimeout(poll, delay);
  }
  async function poll() {
    if (!active || polling) return;
    polling = true;
    controller = new AbortController();
    try {
      const response = await fetch(render.dataset.statusUrl, {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
        signal: controller.signal,
      });
      if (!active) return;
      if (response.redirected) {
        location.href = response.url;
        return;
      }
      if (!response.ok) throw new Error("Status unavailable");
      const job = await response.json();
      if (job.status !== render.dataset.currentStatus) {
        location.reload();
        return;
      }
      document.querySelector("#render-stage").textContent = job.stage;
      document.querySelector("#render-progress").style.width =
        job.progress + "%";
    } catch {
      if (active) {
        document.querySelector("#render-stage").textContent =
          "Reconnecting to your project…";
      }
    } finally {
      polling = false;
      controller = null;
      schedulePoll(3000);
    }
  }
  schedulePoll(2500);
  window.addEventListener("pagehide", () => {
    active = false;
    clearTimeout(timer);
    controller?.abort();
  });
  window.addEventListener("pageshow", () => {
    active = true;
    schedulePoll(250);
  });
}

const videoForm = document.querySelector("[data-video-form]");
if (videoForm) {
  const mode = videoForm.querySelector("#id_mode");
  const description = videoForm.querySelector("#mode-description");
  function updateMode() {
    const fun = mode.value === "fun";
    description.textContent = fun
      ? "A curiosity-led story with a lively hook and playful examples. You choose the audience and depth."
      : "Explain a topic step by step, with the depth and audience you choose.";
  }
  mode.addEventListener("change", updateMode);
  updateMode();
  const durationMode = videoForm.querySelector("#id_duration_mode");
  const target = videoForm.querySelector("[data-duration-target]");
  function updateDuration() {
    if (!durationMode || !target) return;
    const automatic = durationMode.value === "auto";
    target.hidden = automatic;
    target.querySelector("select").disabled = automatic;
    videoForm.querySelector("#duration-description").textContent = automatic
      ? "Fit the audience and depth without filling a timer. Current videos support up to roughly five minutes."
      : durationMode.value === "aim"
        ? "Aim near this time when useful explanations justify it. A focused topic can finish sooner."
        : "Prioritize essential points and leave out optional detail. The time budget is approximate; natural speech varies.";
  }
  durationMode?.addEventListener("change", updateDuration);
  updateDuration();
  videoForm.addEventListener("submit", (event) => {
    const button = videoForm.querySelector("[data-planning-submit]");
    if (button.disabled) {
      event.preventDefault();
      return;
    }
    button.disabled = true;
    button.textContent = "Planning your video…";
    videoForm.querySelector(".planning-status").hidden = false;
  });
  window.addEventListener("pageshow", () => {
    updateMode();
    updateDuration();
    const button = videoForm.querySelector("[data-planning-submit]");
    button.disabled = false;
    button.textContent = "Plan my video →";
    videoForm.querySelector(".planning-status").hidden = true;
  });
}
