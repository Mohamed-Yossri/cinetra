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
const render = document.querySelector("[data-status-url]");
if (render) {
  let timer;
  async function poll() {
    try {
      const response = await fetch(render.dataset.statusUrl, {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      });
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
      document.querySelector("#render-stage").textContent =
        "Reconnecting to your render…";
    }
    timer = setTimeout(poll, 3000);
  }
  timer = setTimeout(poll, 2500);
  window.addEventListener("pagehide", () => clearTimeout(timer));
}
