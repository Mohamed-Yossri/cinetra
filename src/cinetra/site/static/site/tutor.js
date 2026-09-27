(() => {
  const chat = document.querySelector("[data-tutor]");
  if (!chat) return;
  const find = (name) => chat.querySelector(`[data-tutor-${name}]`);
  const form = chat.querySelector(".tutor-form");
  const field = form.elements.question;
  const log = find("log");
  const thread = find("thread");
  const send = find("send");
  const pending = find("pending");
  const error = find("error");
  const latest = find("latest");
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
  const markers = new Map(JSON.parse(document.querySelector("#tutor-scenes").textContent)
    .map((scene) => [scene.number, scene]));
  const video = document.querySelector(".video-panel video");
  let busy = false;
  let attempt = null;

  function atBottom() { return thread.scrollHeight - thread.scrollTop - thread.clientHeight < 70; }
  function scrollToLatest(smooth = false) {
    thread.scrollTo({top: thread.scrollHeight, behavior: smooth && !reducedMotion.matches ? "smooth" : "instant"});
    latest.hidden = true;
  }
  latest.addEventListener("click", () => scrollToLatest(true));
  thread.addEventListener("scroll", () => { if (atBottom()) latest.hidden = true; });

  // Render a deliberately small formatting subset with DOM nodes only. Model
  // output never becomes HTML, executable code, or an arbitrary link.
  function inline(parent, text) {
    const pattern = /(\*\*[^*\n]+\*\*|`[^`\n]+`|\bScene\s+\d+\b)/gi;
    let cursor = 0;
    for (const match of text.matchAll(pattern)) {
      parent.append(document.createTextNode(text.slice(cursor, match.index)));
      const token = match[0];
      let node;
      if (token.startsWith("**")) {
        node = document.createElement("strong");
        inline(node, token.slice(2, -2));
      } else if (token.startsWith("`")) {
        node = document.createElement("code"); node.textContent = token.slice(1, -1);
      } else {
        const scene = markers.get(Number(token.match(/\d+/)[0]));
        if (scene && video) {
          node = document.createElement("button"); node.type = "button"; node.className = "tutor-scene";
          node.textContent = token; node.title = `Rewatch ${scene.title}`;
          node.addEventListener("click", () => {
            video.currentTime = scene.start;
            video.play().catch(() => {});
            video.scrollIntoView({behavior: reducedMotion.matches ? "instant" : "smooth", block: "center"});
            video.focus({preventScroll: true});
          });
        } else { node = document.createTextNode(token); }
      }
      parent.append(node); cursor = match.index + token.length;
    }
    parent.append(document.createTextNode(text.slice(cursor)));
  }

  function formatAnswer(bubble, text) {
    bubble.replaceChildren(); bubble.classList.add("is-formatted");
    let paragraph = null, list = null;
    for (const line of text.split("\n")) {
      if (!line.trim()) { paragraph = null; list = null; continue; }
      const item = line.match(/^\s*(?:([-*•])|\d+[.)])\s+(.+)$/);
      if (item) {
        const tag = item[1] ? "UL" : "OL";
        if (!list || list.tagName !== tag) { list = document.createElement(tag); bubble.append(list); }
        const li = document.createElement("li"); inline(li, item[2]); list.append(li); paragraph = null;
      } else {
        list = null;
        if (!paragraph) { paragraph = document.createElement("p"); bubble.append(paragraph); }
        else { paragraph.append(document.createTextNode("\n")); }
        inline(paragraph, line);
      }
    }
  }
  chat.querySelectorAll("[data-tutor-answer]").forEach((bubble) => formatAnswer(bubble, bubble.textContent));
  scrollToLatest();

  function message(role, text) {
    const row = document.createElement("article"); row.className = `tutor-message from-${role} is-new`;
    const speaker = document.createElement("span"); speaker.className = "tutor-speaker";
    speaker.textContent = role === "viewer" ? "You" : "Cinetra tutor";
    const bubble = document.createElement("div"); bubble.className = "tutor-bubble";
    if (role === "tutor") { bubble.dataset.tutorAnswer = ""; formatAnswer(bubble, text); }
    else { bubble.textContent = text; }
    row.append(speaker, bubble); log.append(row);
    return row;
  }
  function resizeInput() {
    field.style.height = "auto";
    field.style.height = `${Math.min(150, Math.max(52, field.scrollHeight))}px`;
    find("count").textContent = `${field.value.length} / 500`;
  }
  field.addEventListener("input", resizeInput);
  field.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing && !matchMedia("(pointer: coarse)").matches) {
      event.preventDefault(); if (!busy) form.requestSubmit();
    }
  });
  chat.querySelectorAll("[data-tutor-question]").forEach((button) => button.addEventListener("click", () => {
    if (busy) return;
    field.value = button.dataset.tutorQuestion; resizeInput(); field.focus({preventScroll: true});
  }));
  find("retry").addEventListener("click", () => form.requestSubmit());

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy || !form.reportValidity()) return;
    const question = field.value.trim();
    if (question.length < 3) { field.setCustomValidity("Ask a question with at least three characters."); field.reportValidity(); return; }
    field.setCustomValidity("");
    busy = true; send.disabled = true; field.readOnly = true;
    chat.querySelectorAll("[data-tutor-question]").forEach((button) => { button.disabled = true; });
    error.hidden = true; find("empty").hidden = true;
    if (!attempt || attempt.question !== question) {
      attempt = {question, id: crypto.randomUUID(), row: message("viewer", question)};
    }
    attempt.row.classList.remove("is-failed");
    attempt.row.querySelector(".tutor-speaker").textContent = "You";
    pending.hidden = false; scrollToLatest(true);
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 40000);
    try {
      const data = new FormData(form); data.set("question", question); data.set("request_id", attempt.id);
      const response = await fetch(form.action, {method: "POST", body: data, credentials: "same-origin",
        headers: {Accept: "application/json"}, signal: controller.signal});
      if (response.redirected || response.status === 401 || response.status === 403) {
        const expired = new Error("Your session may have expired. Sign in again or reload this page; your question is still here.");
        expired.signin = true; throw expired;
      }
      if (!response.headers.get("Content-Type")?.includes("application/json")) {
        throw new Error(response.status === 404 ? "This conversation is no longer available." : "The studio could not be reached. Your question is kept here; retry in a moment.");
      }
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "The tutor could not finish its reply. Please retry.");
      if (typeof result.answer !== "string" || !result.answer.trim()) throw new Error("The reply was incomplete. Please retry.");
      const follow = atBottom(); pending.hidden = true;
      const reply = message("tutor", result.answer);
      field.value = ""; resizeInput(); attempt = null;
      if (follow) {
        if (reply.offsetHeight > thread.clientHeight - 48) {
          thread.scrollTo({top: Math.max(0, reply.offsetTop - 20), behavior: reducedMotion.matches ? "instant" : "smooth"});
        } else scrollToLatest(true);
      } else latest.hidden = false;
    } catch (failure) {
      pending.hidden = true;
      attempt.row.classList.add("is-failed");
      attempt.row.querySelector(".tutor-speaker").textContent = "You · reply not received";
      find("error-text").textContent = failure.name === "AbortError"
        ? "The reply is taking longer than expected. Retry to check for an answer without duplicating a saved reply."
        : failure.message || "Connection interrupted. Your question is kept here; please retry.";
      find("signin").hidden = !failure.signin;
      find("retry").hidden = Boolean(failure.signin);
      error.hidden = false;
    } finally {
      clearTimeout(timeout); busy = false; send.disabled = false; field.readOnly = false; pending.hidden = true;
      chat.querySelectorAll("[data-tutor-question]").forEach((button) => { button.disabled = false; });
      if (document.activeElement === send && !matchMedia("(pointer: coarse)").matches) field.focus({preventScroll: true});
    }
  });
  field.addEventListener("input", () => field.setCustomValidity(""));
  resizeInput();
})();
