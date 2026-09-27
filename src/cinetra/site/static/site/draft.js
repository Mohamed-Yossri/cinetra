(() => {
  const form = document.querySelector("[data-draft-url]");
  if (!form) return;
  const names = ["title", "subject", "script", "mode", "audience", "density", "voice", "duration_mode", "target_seconds"];
  const defaults = {title: "", subject: "", script: "", mode: "educational", audience: "general", density: "balanced", voice: "af_heart", duration_mode: "auto", target_seconds: "150"};
  const status = form.querySelector("[data-draft-status]");
  const retry = form.querySelector("[data-draft-retry]");
  const clear = form.querySelector("[data-draft-clear]");
  const revision = form.elements.draft_revision;
  const snapshot = () => Object.fromEntries(names.map(name => [name, form.elements[name].value]));
  let saved = JSON.stringify(snapshot()), timer, pending = null, conflict = false, leaving = false, submitting = false;
  function dirty() { return JSON.stringify(snapshot()) !== saved; }
  function message(text, failed = false) { if (status.textContent !== text) status.textContent = text; status.classList.toggle("draft-save-error", failed); }
  async function persist(data = null, keepalive = false) {
    if (pending) { await pending; if (conflict) return false; return persist(data, keepalive); }
    data ??= snapshot();
    if (conflict || (JSON.stringify(data) === saved && !keepalive)) return !conflict;
    clearTimeout(timer);
    message("Saving your idea…"); retry.hidden = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 8000);
    pending = (async () => {
      try {
        const response = await fetch(form.dataset.draftUrl, {method: "POST", credentials: "same-origin", keepalive,
          headers: {"Content-Type": "application/json", "X-CSRFToken": form.elements.csrfmiddlewaretoken.value, Accept: "application/json"},
          body: JSON.stringify({revision: Number(revision.value), data}), signal: controller.signal});
        if (response.status === 409) { conflict = true; throw Error("A newer draft exists in another tab or device. Copy your changes before reloading; your text here is unchanged."); }
        if (response.redirected || response.status === 403) throw Error("Your session may have expired. Keep or copy your text before signing in again.");
        if (!response.ok) throw Error("Your latest changes are not saved. Keep this page open and retry.");
        const result = await response.json();
        revision.value = result.revision;
        saved = JSON.stringify(data);
        message("Saved to your account.");
        return true;
      } catch (error) {
        message(error.name === "AbortError" ? "Saving timed out. Keep this page open and retry." : error.message, true);
        retry.hidden = conflict;
        return false;
      } finally { clearTimeout(timeout); pending = null; }
    })();
    return pending;
  }
  function schedule() {
    if (conflict) return;
    clearTimeout(timer);
    if (!dirty()) return;
    message("Changes waiting to save…");
    timer = setTimeout(() => persist(), 700);
  }
  for (const type of ["input", "change"]) form.addEventListener(type, event => { if (names.includes(event.target.name)) schedule(); });
  retry.addEventListener("click", () => persist());
  clear.addEventListener("click", async () => {
    if (!confirm("Clear this unfinished idea and start fresh? Your existing projects are kept.")) return;
    clear.disabled = true;
    for (const name of names) form.elements[name].disabled = true;
    if (await persist(Object.fromEntries(names.map(name => [name, defaults[name]])))) {
      for (const name of names) form.elements[name].value = defaults[name];
      saved = JSON.stringify(snapshot());
      message("Ready for a new idea.");
    }
    for (const name of names) form.elements[name].disabled = false;
    form.elements.duration_mode.dispatchEvent(new Event("change", {bubbles: true}));
    form.elements.mode.dispatchEvent(new Event("change", {bubbles: true}));
    form.elements.title.focus();
    clear.disabled = false;
  });
  form.addEventListener("submit", async event => {
    if (leaving) return;
    event.preventDefault(); event.stopImmediatePropagation();
    if (submitting) return;
    submitting = true;
    clearTimeout(timer);
    if (pending || dirty()) await persist();
    leaving = true;
    form.requestSubmit();
  }, true);
  window.addEventListener("beforeunload", event => {
    if (dirty() && !leaving) { event.preventDefault(); event.returnValue = ""; }
  });
  window.addEventListener("pagehide", () => { if (dirty() && !pending && !leaving && !conflict) persist(snapshot(), true); });
  document.addEventListener("visibilitychange", () => { if (document.hidden && dirty() && !leaving && !conflict) persist(); });
  window.addEventListener("pageshow", () => { leaving = false; submitting = false; });
})();
